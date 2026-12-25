from typing import Annotated

from pydantic import Field, StrictInt


PositiveIdentifier = Annotated[StrictInt, Field(gt=0)]
