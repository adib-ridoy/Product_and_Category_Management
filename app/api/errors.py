import logging

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.services.errors import ServiceError


logger = logging.getLogger(__name__)


async def service_error_handler(
    _request: Request,
    error: Exception,
) -> JSONResponse:
    if not isinstance(error, ServiceError):
        raise TypeError("Expected ServiceError.") from error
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


async def validation_error_handler(
    _request: Request,
    error: Exception,
) -> JSONResponse:
    if not isinstance(error, RequestValidationError):
        raise TypeError("Expected RequestValidationError.") from error
    details = [
        {"field": list(item["loc"]), "message": item["msg"]}
        for item in error.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Request validation failed.",
                "details": details,
            }
        },
    )


async def http_error_handler(
    _request: Request,
    error: Exception,
) -> JSONResponse:
    if not isinstance(error, HTTPException):
        raise TypeError("Expected HTTPException.") from error
    codes = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}
    return JSONResponse(
        status_code=error.status_code,
        headers=error.headers,
        content={
            "error": {
                "code": codes.get(error.status_code, "HTTP_ERROR"),
                "message": (
                    error.detail
                    if isinstance(error.detail, str)
                    else "HTTP error."
                ),
                "details": [],
            }
        },
    )


async def unexpected_error_handler(
    _request: Request,
    error: Exception,
) -> JSONResponse:
    logger.error(
        "Unhandled request error",
        exc_info=(type(error), error, error.__traceback__),
    )
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "INTERNAL_SERVER_ERROR",
                "message": "An unexpected error occurred.",
                "details": [],
            }
        },
    )
