from decimal import Decimal
from pydantic import BaseModel, Field, field_validator


class ConversionRequest(BaseModel):
    from_currency: str = Field(min_length=2, max_length=12)
    to_currency: str = Field(min_length=2, max_length=12)
    amount: Decimal = Field(gt=0, max_digits=30, decimal_places=12)

    @field_validator("from_currency", "to_currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.strip().upper()


class ConversionResponse(BaseModel):
    from_currency: str
    to_currency: str
    amount: Decimal
    converted_amount: Decimal
    exchange_rate: Decimal
    rate_source: str
    last_updated: str
    rate_status: str
