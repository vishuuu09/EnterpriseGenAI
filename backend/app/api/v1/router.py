
"""API v1 router - main inclusion point for all enterprisegenai endpoints."""

import os
import uuid

from app.approvals import approve, create_approval, get_pending_approvals, reject
from app.core.config import settings
from app.core.database import get_db
from app.ingestion import process_document
from app.ml.classification import predict_classification
from app.models import Chunk, Classification, Document, Role, User
from app.rag.pipeline import RAGPipeline
from app.schemas import (
    ClassificationCreate,
    ClassificationResponse,
    DocumentList,
    DocumentResponse,
    EvaluationCreate,
    UserCreate,
    UserResponse,
)
from app.ml.evaluation import save_evaluation_results
from app.security.auth import (
    create_access_token,
    decode_token,
    get_hash_password,
    verify_password,
)
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

router = APIRouter(tags=["EnterpriseGenAI v1"])

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/v1/auth/login"
)


# ============================================================
# AUTHENTICATION ENDPOINTS
# ============================================================

@router.post(
    "/auth/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    user: UserCreate,
    db: Session = Depends(get_db),
):
    """Register a new user."""

    existing = db.query(User).filter(
        User.email == user.email
    ).first()

    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    hashed_password = get_hash_password(user.password)

    user_obj = User(
        email=user.email,
        hashed_password=hashed_password,
        full_name=user.full_name,
    )

    role = db.query(Role).filter(
        Role.name == "user"
    ).first()

    if not role:
        role = Role(
            name="user",
            description="Standard user role",
        )
        db.add(role)

    user_obj.roles.append(role)

    db.add(user_obj)
    db.commit()
    db.refresh(user_obj)

    return user_obj


@router.post("/auth/login")
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    """Login and get JWT token."""

    user = db.query(User).filter(
        User.email == form_data.username
    ).first()

    if not user or not verify_password(
        form_data.password,
        user.hashed_password,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    access_token = create_access_token(
        subject=user.id
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "roles": [role.name for role in user.roles],
        },
    }


@router.get("/auth/me", response_model=dict)
async def get_current_user_info(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    """Get current user information from JWT token."""

    payload = decode_token(token)
    user_id = payload.get("sub")

    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
        )

    user = db.query(User).filter(
        User.id == int(user_id)
    ).first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "is_active": user.is_active,
        "roles": [role.name for role in user.roles],
    }


# ============================================================
# DOCUMENT ENDPOINTS
# ============================================================

@router.post(
    "/documents/upload",
    response_model=DocumentResponse,
)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_info),
):
    """Upload a document and schedule background processing."""

    original_filename = file.filename or "document"

    ext = (
        original_filename.rsplit(".", 1)[-1].lower()
        if "." in original_filename
        else ""
    )

    if ext not in settings.allowed_extensions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "File type not allowed. "
                f"Allowed: {', '.join(settings.allowed_extensions)}"
            ),
        )

    content = await file.read()

    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )

    if len(content) > settings.max_upload_size:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "File too large. Maximum allowed: "
                f"{settings.max_upload_size // (1024 * 1024)} MB"
            ),
        )

    # Generate a safe server-side filename to prevent path traversal
    # and collisions between users uploading files with the same name.
    safe_filename = f"{uuid.uuid4().hex}.{ext}"

    upload_dir = os.path.abspath("data/uploads")
    os.makedirs(upload_dir, exist_ok=True)

    file_path = os.path.join(
        upload_dir,
        safe_filename,
    )

    with open(file_path, "wb") as output_file:
        output_file.write(content)

    user_id = (
        current_user["id"]
        if isinstance(current_user, dict)
        else current_user.id
    )

    doc = Document(
        filename=safe_filename,
        original_filename=original_filename,
        file_path=file_path,
        file_type=ext,
        file_size=len(content),
        status="Uploaded",
        owner_id=user_id,
    )

    try:
        db.add(doc)
        db.commit()
        db.refresh(doc)
    except Exception:
        db.rollback()

        if os.path.exists(file_path):
            os.remove(file_path)

        raise

    background_tasks.add_task(
        process_document,
        doc.id,
        file_path,
        ext,
    )

    return doc


