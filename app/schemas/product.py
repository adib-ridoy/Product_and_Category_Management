import re
from decimal import Decimal
from typing import Annotated

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StringConstraints,
    WithJsonSchema,
    field_serializer,
    model_validator,
)
from pydantic.json_schema import SkipJsonSchema


NonEmptyString = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1),
]
NonNegativeQuantity = Annotated[StrictInt, Field(ge=0)]
PositiveIdentifier = Annotated[StrictInt, Field(gt=0)]
_PRICE_PATTERN = re.compile(r"\d{1,8}(?:\.\d{1,2})?")


def _require_price_string(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("Price must be provided as a decimal string.")
    if _PRICE_PATTERN.fullmatch(value) is None:
        raise ValueError("Price must have up to two decimal places.")
    return value


PriceInput = Annotated[
    Decimal,
    BeforeValidator(_require_price_string),
    Field(ge=0, max_digits=10, decimal_places=2),
    WithJsonSchema(
        {
            "type": "string",
            "pattern": r"^\d{1,8}(?:\.\d{1,2})?$",
            "description": (
                "Non-negative decimal string with up to two decimal places."
            ),
        },
        mode="validation",
    ),
]


class ProductCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: NonEmptyString
    sku: NonEmptyString
    price: PriceInput
    quantity: NonNegativeQuantity
    is_active: StrictBool
    category_id: PositiveIdentifier


class ProductUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: NonEmptyString | SkipJsonSchema[None] = None
    sku: NonEmptyString | SkipJsonSchema[None] = None
    price: PriceInput | SkipJsonSchema[None] = None
    quantity: NonNegativeQuantity | SkipJsonSchema[None] = None
    is_active: StrictBool | SkipJsonSchema[None] = None
    category_id: PositiveIdentifier | SkipJsonSchema[None] = None

    @model_validator(mode="after")
    def validate_patch(self) -> "ProductUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided.")
        for field_name in self.model_fields_set:
            if getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null.")
        return self


class ProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    sku: str
    price: Decimal
    quantity: int
    is_active: bool
    category_id: int

    @field_serializer("price", when_used="json")
    def serialize_price(self, value: Decimal) -> str:
        return f"{value:.2f}"
