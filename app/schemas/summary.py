from pydantic import BaseModel


class SummaryRead(BaseModel):
    total_products: int
    total_categories: int
