"""Server-side agent authentication guard and browser-header blocker."""

from __future__ import annotations

import hmac

from fastapi import Header, HTTPException, Request, status

from api.auth.audit import AuditLogger
from config.settings import Settings, get_settings

BROWSER_FORBIDDEN_HEADERS: tuple[str, ...] = (
    "Origin",
    "Referer",
    "Sec-Fetch-Site",
    "Sec-Fetch-Mode",
    "Sec-Fetch-Dest",
)


def _resolve_settings(request: Request) -> Settings:
    app_settings = getattr(request.app.state, "settings", None)
    if isinstance(app_settings, Settings):
        return app_settings
    return get_settings()


def _detect_browser_headers(request: Request) -> list[str]:
    present: list[str] = []
    for header_name in BROWSER_FORBIDDEN_HEADERS:
        if header_name in request.headers:
            present.append(header_name)
    return present


def require_agent_auth(
    request: Request,
    x_agent_secret: str | None = Header(default=None, alias="X-Agent-Secret"),
) -> str:
    """FastAPI dependency enforcing server-side-only access to /api/agent-tools/*.

    1. Rejects any request carrying browser headers (Origin, Referer, Sec-Fetch-*)
       with HTTP 403.
    2. Requires X-Agent-Secret matching settings.agent_secret via hmac.compare_digest
       with HTTP 401 on missing or invalid secret.
    3. Logs every decision to audit_log.db.
    """
    settings = _resolve_settings(request)
    audit = AuditLogger(settings)
    endpoint = request.url.path
    action = request.method

    browser_headers = _detect_browser_headers(request)
    if browser_headers:
        audit.log(
            actor="browser_blocked",
            action=action,
            endpoint=endpoint,
            status="forbidden_browser_origin",
            detail={"headers": browser_headers},
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Browser-originated requests are forbidden on server-side agent tool endpoints "
                f"(detected headers: {', '.join(browser_headers)})."
            ),
        )

    expected_secret = settings.agent_secret.get_secret_value()
    provided_secret = x_agent_secret or ""
    if not provided_secret or not hmac.compare_digest(provided_secret, expected_secret):
        audit.log(
            actor="unauthorized",
            action=action,
            endpoint=endpoint,
            status="unauthorized",
            detail={"has_secret_header": bool(x_agent_secret)},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid X-Agent-Secret header.",
        )

    audit.log(
        actor="agent",
        action=action,
        endpoint=endpoint,
        status="allowed",
        detail={"query": str(request.url.query)},
    )
    return "agent"
