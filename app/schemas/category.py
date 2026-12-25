from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator
from pydantic.json_schema import SkipJsonSchema

from app.schemas.common import PositiveIdentifier


NonEmptyString = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1),
]


class CategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: NonEmptyString
    parent_id: PositiveIdentifier | None = None


class CategoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: NonEmptyString | SkipJsonSchema[None] = None
    parent_id: PositiveIdentifier | None = None

    @model_validator(mode="after")
    def validate_patch(self) -> "CategoryUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided.")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("name cannot be null.")
        return self


class CategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    parent_id: int | None
