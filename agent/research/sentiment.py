"""Deterministic offline financial lexicon sentiment scorer (zero external LLM calls)."""

from __future__ import annotations

import re
from typing import Any

_TOKEN_RE = re.compile(r"[a-zA-Z][a-zA-Z\-']+")

_NEGATIONS: frozenset[str] = frozenset(
    {"not", "no", "never", "without", "neither", "nor", "hardly", "barely", "less", "unlikely"}
)

_POSITIVE_WORDS: frozenset[str] = frozenset(
    {
        "beat",
        "beats",
        "beating",
        "surge",
        "surges",
        "surged",
        "rally",
        "rallies",
        "rallied",
        "gain",
        "gains",
        "gained",
        "growth",
        "grow",
        "grows",
        "growing",
        "strong",
        "stronger",
        "strength",
        "upgrade",
        "upgrades",
        "upgraded",
        "outperform",
        "buy",
        "bullish",
        "record",
        "profit",
        "profitable",
        "profitability",
        "raise",
        "raised",
        "raises",
        "guidance",
        "dividend",
        "buyback",
        "repurchase",
        "expand",
        "expansion",
        "accelerate",
        "acceleration",
        "optimistic",
        "favorable",
        "resilient",
        "soar",
        "soars",
        "breakout",
        "upside",
        "recovery",
        "improve",
        "improved",
        "improving",
        "approval",
        "approved",
        "innovative",
        "opportunity",
        "momentum",
    }
)

_NEGATIVE_WORDS: frozenset[str] = frozenset(
    {
        "miss",
        "misses",
        "missed",
        "drop",
        "drops",
        "dropped",
        "fall",
        "falls",
        "fell",
        "decline",
        "declines",
        "declined",
        "weak",
        "weaker",
        "weakness",
        "downgrade",
        "downgrades",
        "downgraded",
        "underperform",
        "sell",
        "bearish",
        "loss",
        "losses",
        "cut",
        "cuts",
        "cutting",
        "slash",
        "slashed",
        "slowdown",
        "recession",
        "inflation",
        "tariff",
        "tariffs",
        "lawsuit",
        "investigation",
        "probe",
        "subpoena",
        "restatement",
        "default",
        "bankruptcy",
        "delisting",
        "impairment",
        "layoff",
        "layoffs",
        "halt",
        "halted",
        "warning",
        "risk",
        "risks",
        "volatility",
        "plunge",
        "plunges",
        "plunged",
        "slump",
        "slumped",
        "headwind",
        "headwinds",
        "pressure",
        "pressured",
        "shortfall",
        "downside",
        "concern",
        "concerns",
        "fraud",
    }
)


def score_text_sentiment(text: str) -> dict[str, Any]:
    """Deterministically score headline/summary sentiment in [-1.0, +1.0]."""
    tokens = [tok.lower() for tok in _TOKEN_RE.findall(str(text or ""))]
    pos_hits: list[str] = []
    neg_hits: list[str] = []
    pos_score = 0
    neg_score = 0

    for idx, tok in enumerate(tokens):
        negated = idx > 0 and tokens[idx - 1] in _NEGATIONS
        if tok in _POSITIVE_WORDS:
            if negated:
                neg_score += 1
                neg_hits.append(f"not_{tok}")
            else:
                pos_score += 1
                pos_hits.append(tok)
        elif tok in _NEGATIVE_WORDS:
            if negated:
                pos_score += 1
                pos_hits.append(f"not_{tok}")
            else:
                neg_score += 1
                neg_hits.append(tok)

    total = pos_score + neg_score
    score = round((pos_score - neg_score) / total, 4) if total > 0 else 0.0
    if score >= 0.2:
        label = "bullish"
    elif score <= -0.2:
        label = "bearish"
    else:
        label = "neutral"

    return {
        "score": score,
        "label": label,
        "positive_hits": pos_hits,
        "negative_hits": neg_hits,
        "method": "offline_financial_lexicon",
        "label_type": "computed",
    }


def score_news_items(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Attach deterministic sentiment scores to normalized news items and compute summary stats."""
    scored_items: list[dict[str, Any]] = []
    scores: list[float] = []
    counts = {"bullish": 0, "neutral": 0, "bearish": 0}

    for item in items:
        combined_text = f"{item.get('title', '')}. {item.get('summary', '')}".strip()
        sent = score_text_sentiment(combined_text)
        enriched = {**item, "sentiment": sent}
        scored_items.append(enriched)
        scores.append(float(sent["score"]))
        counts[sent["label"]] = counts.get(sent["label"], 0) + 1

    avg_score = round(sum(scores) / len(scores), 4) if scores else 0.0
    if avg_score >= 0.15:
        overall = "bullish"
    elif avg_score <= -0.15:
        overall = "bearish"
    else:
        overall = "neutral"

    return {
        "items": scored_items,
        "summary": {
            "count": len(scored_items),
            "avg_score": avg_score,
            "overall_label": overall,
            "bullish_count": counts["bullish"],
            "neutral_count": counts["neutral"],
            "bearish_count": counts["bearish"],
            "method": "offline_financial_lexicon",
            "label": "computed",
        },
    }
