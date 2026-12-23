from fastapi import FastAPI

from app.api.errors import service_error_handler
from app.api.v1.categories import router as categories_router
from app.api.v1.products import router as products_router
from app.api.v1.summary import router as summary_router
from app.services.errors import ServiceError


app = FastAPI(
    title="Product and Category Management API",
    version="0.1.0",
)
app.add_exception_handler(ServiceError, service_error_handler)
app.include_router(categories_router, prefix="/api/v1")
app.include_router(products_router, prefix="/api/v1")
app.include_router(summary_router, prefix="/api/v1")