@router.get(
    "/documents",
    response_model=DocumentList,
)
async def list_documents(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_info),
    skip: int = 0,
    limit: int = 100,
):
    """List documents belonging to the current user."""

    user_id = (
        current_user["id"]
        if isinstance(current_user, dict)
        else current_user.id
    )

    limit = max(1, min(limit, 100))
    skip = max(0, skip)

    query = db.query(Document).filter(
        Document.owner_id == user_id
    )

    total = query.count()

    documents = (
        query
        .order_by(Document.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    return DocumentList(
        documents=documents,
        total=total,
        page=skip // limit + 1,
        size=limit,
        pages=(total + limit - 1) // limit,
    )


@router.get(
    "/documents/{document_id}",
    response_model=DocumentResponse,
)
async def get_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_info),
):
    """Get document details."""

    doc = db.query(Document).filter(
        Document.id == document_id
    ).first()

    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    user_id = (
        current_user["id"]
        if isinstance(current_user, dict)
        else current_user.id
    )

    if doc.owner_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this document",
        )

    return doc


@router.post(
    "/documents/{document_id}/process",
    response_model=dict,
)
async def process_document_endpoint(
    document_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_info),
):
    """Trigger or retry document processing."""

    doc = db.query(Document).filter(
        Document.id == document_id
    ).first()

    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    user_id = (
        current_user["id"]
        if isinstance(current_user, dict)
        else current_user.id
    )

    if doc.owner_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to process this document",
        )

    # Atomically claim the document.
    # Only Uploaded and Failed documents are eligible.
    updated = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.owner_id == user_id,
            Document.status.in_(["Uploaded", "Failed"]),
        )
        .update(
            {"status": "Processing"},
            synchronize_session=False,
        )
    )

    if updated == 0:
        current_status = doc.status
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Document cannot be processed from its current "
                f"status: {current_status}"
            ),
        )

    db.commit()

    background_tasks.add_task(
        process_document,
        document_id,
        doc.file_path,
        doc.file_type,
    )

    return {
        "message": "Document processing started",
        "document_id": document_id,
        "status": "Processing",
    }


# ============================================================
# CLASSIFICATION ENDPOINTS
# ============================================================

@router.post(
    "/classifications",
    response_model=ClassificationResponse,
)
async def create_classification(
    classification: ClassificationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_info),
):
    """Create a classification for a document."""

    doc = db.query(Document).filter(
        Document.id == classification.document_id
    ).first()

    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    user_id = (
        current_user["id"]
        if isinstance(current_user, dict)
        else current_user.id
    )

    if doc.owner_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to classify this document",
        )

    chunks = (
        db.query(Chunk)
        .filter(Chunk.document_id == classification.document_id)
        .order_by(Chunk.chunk_index.asc())
        .all()
    )

    document_text = "\n\n".join(
        chunk.content.strip()
        for chunk in chunks
        if chunk.content and chunk.content.strip()
    )

    if not document_text:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No extracted document text is available for classification",
        )

    try:
        prediction, confidence = predict_classification(document_text)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    db_class = Classification(
        document_id=classification.document_id,
        predicted_class=prediction,
        confidence=confidence,
        model_version="tfidf-logreg-demo-v2",
        features=classification.features or {
            "source": "stored_document_chunks"
        },
    )

    db.add(db_class)
    db.commit()
    db.refresh(db_class)

    return db_class


@router.get(
    "/classifications/{document_id}",
    response_model=ClassificationResponse,
)
async def get_classification(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_info),
):
    """Get classification for a document."""

    db_class = db.query(Classification).filter(
        Classification.document_id == document_id
    ).first()

    if not db_class:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Classification not found for this document",
        )

    doc = db.query(Document).filter(
        Document.id == document_id
    ).first()

    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    user_id = (
        current_user["id"]
        if isinstance(current_user, dict)
        else current_user.id
    )

    if doc.owner_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this classification",
        )

    return db_class


# ============================================================
# RAG ENDPOINT
# ============================================================

@router.post(
    "/rag/query",
    response_model=dict,
)
async def rag_query(
    query: str,
    document_ids: list[int] | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_info),
):
    """Execute a RAG query."""

    pipeline = RAGPipeline(db)

    try:
        result = await pipeline.query(
            query=query,
            document_ids=document_ids,
            user_id=(
                current_user["id"]
                if isinstance(current_user, dict)
                else current_user.id
            ),
        )
        return result
    finally:
        pipeline.close()


