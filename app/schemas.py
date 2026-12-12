"""Request and response bodies. Pydantic checks every request before any SQL runs."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Money = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]
Size = Annotated[Decimal, Field(gt=0, le=25, multiple_of=Decimal("0.5"))]
Condition = Literal["new", "like_new", "used"]
# "sold" is not here: only POST /sales may sell a pair
EditableStatus = Literal["in_stock", "listed", "returned"]
Status = Literal["in_stock", "listed", "sold", "returned"]


class PairCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_id: int
    size: Size
    condition: Condition
    purchase_price: Money
    purchased_at: date
    source: str | None = Field(default=None, max_length=100)
    status: Literal["in_stock", "listed"] = "in_stock"


class PairUpdate(BaseModel):
    """Every field is optional; only the fields sent are changed."""

    model_config = ConfigDict(extra="forbid")

    size: Size | None = None
    condition: Condition | None = None
    purchase_price: Money | None = None
    purchased_at: date | None = None
    source: str | None = Field(default=None, max_length=100)
    status: EditableStatus | None = None


class Pair(BaseModel):
    pair_id: int
    model_id: int
    brand: str
    model: str
    colorway: str | None
    sku: str
    size: Decimal
    condition: str
    purchase_price: Decimal
    purchased_at: date
    source: str | None
    status: Status


class SaleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pair_id: int
    channel_id: int
    sale_price: Money
    fee: Money = Decimal("0")
    shipping: Money = Decimal("0")
    sold_at: date | None = None


class Sale(BaseModel):
    sale_id: int
    pair_id: int
    channel_id: int
    channel: str
    sale_price: Decimal
    fee: Decimal
    shipping: Decimal
    sold_at: date
    profit: Decimal


class Model(BaseModel):
    model_id: int
    brand: str
    name: str
    colorway: str | None
    sku: str


class Channel(BaseModel):
    channel_id: int
    name: str


class PairSummary(BaseModel):
    counts: dict[Status, int]
    stock_value: Decimal
