"""Official SEC EDGAR client (`sec.gov` / `data.sec.gov`) for filings & XBRL facts."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx

from agent.data_service.validators import validate_us_ticker
from api.storage.cache_store import CacheStore
from config.settings import Settings, get_settings

SEC_COMPANY_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik10}.json"
SEC_COMPANY_FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik10}.json"
CIK_CACHE_TTL_SECONDS = 7 * 86400


def parse_ticker_cik_map(raw_payload: dict[str, Any]) -> dict[str, str]:
    """Normalize SEC company_tickers.json into {TICKER: 10-digit CIK} mapping."""
    mapping: dict[str, str] = {}
    if not isinstance(raw_payload, dict):
        return mapping
    for entry in raw_payload.values():
        if not isinstance(entry, dict):
            continue
        ticker = str(entry.get("ticker") or "").strip().upper()
        cik_raw = entry.get("cik_str")
        if not ticker or cik_raw is None:
            continue
        try:
            cik10 = f"{int(cik_raw):010d}"
        except (TypeError, ValueError):
            continue
        mapping[ticker] = cik10
    return mapping


def parse_submissions_filings(
    submissions_json: dict[str, Any],
    cik10: str,
    forms: tuple[str, ...] = ("10-K", "10-Q", "8-K"),
    limit: int = 15,
) -> dict[str, Any]:
    """Extract recent normalized SEC filings with direct sec.gov archive URLs."""
    allowed_forms = {f.strip().upper() for f in forms}
    recent = ((submissions_json.get("filings") or {}).get("recent") or {})
    form_list = recent.get("form") or []
    filing_dates = recent.get("filingDate") or []
    report_dates = recent.get("reportDate") or []
    accessions = recent.get("accessionNumber") or []
    primary_docs = recent.get("primaryDocument") or []
    descriptions = recent.get("primaryDocDescription") or []
    items_list = recent.get("items") or []

    cik_int = str(int(cik10))
    filings: list[dict[str, Any]] = []
    n_rows = min(len(form_list), len(filing_dates), len(accessions))

    for idx in range(n_rows):
        form = str(form_list[idx] or "").strip().upper()
        if allowed_forms and form not in allowed_forms:
            continue
        accession = str(accessions[idx] or "").strip()
        acc_nodash = accession.replace("-", "")
        primary_doc = str(primary_docs[idx] if idx < len(primary_docs) else "").strip()
        url = (
            f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{primary_doc}"
            if acc_nodash and primary_doc
            else f"https://www.sec.gov/edgar/browse/?CIK={cik10}"
        )
        filings.append(
            {
                "form": form,
                "filing_date": str(filing_dates[idx] or ""),
                "report_date": str(report_dates[idx] or "") if idx < len(report_dates) else "",
                "accession_number": accession,
                "primary_document": primary_doc,
                "description": str(descriptions[idx] or "") if idx < len(descriptions) else "",
                "items": str(items_list[idx] or "") if idx < len(items_list) else "",
                "filing_url": url,
            }
        )
        if len(filings) >= limit:
            break

    return {
        "cik": cik10,
        "entity_name": submissions_json.get("name") or "",
        "sic_description": submissions_json.get("sicDescription") or "",
        "filings": filings,
        "count": len(filings),
        "as_of_date": filings[0]["filing_date"] if filings else datetime.now(timezone.utc).date().isoformat(),
        "provider": "sec_edgar",
        "label": "official_filing",
    }


def extract_xbrl_facts_summary(facts_json: dict[str, Any]) -> dict[str, Any]:
    """Extract key latest US-GAAP annual/quarterly financial facts from SEC XBRL companyfacts."""
    us_gaap = ((facts_json.get("facts") or {}).get("us-gaap") or {})
    tag_candidates: dict[str, tuple[tuple[str, ...], str]] = {
        "revenue": (
            (
                "RevenueFromContractWithCustomerExcludingAssessedTax",
                "Revenues",
                "SalesRevenueNet",
            ),
            "USD",
        ),
        "net_income": (("NetIncomeLoss",), "USD"),
        "eps_diluted": (("EarningsPerShareDiluted",), "USD/shares"),
        "total_assets": (("Assets",), "USD"),
        "long_term_debt": (("LongTermDebtNoncurrent", "LongTermDebt"), "USD"),
    }

    summary: dict[str, Any] = {}
    for metric, (tags, unit_pref) in tag_candidates.items():
        chosen = None
        for tag in tags:
            concept = us_gaap.get(tag) or {}
            units = concept.get("units") or {}
            rows = units.get(unit_pref)
            if not rows and units:
                rows = next(iter(units.values()))
            if not rows:
                continue
            valid = [
                r for r in rows
                if isinstance(r, dict) and r.get("val") is not None and r.get("form") in ("10-K", "10-Q")
            ]
            if valid:
                latest = max(valid, key=lambda r: (str(r.get("end") or ""), str(r.get("filed") or "")))
                chosen = {
                    "tag": tag,
                    "value": latest.get("val"),
                    "end": latest.get("end"),
                    "filed": latest.get("filed"),
                    "form": latest.get("form"),
                    "fy": latest.get("fy"),
                    "fp": latest.get("fp"),
                }
                break
        summary[metric] = chosen
    return summary


class SecEdgarClient:
    """Official SEC EDGAR submissions & XBRL client with mandatory User-Agent."""

    def __init__(self, settings: Settings | None = None, timeout: float = 15.0) -> None:
        self.settings = settings or get_settings()
        self.timeout = timeout
        self.cache = CacheStore(self.settings)

    def _headers(self) -> dict[str, str]:
        return {
            "User-Agent": self.settings.sec_user_agent,
            "Accept": "application/json",
        }

    def resolve_cik(self, symbol: str) -> str:
        """Resolve a US equity ticker to a 10-digit zero-padded SEC CIK."""
        sym = validate_us_ticker(symbol, allow_index=False)
        cache_key = "sec_edgar:ticker_cik_map"
        mapping = self.cache.get(cache_key, max_age_seconds=CIK_CACHE_TTL_SECONDS)
        if not isinstance(mapping, dict) or sym not in mapping:
            with httpx.Client(timeout=self.timeout, headers=self._headers()) as client:
                resp = client.get(SEC_COMPANY_TICKERS_URL)
                resp.raise_for_status()
                mapping = parse_ticker_cik_map(resp.json())
            self.cache.set(cache_key, mapping, ttl_seconds=CIK_CACHE_TTL_SECONDS)

        cik10 = mapping.get(sym)
        if not cik10:
            raise LookupError(f"SEC CIK not found for symbol {sym}")
        return str(cik10)

    def fetch_recent_filings(
        self,
        symbol: str,
        forms: tuple[str, ...] = ("10-K", "10-Q", "8-K"),
        limit: int = 15,
        include_xbrl: bool = False,
    ) -> dict[str, Any]:
        """Fetch recent SEC 10-K / 10-Q / 8-K filings (and optional XBRL summary) for a US ticker."""
        sym = validate_us_ticker(symbol, allow_index=False)
        cik10 = self.resolve_cik(sym)
        with httpx.Client(timeout=self.timeout, headers=self._headers()) as client:
            resp = client.get(SEC_SUBMISSIONS_URL.format(cik10=cik10))
            resp.raise_for_status()
            sub_json = resp.json()

        parsed = parse_submissions_filings(sub_json, cik10=cik10, forms=forms, limit=limit)
        parsed["symbol"] = sym

        if include_xbrl:
            try:
                parsed["xbrl_facts"] = self.fetch_company_facts_summary(sym, cik10=cik10)
            except Exception as exc:  # noqa: BLE001
                parsed["xbrl_facts_error"] = str(exc)
        return parsed

    def fetch_company_facts_summary(self, symbol: str, cik10: str | None = None) -> dict[str, Any]:
        """Fetch normalized US-GAAP summary facts from SEC XBRL companyfacts API."""
        sym = validate_us_ticker(symbol, allow_index=False)
        resolved_cik = cik10 or self.resolve_cik(sym)
        with httpx.Client(timeout=self.timeout, headers=self._headers()) as client:
            resp = client.get(SEC_COMPANY_FACTS_URL.format(cik10=resolved_cik))
            resp.raise_for_status()
            facts_json = resp.json()
        return {
            "symbol": sym,
            "cik": resolved_cik,
            "facts": extract_xbrl_facts_summary(facts_json),
            "provider": "sec_edgar",
            "label": "official_filing",
        }