# ============================================================
# APPROVAL ENDPOINTS
# ============================================================

@router.post(
    "/approvals/request",
    response_model=dict,
)
async def request_approval(
    action: str,
    resource_type: str,
    resource_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_info),
):
    """Request human approval for a sensitive action."""

    requester_id = (
        current_user["id"]
        if isinstance(current_user, dict)
        else current_user.id
    )

    approval = create_approval(
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        db=db,
        requester_id=requester_id,
    )

    return {
        "approval_id": approval.id,
        "action": approval.action,
        "status": approval.status,
        "created_at": approval.created_at,
    }


@router.get(
    "/approvals/pending",
    response_model=list[dict],
)
async def list_pending_approvals(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_info),
):
    """List pending approvals."""

    user_id = (
        current_user["id"]
        if isinstance(current_user, dict)
        else current_user.id
    )

    approvals = get_pending_approvals(
        db,
        user_id,
    )

    return [
        {
            "id": approval.id,
            "action": approval.action,
            "resource_type": approval.resource_type,
            "resource_id": approval.resource_id,
            "status": approval.status,
            "created_at": approval.created_at,
        }
        for approval in approvals
    ]


@router.post(
    "/approvals/{approval_id}/approve",
)
async def approve_action(
    approval_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_info),
):
    """Approve a pending action."""

    user_id = (
        current_user["id"]
        if isinstance(current_user, dict)
        else current_user.id
    )

    success = approve(
        approval_id,
        user_id,
        db,
    )

    if not success:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Unauthorized - insufficient permissions to approve",
        )

    return {
        "message": "Action approved successfully",
        "approval_id": approval_id,
    }


@router.post(
    "/approvals/{approval_id}/reject",
)
async def reject_action(
    approval_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_info),
):
    """Reject a pending action."""

    user_id = (
        current_user["id"]
        if isinstance(current_user, dict)
        else current_user.id
    )

    success = reject(
        approval_id,
        user_id,
        db,
    )

    if not success:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Unauthorized - insufficient permissions to reject",
        )

    return {
        "message": "Action rejected successfully",
        "approval_id": approval_id,
    }


# ============================================================
# EVALUATION ENDPOINTS
# ============================================================

@router.get(
    "/evaluation/datasets",
    response_model=list[dict],
)
async def list_evaluation_datasets(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_info),
):
    """List evaluation datasets."""

    from app.models import Evaluation

    user_id = (
        current_user["id"]
        if isinstance(current_user, dict)
        else current_user.id
    )

    evaluations = (
        db.query(Evaluation)
        .filter(Evaluation.created_by == user_id)
        .all()
    )

    return [
        {
            "id": evaluation.id,
            "name": evaluation.name,
            "description": evaluation.description,
            "status": evaluation.status,
            "questions_count": evaluation.questions_count,
        }
        for evaluation in evaluations
    ]


@router.get(
    "/evaluation/history",
)
async def get_evaluation_history(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_info),
):
    """Return paginated evaluation history for the authenticated user."""

    from app.models import Evaluation

    user_id = (
        current_user["id"]
        if isinstance(current_user, dict)
        else current_user.id
    )

    base_query = db.query(Evaluation).filter(
        Evaluation.created_by == user_id
    )

    total = base_query.count()

    evaluations = (
        base_query
        .order_by(Evaluation.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "items": [
            {
                "id": evaluation.id,
                "name": evaluation.name,
                "description": evaluation.description,
                "status": evaluation.status,
                "questions_count": evaluation.questions_count,
                "created_at": (
                    evaluation.created_at.isoformat()
                    if evaluation.created_at else None
                ),
                "completed_at": (
                    evaluation.completed_at.isoformat()
                    if evaluation.completed_at else None
                ),
            }
            for evaluation in evaluations
        ],
    }


@router.get(
    "/evaluation/history/{evaluation_id}",
)
async def get_evaluation_history_detail(
    evaluation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_info),
):
    """Return one evaluation only if it belongs to the authenticated user."""

    from app.models import Evaluation

    user_id = (
        current_user["id"]
        if isinstance(current_user, dict)
        else current_user.id
    )

    evaluation = (
        db.query(Evaluation)
        .filter(
            Evaluation.id == evaluation_id,
            Evaluation.created_by == user_id,
        )
        .first()
    )

    if evaluation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evaluation not found.",
        )

    return {
        "id": evaluation.id,
        "name": evaluation.name,
        "description": evaluation.description,
        "status": evaluation.status,
        "questions_count": evaluation.questions_count,
        "created_at": (
            evaluation.created_at.isoformat()
            if evaluation.created_at else None
        ),
        "completed_at": (
            evaluation.completed_at.isoformat()
            if evaluation.completed_at else None
        ),
        "results": evaluation.results or {},
    }


