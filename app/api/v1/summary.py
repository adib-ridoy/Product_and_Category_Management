from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import get_summary_repository
from app.repositories import SummaryRepository
from app.schemas import SummaryRead


router = APIRouter(tags=["summary"])


@router.get("/summary", response_model=SummaryRead)
def get_summary(
    repository: Annotated[SummaryRepository, Depends(get_summary_repository)],
) -> SummaryRead:
    products, categories = repository.get_counts()
    return SummaryRead(
        total_products=products,
        total_categories=categories,
    )
