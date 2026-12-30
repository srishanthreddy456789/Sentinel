"""Pydantic response schemas for tracked ML/LLM model entities."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


class ModelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    connected_api_id: Optional[str] = None
    developer_id: str
    name: str
    task: str
    model_type: str
    status: str
    baseline_accuracy: float
    current_accuracy: float
    created_at: Optional[datetime] = None
