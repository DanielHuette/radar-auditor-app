from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class _CrmRow(BaseModel):
    model_config = ConfigDict(extra="ignore")


class CrmCustomer(_CrmRow):
    id: UUID
    name: str
    contact_person: str | None = None
    email: str | None = None
    street: str | None = None
    postal_code: str | None = None
    city: str | None = None
    micro_employees: bool | None = None
    micro_turnover: bool | None = None


class CrmQuote(_CrmRow):
    id: UUID
    number: str
    customer_id: UUID
    status: str
    issue_date: date | None = None
    valid_until: date | None = None
    intro: str | None = None
    outro: str | None = None
    net: Decimal
    vat: Decimal
    gross: Decimal


class CrmQuoteItem(_CrmRow):
    id: UUID
    quote_id: UUID
    position: int
    product_id: UUID | None = None
    title: str
    description: str | None = None
    quantity: Decimal
    unit: str | None = None
    unit_price_net: Decimal
    vat_rate: Decimal


class CrmOrder(_CrmRow):
    id: UUID
    number: str
    customer_id: UUID
    quote_id: UUID | None = None
    title: str
    status: str


class CrmProduct(_CrmRow):
    id: UUID
    name: str
    description: str | None = None
    service_number: str | None = None
    radar_areas: list[str] = Field(default_factory=list)
