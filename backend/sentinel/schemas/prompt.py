"""Pydantic schemas for prompt versioning, A/B experiments, and project workspaces."""

from typing import Dict, List, Optional
from pydantic import BaseModel


class PromptVersionCreateSchema(BaseModel):
    connected_api_id: str
    content: str
    change_summary: Optional[str] = "Manual prompt version creation"


class ExperimentRunSchema(BaseModel):
    connected_api_id: str
    name: str = "Candidate Prompt vs Healed Baseline"
    version_a_prompt: str
    version_b_prompt: str
    version_a_name: str = "Version A (Baseline)"
    version_b_name: str = "Version B (Healed Variant)"
    test_queries: Optional[List[Dict[str, str]]] = None


class ExperimentPromoteSchema(BaseModel):
    experiment_id: str
    winner_version: str = "B"
    promoted_prompt: str


class ProjectCreateSchema(BaseModel):
    name: str
    description: Optional[str] = None
    system_instructions: Optional[str] = None
    context_docs: Optional[str] = None
    default_model_id: Optional[str] = None


class ProjectUpdateSchema(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    system_instructions: Optional[str] = None
    context_docs: Optional[str] = None
    default_model_id: Optional[str] = None


class ProjectChatCreateSchema(BaseModel):
    title: Optional[str] = "New Conversation"


class ProjectMessageSendSchema(BaseModel):
    content: str
    connected_api_id: Optional[str] = None
