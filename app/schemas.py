from __future__ import annotations

from decimal import Decimal
from enum import Enum
from typing import Literal
from pydantic import BaseModel, Field


class ProposalStatus(str, Enum):
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"


class RequestedItem(BaseModel):
    description: str = Field(..., min_length = 1, description = "Job or scope in the customer's words")
    quantity: float | None = Field(default = None, gt = 0, description = "Numeric quantity if stated")
    unit: str | None = Field(default = None, description = "Unit in the customer's own words, e.g. sqft, rooms")


class CustomerRequest(BaseModel):
    items: list[RequestedItem] = Field(..., description = "Jobs mentioned in the request")
    timeline: str | None = Field(default = None, description = "Requested schedule or deadline")
    budget: float | None = Field(default = None, gt = 0, description = "Stated budget if any")
    unclear_notes: list[str] = Field(
        default_factory =  list,
        description = "Anything unclear or ambiguous in the request"
    )



class DraftLineItem(BaseModel):
    sku: str = Field(..., min_length = 1)
    quantity: float | None = Field(default = None, gt = 0)
    rationale: str | None = Field(default = None, description = "Brief mapping to customer request")

class DraftProposal(BaseModel):
    items: list[DraftLineItem] = Field(..., description = "Catalogue items that match the request")
    unmatched_requests: list[str] = Field(
        default_factory = list,
        description = "Customer items with no matching catalogue SKU"
    )
    assumptions: list[str] = Field(default_factory = list)

class LineItem(BaseModel):
    sku: str
    name: str
    unit: str
    quantity: Decimal | None = Field(default = None, gt = 0)
    unit_price: Decimal = Field(..., gt = 0)
    total: Decimal | None = Field(default = None, gt = 0)
    status: Literal["valid", "flagged"] = "valid"
    flag_reason: str | None = None


class Proposal(BaseModel):
    raw_request: str
    unmatched_requests: list[str] = Field(default_factory = list)
    proposal_id: str | None = None
    customer_request: CustomerRequest
    items: list[LineItem] = Field(default_factory = list)
    subtotal: Decimal = Field(default = Decimal("0.00"), ge = 0)
    status: ProposalStatus = ProposalStatus.PENDING_REVIEW
    flags: list[str] = Field(default_factory = list)
    assumptions: list[str] = Field(default_factory = list)