@router.post(
    "/evaluation/create",
    response_model=dict,
)
async def create_evaluation(
    evaluation_create: EvaluationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_info),
):
    """Create and execute a new evaluation from provided dataset.

    Accepts evaluation name, description, questions and ground-truth answers.
    Reuses existing evaluation engine to execute retrieval and answer quality.
    Saves results in existing Evaluation database model.
    Returns evaluation ID and execution results.
    """

    from app.ml.evaluation import run_evaluation, get_default_enterprise_dataset
    from app.rag.pipeline import RAGPipeline

    user_id = (
        current_user["id"]
        if isinstance(current_user, dict)
        else current_user.id
    )

    # Create RAG pipeline for the authenticated user
    pipeline = RAGPipeline(db)

    # Use the provided questions or fall back to default dataset
    questions = evaluation_create.questions
    if not questions:
        # Fall back to default dataset but mark it's the default
        default_dataset = get_default_enterprise_dataset()
        questions = default_dataset.get_questions()

    # Build ground truth dict from evaluation_create
    ground_truth = {}
    if evaluation_create.ground_truth:
        for i, question in enumerate(questions):
            ground_truth[question] = {
                "relevant_chunk_ids": [],
                "reference_answer": evaluation_create.ground_truth.get(question, {}).get("reference_answer"),
            }
    else:
        # No ground truth provided - use empty reference answers
        for question in questions:
            ground_truth[question] = {
                "relevant_chunk_ids": [],
                "reference_answer": "",
            }

    # Build the evaluation dataset
    from app.ml.evaluation import EvaluationDataset, EvaluationDatasetItem

    dataset = EvaluationDataset(name=evaluation_create.name or "user_created_eval")
    dataset.description = evaluation_create.description

    for i, question in enumerate(questions):
        item = EvaluationDatasetItem(
            question=question,
            expected_answer=ground_truth[question].get("reference_answer"),
            relevant_chunk_ids=ground_truth[question].get("relevant_chunk_ids", []),
        )
        dataset.add(question, expected_answer=ground_truth[question].get("reference_answer"))

    # Build the evaluation dataset
    from app.ml.evaluation import EvaluationDataset, EvaluationDatasetItem

    dataset = EvaluationDataset(name=evaluation_create.name or "user_created_eval")
    dataset.description = evaluation_create.description

    for i, question in enumerate(questions):
        item = EvaluationDatasetItem(
            question=question,
            expected_answer=ground_truth[question].get("reference_answer"),
            relevant_chunk_ids=ground_truth[question].get("relevant_chunk_ids", []),
        )
        dataset.add(question, expected_answer=ground_truth[question].get("reference_answer"))

    # Run the evaluation
    results = await run_evaluation(
        pipeline=pipeline,
        dataset=dataset,
        user_id=user_id,
        top_k=5,
        include_retrieval=True,
        include_answer_quality=True,
    )

    # Save results to database
    eval_record = save_evaluation_results(
        results=results,
        db_session=db,
        evaluation_name=evaluation_create.name or "user_created_eval",
        created_by_user_id=user_id,
    )

    return {
        "evaluation_id": eval_record.id,
        "name": eval_record.name,
        "status": eval_record.status,
        "questions_evaluated": eval_record.questions_count,
        "created_at": eval_record.created_at.isoformat() if eval_record.created_at else None,
        "completed_at": eval_record.completed_at.isoformat() if eval_record.completed_at else None,
        "results": eval_record.results,
        "message": "Evaluation created and executed successfully",
    }


# ============================================================
# HEALTH ENDPOINT
# ============================================================

@router.get(
    "/health",
    include_in_schema=False,
)
async def health():
    """Health check."""

    return {"status": "ok"}
