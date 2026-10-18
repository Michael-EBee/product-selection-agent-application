"""Explicit manual supply and storage assumptions; no editable business parameters."""
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

def nonblank(value):
    if not value.strip():
        raise ValueError('An explicit value is required')
    return value


Text = Annotated[str, Field(min_length=1, max_length=4000), AfterValidator(nonblank)]


class SupplyDates(BaseModel):
    model_config = ConfigDict(extra='forbid')
    arrival: date | None
    available: str | None = Field(max_length=100)

    @field_validator('arrival')
    @classmethod
    def supported_arrival(cls, value):
        if value is not None and value.year > 9998:
            raise ValueError('Date must allow timezone and day-boundary conversion')
        return value

    @field_validator('available')
    @classmethod
    def date_or_zoned_instant(cls, value):
        if value is not None:
            if len(value) == 10:
                parsed = date.fromisoformat(value)
            else:
                parsed = datetime.fromisoformat(value)
                if parsed.utcoffset() is None:
                    raise ValueError('Saleable instant must include its timezone')
            if parsed.year > 9998 or parsed.year < 2:
                raise ValueError('Date must allow timezone and day-boundary conversion')
        return value


class StoragePlan(BaseModel):
    model_config = ConfigDict(extra='forbid')
    source_input_id: str
    warehouse_scope: Text
    valid_from: date
    valid_to: date
    aud_amount: str | None = Field(pattern=r'^\d+(\.\d+)?$', max_length=100)
    nature: Literal['plan','simulated']
    original_ref: Text
    basis: Text
    tax_basis: Text

    @model_validator(mode='after')
    def ordered_dates(self):
        if self.valid_from > self.valid_to:
            raise ValueError('Storage dates must be ordered')
        return self


class StorageReview(BaseModel):
    model_config = ConfigDict(extra='forbid')
    mode: Literal['keep','replace','unknown']
    basis: Text
    plans: list[StoragePlan] = Field(max_length=1000)

    @model_validator(mode='after')
    def explicit_plan(self):
        if (self.mode == 'replace') != bool(self.plans):
            raise ValueError('Replacement requires a plan; other modes cannot contain plans')
        return self


class ScenarioInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    target_input_id: str
    original: SupplyDates
    proposed: SupplyDates
    basis: Text
    nature: Literal['plan','simulated']
    storage: StorageReview


class ScenarioSave(ScenarioInput):
    request_key: Text = Field(max_length=100)
    confirm: Literal[True]


class ScenarioView(ScenarioInput):
    parent_analysis_id: str
    sku: str
    actor_id: str
    actor_name: str
    created_at: int


class SupplyPlanView(BaseModel):
    input_id: str
    values: dict
