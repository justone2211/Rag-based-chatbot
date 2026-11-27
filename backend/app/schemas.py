from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class DocumentOut(BaseModel):
    id: UUID
    filename: str
    size_bytes: int
    page_count: int
    chunk_count: int
    status: Literal["processing", "ready", "failed"]
    error: str | None = None
    created_at: datetime


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=8000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=20)
    document_ids: list[UUID] | None = None   # None / empty -> search every ready document


class Source(BaseModel):
    index: int            # matches the [n] markers in the answer
    document_id: UUID
    filename: str
    page: int
    snippet: str
    score: float


class ChatResponse(BaseModel):
    answer: str
    sources: list[Source]
