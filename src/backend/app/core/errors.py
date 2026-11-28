from fastapi import Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        detail: str,
        retry_after: int | None = None,
        columns: list[str] | None = None,
    ) -> None:
        self.status = status
        self.code = code
        self.detail = detail
        self.retry_after = retry_after
        self.columns = columns


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status,
        headers={"Retry-After": str(exc.retry_after)} if exc.retry_after is not None else None,
        media_type="application/problem+json",
        content={
            "type": "about:blank",
            "title": "Error de solicitud",
            "status": exc.status,
            "detail": exc.detail,
            "code": exc.code,
            "request_id": getattr(request.state, "request_id", None),
            **({"columns": exc.columns} if exc.columns is not None else {}),
        },
    )
