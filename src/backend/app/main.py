from collections.abc import Awaitable, Callable
from uuid import uuid4

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.api.v1 import (
    audit,
    auth,
    chat,
    collections,
    families,
    ops,
    payment_plans,
    promises,
    receipts,
    reports,
    review,
    risk,
    settings,
    statements,
)
from app.core.config import get_settings
from app.core.database import engine
from app.core.errors import AppError, app_error_handler

structlog.configure(processors=[structlog.processors.JSONRenderer()])
log = structlog.get_logger()

_is_prod = get_settings().app_env == "production"
app = FastAPI(
    title="EduMatch API",
    version="0.1.0",
    docs_url=None if _is_prod else "/docs",
    redoc_url=None if _is_prod else "/redoc",
    openapi_url=None if _is_prod else "/openapi.json",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in get_settings().cors_origins.split(",")],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Idempotency-Key",
        "X-API-Key",
        "X-Timestamp",
        "X-Signature",
        "X-School-Id",
        "X-CSRF-Protection",
    ],
    expose_headers=["Retry-After"],
)
app.add_exception_handler(AppError, app_error_handler)  # type: ignore[arg-type]


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        media_type="application/problem+json",
        content={
            "type": "about:blank",
            "title": "Entrada inválida",
            "status": 422,
            "detail": "Revise los datos enviados",
            "code": "VALIDATION_ERROR",
            "request_id": getattr(request.state, "request_id", None),
        },
    )


@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError) -> JSONResponse:
    # Una restricción de la base (UNIQUE o los triggers del ledger) rechazó la escritura,
    # casi siempre por dos operaciones simultáneas: es un conflicto, no un error interno.
    # No se expone el detalle de la base (puede incluir datos).
    return JSONResponse(
        status_code=409,
        media_type="application/problem+json",
        content={
            "type": "about:blank",
            "title": "Conflicto",
            "status": 409,
            "detail": "La operación chocó con otra simultánea; recargue y vuelva a intentar",
            "code": "CONCURRENT_CONFLICT",
            "request_id": getattr(request.state, "request_id", None),
        },
    )


@app.middleware("http")
async def request_id_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request_id = str(uuid4())
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-Id"] = request_id
    log.info(
        "request",
        request_id=request_id,
        method=request.method,
        path=request.url.path,
        status=response.status_code,
    )
    return response


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
async def ready() -> dict[str, str]:
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception as exc:
        raise AppError(503, "DATABASE_UNAVAILABLE", "Base de datos no disponible") from exc
    return {"status": "ready"}


app.include_router(auth.router, prefix="/api/v1")
app.include_router(audit.router, prefix="/api/v1")
app.include_router(chat.router, prefix="/api/v1")
app.include_router(collections.router, prefix="/api/v1")
app.include_router(families.router, prefix="/api/v1")
app.include_router(ops.router, prefix="/api/v1")
app.include_router(payment_plans.router, prefix="/api/v1")
app.include_router(promises.router, prefix="/api/v1")
app.include_router(risk.router, prefix="/api/v1")
app.include_router(reports.router, prefix="/api/v1")
app.include_router(receipts.router, prefix="/api/v1")
app.include_router(statements.router, prefix="/api/v1")
app.include_router(review.router, prefix="/api/v1")
app.include_router(settings.router, prefix="/api/v1")
