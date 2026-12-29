
"""Pydantic schemas for EnterpriseGenAI API requests and responses."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, validator

# ===== Authentication Schemas =====

class UserCreate(BaseModel):
    """Schema for user registration."""
    email: str = Field(..., description="User email address", max_length=255)
    password: str = Field(..., min_length=8, description="User password")
    full_name: str | None = Field(None, max_length=255, description="Full name")

    @validator('email')
    def validate_email(cls, v):
        if '@' not in v:
            raise ValueError('Invalid email address')
        return v.lower()


class UserLogin(BaseModel):
    """Schema for user login."""
    username: str = Field(..., description="Email or username")
    password: str = Field(..., description="Password")


class UserResponse(BaseModel):
    """Schema for user response."""
    id: int
    email: str
    full_name: str | None = None
    is_active: bool
    is_superuser: bool

    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    """Schema for authentication token response."""
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 3600
    user: UserResponse


# ===== Document Schemas =====

class DocumentUpload(BaseModel):
    """Schema for document upload."""
    filename: str = Field(..., description="Uploaded filename")
    file_type: str = Field(..., description="File type extension")
    file_size: int = Field(..., ge=0, le=10*1024*1024, description="File size in bytes")


class DocumentResponse(BaseModel):
    """Schema for document response."""
    id: int
    filename: str
    original_filename: str
    file_type: str
    file_size: int
    status: str
    page_count: int | None = None
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        validation_alias="doc_metadata"
    )
    created_at: datetime | None = None

    class Config:
        from_attributes = True
        populate_by_name = True


class DocumentList(BaseModel):
    """Schema for paginated document list."""
    documents: list[DocumentResponse]
    total: int
    page: int
    size: int
    pages: int


class DocumentMetadataUpdate(BaseModel):
    """Schema for updating document metadata."""
    key: str = Field(..., max_length=255, description="Metadata key")
    value: str = Field(..., max_length=500, description="Metadata value")


# ===== Classification Schemas =====

class ClassificationCreate(BaseModel):
    """Schema for creating a classification."""
    document_id: int = Field(..., ge=1, description="Document ID to classify")
    features: dict[str, Any] | None = Field(None, description="Text features for classification")


class ClassificationResponse(BaseModel):
    """Schema for classification response."""
    id: int
    document_id: int
    predicted_class: str
    confidence: float
    model_version: str
    created_at: datetime | None = None

    class Config:
        from_attributes = True


# ===== RAG Query Schemas =====

class RagQuery(BaseModel):
    """Schema for RAG query."""
    query: str = Field(..., min_length=1, max_length=2000, description="Search query")
    document_ids: list[int] | None = Field(None, description="Optional document IDs to search within")
    top_k: int | None = Field(None, ge=1, le=50, description="Number of results to return")


class RagQueryResponse(BaseModel):
    """Schema for RAG query response."""
    answer: str = Field(..., description="Grounded answer")
    sources: list[dict[str, Any]] = Field(default_factory=list, description="Source citations")
    context: str = Field(..., description="Retrieved context")
    retrieval_metadata: dict[str, Any] = Field(default_factory=dict, description="Retrieval metadata")
    citation_info: list[dict[str, Any]] = Field(default_factory=list, description="Citation information")


# ===== Approval Schemas =====

class ApprovalRequest(BaseModel):
    """Schema for approval request."""
    action: str = Field(..., min_length=1, description="Action to approve")
    resource_type: str = Field(..., min_length=1, description="Resource type")
    resource_id: int = Field(..., ge=1, description="Resource ID")
    reviewer_id: int | None = Field(None, description="Optional assigned reviewer")


class ApprovalResponse(BaseModel):
    """Schema for approval response."""
    approval_id: int
    action: str
    resource_type: str
    resource_id: int
    status: str
    reviewer_comments: str | None = None


# ===== Evaluation Schemas =====

class EvaluationCreate(BaseModel):
    """Schema for creating an evaluation."""
    name: str = Field(..., min_length=1, max_length=255, description="Evaluation name")
    description: str | None = Field(None, description="Evaluation description")
    questions: list[str] | None = Field(
        None, description="List of evaluation questions; if empty, uses default enterprise dataset"
    )
    ground_truth: dict[str, dict] | None = Field(
        None, description="Ground truth: mapping questions to relevant docs and reference answers"
    )


class EvaluationQuery(BaseModel):
    """Schema for evaluation query."""
    question: str = Field(..., min_length=1, description="Question to ask")


class EvaluationReport(BaseModel):
    """Schema for evaluation report."""
    evaluation_name: str
    total_questions: int
    questions_evaluated: int
    metrics: dict[str, Any]
    timestamp: str
    limitations: str


# ===== LangGraph Agent Schemas =====

class AgentState(BaseModel):
    """Schema for LangGraph agent state."""
    query: str = Field(..., description="User query")
    intent: str | None = Field(None, description="Identified intent")
    evidence: list[dict[str, Any]] = Field(default_factory=list, description="Retrieved evidence")
    answer: str | None = Field(None, description="Generated answer")
    sources: list[dict[str, Any]] = Field(default_factory=list, description="Source citations")
    approval_required: bool = Field(False, description="Whether approval is needed")
    approval_status: str | None = Field(None, description="Approval status")
    error: str | None = Field(None, description="Error message if any")
    step_counter: int = Field(0, ge=0, description="Workflow step counter")


class AgentIntent(BaseModel):
    """Schema for agent intent identification."""
    intent_type: str = Field(..., description="Type of intent (search, summarize, classify, etc.)")
    confidence: float = Field(..., ge=0, le=1, description="Classification confidence")
    parameters: dict[str, Any] = Field(default_factory=dict, description="Extracted parameters")


# ===== System Config Schemas =====

class SystemConfigUpdate(BaseModel):
    """Schema for system configuration update."""
    key: str = Field(..., min_length=1, max_length=255, description="Config key")
    value: str = Field(..., min_length=1, max_length=500, description="Config value")
    description: str | None = Field(None, description="Configuration description")
