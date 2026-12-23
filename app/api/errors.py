from fastapi import Request
from fastapi.responses import JSONResponse

from app.services.errors import ServiceError


async def service_error_handler(
    _request: Request,
    error: ServiceError,
) -> JSONResponse:
    return JSONResponse(
        status_code=error.status_code,
        content={
            "error": {
                "code": error.code,
                "message": error.message,
                "details": [],
            }
        },
    )
