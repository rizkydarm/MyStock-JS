"""Three-way separated API routers: read, watchlist, and agent_tools."""

from api.routes.agent_tools import router as agent_tools_router
from api.routes.read import router as read_router
from api.routes.watchlist import router as watchlist_router

__all__ = [
    "agent_tools_router",
    "read_router",
    "watchlist_router",
]
