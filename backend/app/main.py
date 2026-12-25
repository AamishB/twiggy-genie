from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import auth, catalogue, eval
from app.api import cart as cart_api
from app.api import orders as orders_api
from app.config import get_settings
from app.core.errors import TwiggyError


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=f"{settings.app_name} API", version="0.1.0")

    @app.get("/health", tags=["ops"])
    def health() -> dict[str, str]:
        return {"status": "ok", "environment": settings.environment}

    app.include_router(auth.router)
    app.include_router(eval.router)
    
    @app.exception_handler(TwiggyError)
    def handle_twiggy_error(request: Request, error: TwiggyError) -> JSONResponse:
        return JSONResponse(
            status_code=error.status, content={"error": {"code": error.code, "message": error.message, "details": error.details}},
        )

    app.include_router(catalogue.router)
    app.include_router(cart_api.router)
    app.include_router(orders_api.router)
    return app


app = create_app()