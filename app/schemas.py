from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ProjectIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    owner: str
    monthly_budget: float = Field(default=50.0, ge=0)


class ProjectOut(ProjectIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime


class ResourceIn(BaseModel):
    name: str
    kind: Literal["vm", "storage", "database", "function"]
    provider: Literal["aws", "azure", "gcp"]
    region: str = "us-east-1"
    size: str
    hourly_cost: float | None = Field(default=None, ge=0, description="Bo'sh bo'lsa katalogdan olinadi")


class ResourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    name: str
    kind: str
    provider: str
    region: str
    size: str
    status: str
    hourly_cost: float
    monthly_cost: float
    created_at: datetime


class StatusIn(BaseModel):
    status: Literal["running", "stopped"]


class CostReport(BaseModel):
    project_id: int
    project: str
    monthly_budget: float
    estimated_monthly_cost: float
    budget_used_percent: float
    over_budget: bool
    by_provider: dict[str, float]
    by_kind: dict[str, float]
    recommendations: list[str]


class FileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    key: str
    filename: str
    size_bytes: int
    content_type: str
    backend: str
    created_at: datetime
