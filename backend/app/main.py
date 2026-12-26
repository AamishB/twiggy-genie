from collections.abc import Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import auth, catalogue, eval
from app.api import cart as cart_api
from app.api import chat as chat_api
from app.api import orders as orders_api
from app.config import get_settings
from app.core.errors import TwiggyError
from app.db.session import SessionLocal
from app.mcp.server import build_mcp


def create_app(session_factory: Callable[[], Any] = SessionLocal) -> FastAPI:
    settings = get_settings()
    mcp_server, mcp_app = build_mcp(session_factory)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # A mounted app's own lifespan never runs, so we start the MCP manager here
        async with mcp_server.session_manager.run():
            yield

    app = FastAPI(title=f"{settings.app_name} API", version="0.1.0", lifespan=lifespan)

    @app.exception_handler(TwiggyError)
    def handle_twiggy_error(request: Request, error: TwiggyError) -> JSONResponse:
        return JSONResponse(
            status_code=error.status,
            content={"error": {"code": error.code, "message": error.message, "details": error.details}},
        )

    @app.get("/health", tags=["ops"])
    def health() -> dict[str, str]:
        return {"status": "ok", "environment": settings.environment}

    app.include_router(auth.router)
    app.include_router(eval.router)
    app.include_router(catalogue.router)
    app.include_router(cart_api.router)
    app.include_router(orders_api.router)

    app.mount("/", mcp_app)  # must be last: it matches every path not handled above
    app.include_router(chat_api.router)
    return app


app = create_app()