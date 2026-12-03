"""FastAPI application entrypoint for MyStockApp (single-user, local-first)."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response

from agent.data_service.timeline_updater import DailyTimelineUpdater
from api.routes import agent_tools_router, read_router, watchlist_router
from api.storage.init_db import init_all_databases
from config.settings import Settings, get_settings


class NoCacheStaticFiles(StaticFiles):
    """Serve static frontend assets with must-revalidate headers to prevent stale ES module cache."""

    async def get_response(self, path: str, scope) -> Response:
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the single-user MyStockApp FastAPI application."""
    resolved = settings or get_settings()
    init_all_databases(resolved)
    updater = DailyTimelineUpdater(settings=resolved)

    @asynccontextmanager
    async def lifespan(_app_instance: FastAPI):
        if resolved.timeline_auto_refresh_enabled:
            await updater.start()
        try:
            yield
        finally:
            await updater.stop()

    application = FastAPI(
        title="MyStockApp",
        description="Single-user US equity & ETF research, backtesting, DCA paper trading, and portfolio tracking API.",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.settings = resolved
    application.state.timeline_updater = updater

    application.include_router(read_router)
    application.include_router(watchlist_router)
    application.include_router(agent_tools_router)

    web_dir = (resolved.project_root / "web").resolve()
    if web_dir.is_dir():
        application.mount("/web", NoCacheStaticFiles(directory=str(web_dir)), name="web")

    @application.get("/", include_in_schema=False)
    def serve_dashboard():
        dashboard = web_dir / "pages" / "dashboard.html"
        if dashboard.is_file():
            return FileResponse(dashboard, headers={"Cache-Control": "no-cache, must-revalidate"})
        return JSONResponse({"status": "ok", "service": "MyStockApp", "docs": "/docs"})

    return application


app = create_app()
