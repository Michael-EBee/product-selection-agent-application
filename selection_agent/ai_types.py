from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, JsonValue
from .decisions import Command, Text


class QuestionInput(Command):
    language: Literal['zh','en']
    question: Text = Field(max_length=2000)
    skus: list[str] = Field(min_length=1,max_length=5)
    window: Literal[7,30]
    topic: Literal['overview','windows','costs','history','risks']
    history_ids: list[str] = Field(max_length=3)


class AiRetry(Command):
    language: Literal['zh','en']


class AnswerClaim(BaseModel):
    model_config=ConfigDict(extra='forbid')
    evidence_id: str = Field(max_length=40)
    value: JsonValue


class AiAnswer(BaseModel):
    model_config=ConfigDict(extra='forbid')
    text: str = Field(min_length=1,max_length=8000)
    claims: list[AnswerClaim] = Field(max_length=100)
    citations: list[str] = Field(min_length=1,max_length=100)


class AiRequestView(BaseModel):
    id: str
    sequence: int
    analysis_id: str
    version_id: str
    scope: Literal['formal','test']
    actor_id: str
    actor_name: str
    language: Literal['zh','en']
    status: str
    provider_kind: str
    is_simulated: bool
    created_at: float
    started_at: float | None
    finished_at: float | None
    queue_seconds: float
    execution_seconds: float | None
    failure_code: str | None
    retry_of_id: str | None
    selection: dict
    request_body: dict
    sent_body: dict | None
    evidence_map: dict
    answer: AiAnswer | None


class ConversationView(BaseModel):
    analysis_id: str
    version_id: str
    total: int
    requests: list[AiRequestView]


class AiStatus(BaseModel):
    mode: str
    is_simulated: bool
    queued: int
    running: int
    deadline_seconds: float
