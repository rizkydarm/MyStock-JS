"""Daily NYSE session-aware background updater for cached OHLCV timelines."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from agent.data_service.data_hub import DataHub
from agent.data_service.validators import ALLOWED_US_INDICES, validate_us_ticker
from agent.data_service.yahoo_client import last_completed_nyse_trading_day
from api.storage.paper_dca_repo import PaperDcaRepo
from api.storage.parquet_store import ParquetStore
from api.storage.real_portfolio_repo import RealPortfolioRepo
from api.storage.watchlists_repo import WatchlistsRepo
from config.settings import Settings, get_settings

CORE_BENCHMARK_SYMBOLS: tuple[tuple[str, bool], ...] = (
    ("SPY", False),
    ("QQQ", False),
    ("VOO", False),
    ("^VIX", True),
)


class DailyTimelineUpdater:
    """Maintains daily OHLCV Parquet timelines while the FastAPI server is running."""

    def __init__(
        self,
        settings: Settings | None = None,
        hub_factory: Callable[[], DataHub] | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._hub_factory = hub_factory
        self._lock = threading.Lock()
        self._in_flight: set[str] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._loop_task: asyncio.Task[Any] | None = None
        self._swr_tasks: set[asyncio.Task[Any]] = set()
        self._stop_event: asyncio.Event | None = None
        self._thread_stop = threading.Event()
        self._running = False
        self._status: dict[str, Any] = {
            "last_sweep_at": None,
            "last_trading_day_checked": None,
            "tracked_symbols_count": 0,
            "refreshed_count": 0,
            "skipped_count": 0,
            "error_count": 0,
            "last_errors": [],
        }

    @property
    def is_running(self) -> bool:
        return self._running

    def _make_hub(self) -> DataHub:
        if self._hub_factory is not None:
            return self._hub_factory()
        return DataHub(settings=self.settings)

    def collect_tracked_symbols(self) -> list[tuple[str, bool]]:
        """Collect unique tracked symbols from benchmarks, watchlists, ledgers, and Parquet cache."""
        ordered: dict[str, bool] = {}

        def _add(raw_symbol: Any, allow_index: bool = False) -> None:
            if not raw_symbol:
                return
            candidate = str(raw_symbol).strip().upper()
            is_idx = candidate in ALLOWED_US_INDICES
            try:
                norm = validate_us_ticker(candidate, allow_index=allow_index or is_idx)
            except ValueError:
                return
            ordered.setdefault(norm, norm.startswith("^"))

        for sym, allow_idx in CORE_BENCHMARK_SYMBOLS:
            _add(sym, allow_index=allow_idx)

        try:
            for wl in WatchlistsRepo(self.settings).list_watchlists():
                for sym in wl.get("symbols") or []:
                    _add(sym)
        except Exception:  # noqa: BLE001
            pass

        try:
            paper_repo = PaperDcaRepo(self.settings)
            cfg = paper_repo.get_config()
            for sym in (cfg.get("target_weights") or {}).keys():
                _add(sym)
            raw_ledger = paper_repo.get_raw_ledger()
            for trade in raw_ledger.get("trades") or []:
                _add(trade.get("symbol"))
        except Exception:  # noqa: BLE001
            pass

        try:
            for holding in RealPortfolioRepo(self.settings).list_holdings():
                _add(holding.get("ticker"))
        except Exception:  # noqa: BLE001
            pass

        try:
            for sym in ParquetStore(self.settings).list_cached_symbols():
                _add(sym, allow_index=sym.startswith("^"))
        except Exception:  # noqa: BLE001
            pass

        return list(ordered.items())

    def sync_stale_symbols(
        self,
        now_ny: datetime | None = None,
        stop_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        """Refresh stale tracked symbols incrementally once per completed NYSE trading day."""
        symbols = self.collect_tracked_symbols()
        hub = self._make_hub()
        delay = max(0.0, float(self.settings.timeline_refresh_delay_seconds))
        expected_day = last_completed_nyse_trading_day(now_ny).isoformat()

        refreshed = 0
        skipped = 0
        errors: list[str] = []

        for sym, allow_index in symbols:
            if stop_event is not None and stop_event.is_set():
                break

            with self._lock:
                if sym in self._in_flight:
                    skipped += 1
                    continue
                self._in_flight.add(sym)

            try:
                res = hub.refresh_ohlcv_if_stale(sym, allow_index=allow_index, now_ny=now_ny)
                status = res.get("status")
                if status == "skipped_fresh":
                    skipped += 1
                else:
                    refreshed += 1
                    if delay > 0.0:
                        if stop_event is not None:
                            if stop_event.wait(delay):
                                break
                        else:
                            threading.Event().wait(delay)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{sym}: {exc}")
            finally:
                with self._lock:
                    self._in_flight.discard(sym)

        summary = {
            "last_sweep_at": datetime.now(timezone.utc).isoformat(),
            "last_trading_day_checked": expected_day,
            "tracked_symbols_count": len(symbols),
            "refreshed_count": refreshed,
            "skipped_count": skipped,
            "error_count": len(errors),
            "last_errors": errors[:5],
        }
        with self._lock:
            self._status.update(summary)
        return summary

    def _refresh_one(self, symbol: str, allow_index: bool) -> None:
        try:
            hub = self._make_hub()
            hub.refresh_ohlcv_if_stale(symbol, allow_index=allow_index)
        except Exception as exc:  # noqa: BLE001
            with self._lock:
                errs = list(self._status.get("last_errors") or [])
                errs.insert(0, f"{symbol}: {exc}")
                self._status["error_count"] = int(self._status.get("error_count", 0)) + 1
                self._status["last_errors"] = errs[:5]
        finally:
            with self._lock:
                self._in_flight.discard(symbol)

    def _spawn_swr_task(self, symbol: str, allow_index: bool) -> None:
        if not self._running or self._loop is None or self._loop.is_closed():
            with self._lock:
                self._in_flight.discard(symbol)
            return

        async def _runner() -> None:
            await asyncio.to_thread(self._refresh_one, symbol, allow_index)

        task = self._loop.create_task(_runner())
        self._swr_tasks.add(task)
        task.add_done_callback(self._swr_tasks.discard)

    def enqueue_symbol(self, symbol: str, allow_index: bool = False) -> bool:
        """Schedule a deduplicated non-blocking SWR incremental refresh for one symbol."""
        is_idx = symbol.strip().upper() in ALLOWED_US_INDICES
        try:
            sym = validate_us_ticker(symbol, allow_index=allow_index or is_idx)
        except ValueError:
            return False

        with self._lock:
            if sym in self._in_flight:
                return False
            self._in_flight.add(sym)

        loop = self._loop
        if loop is not None and not loop.is_closed() and self._running:
            try:
                loop.call_soon_threadsafe(self._spawn_swr_task, sym, sym.startswith("^"))
                return True
            except RuntimeError:
                with self._lock:
                    self._in_flight.discard(sym)
                return False

        t = threading.Thread(
            target=self._refresh_one,
            args=(sym, sym.startswith("^")),
            daemon=True,
            name=f"swr-{sym}",
        )
        t.start()
        return True

    async def _run_loop(self) -> None:
        assert self._stop_event is not None
        try:
            await asyncio.to_thread(self.sync_stale_symbols, None, self._thread_stop)
            interval = max(1, int(self.settings.timeline_check_interval_seconds))
            while not self._stop_event.is_set():
                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=interval)
                except asyncio.TimeoutError:
                    await asyncio.to_thread(self.sync_stale_symbols, None, self._thread_stop)
        except asyncio.CancelledError:
            raise

    async def start(self) -> None:
        """Start background startup catch-up sweep and periodic session checker."""
        if self._running:
            return
        self._loop = asyncio.get_running_loop()
        self._thread_stop.clear()
        self._stop_event = asyncio.Event()
        self._running = True
        self._loop_task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        """Stop background updater and await all in-flight tasks cleanly."""
        self._running = False
        self._thread_stop.set()
        if self._stop_event is not None:
            self._stop_event.set()

        tasks: list[asyncio.Task[Any]] = []
        if self._loop_task is not None:
            if not self._loop_task.done():
                self._loop_task.cancel()
            tasks.append(self._loop_task)
        for swr in list(self._swr_tasks):
            if not swr.done():
                swr.cancel()
            tasks.append(swr)

        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

        self._loop_task = None
        self._swr_tasks.clear()
        with self._lock:
            self._in_flight.clear()

    def get_status(self) -> dict[str, Any]:
        """Return read-only observability snapshot for /api/read/health."""
        with self._lock:
            return {
                "enabled": bool(self.settings.timeline_auto_refresh_enabled),
                "running": self._running,
                "check_interval_seconds": int(self.settings.timeline_check_interval_seconds),
                "in_flight": sorted(self._in_flight),
                **self._status,
            }
