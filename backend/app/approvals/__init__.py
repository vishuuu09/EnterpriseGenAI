"""Human-in-the-loop approval management module."""

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy import and_, or_, select, func
from sqlalchemy.orm import Session

from app.core.database import engine
from app.models import Approval, Base, Role, User

logger = logging.getLogger(__name__)


# Tables ensured externally
# Base.metadata.create_all(bind=engine)  # Skipped: ensured externally


def create_approval(
    action: str,
    resource_type: str,
    resource_id: int,
    db: Session,
    requester_id: int,
    reviewer_id: int | None = None,
) -> Optional[Approval]:
    """Create a new approval request.

    Prevents duplicate pending approvals for the same resource/action combination.

    Args:
        action: Description of the action to approve
        resource_type: Type of resource (e.g., "document", "classification")
        resource_id: ID of the resource
        db: Database session
        requester_id: ID of the user requesting the action
        reviewer_id: Optional ID of the assigned reviewer

    Returns:
        Created Approval object, or None if a pending approval already exists
    """
    # Check for duplicate pending approval for the same resource/action
    existing = db.execute(
        select(Approval).where(
            and_(
                Approval.resource_type == resource_type,
                Approval.resource_id == resource_id,
                Approval.action == action,
                Approval.status == "pending",
            )
        )
    ).scalar_one_or_none()

    if existing:
        logger.warning(
            f"Duplicate pending approval already exists for resource {resource_type}/{resource_id} "
            f"action '{action}': approval {existing.id}"
        )
        return existing

    approval = Approval(
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        status="pending",
        reviewer_id=reviewer_id,
        created_at=datetime.utcnow(),
    )

    db.add(approval)
    db.commit()
    db.refresh(approval)

    logger.info(f"Created approval request: {approval.id} for action: {action}")
    return approval


def get_pending_approvals(
    db: Session,
    user_id: int,
    assigned_only: bool = False,
) -> list[Approval]:
    """Get pending approvals for a user.

    Args:
        db: Database session
        user_id: ID of the user to check approvals for
        assigned_only: If True, only return approvals assigned to this user

    Returns:
        List of pending Approval objects
    """
    query = select(Approval).where(
        and_(
            Approval.status == "pending",
            or_(
                Approval.reviewer_id == user_id,
                # Also include unassigned pending approvals (not approved)
                and_(
                    Approval.reviewer_id.is_(None),
                    Approval.status != "approved",
                ),
            ),
        )
    )

    if assigned_only:
        query = select(Approval).where(
            and_(
                Approval.status == "pending",
                Approval.reviewer_id == user_id
            )
        )

    result = db.execute(query)
    return result.scalars().all()


def _has_reviewer_role(user_id: int, db: Session) -> bool:
    """Check if a user has the admin or reviewer role."""
    from app.models import Role, user_roles
    stmt = select(Role).join(user_roles).where(
        user_roles.c.user_id == user_id,
        Role.name.in_(["admin", "reviewer"])
    )
    result = db.execute(stmt)
    return result.scalar_one_or_none() is not None


def approve(approval_id: int, reviewer_id: int, db: Session) -> bool:
    """Approve a pending action with concurrency safety.

    Uses database-level locking to prevent race conditions when multiple
    users attempt to approve the same approval concurrently.

    Args:
        approval_id: ID of the approval request
        reviewer_id: ID of the reviewer approving
        db: Database session

    Returns:
        True if approval was successful
    """
    # Use SELECT FOR UPDATE to lock the row and prevent race conditions
    stmt = select(Approval).where(Approval.id == approval_id).with_for_update()
    result = db.execute(stmt)
    approval = result.scalar_one_or_none()

    if not approval:
        logger.error(f"Approval {approval_id} not found")
        return False

    if approval.status != "pending":
        logger.warning(f"Approval {approval_id} is not in pending status: {approval.status}")
        return False

    # Verify reviewer has admin or reviewer role
    if not _has_reviewer_role(reviewer_id, db):
        logger.warning(f"User {reviewer_id} does not have admin/reviewer role for approval {approval_id}")
        return False

    approval.status = "approved"
    approval.resolved_at = datetime.utcnow()
    approval.reviewer_id = reviewer_id

    db.commit()

    logger.info(f"Approval {approval_id} approved by user {reviewer_id}")
    return True


def reject(approval_id: int, reviewer_id: int, db: Session) -> bool:
    """Reject a pending action with concurrency safety.

    Uses database-level locking to prevent race conditions when multiple
    users attempt to reject the same approval concurrently.

    Args:
        approval_id: ID of the approval request
        reviewer_id: ID of the reviewer rejecting
        db: Database session

    Returns:
        True if rejection was successful
    """
    # Use SELECT FOR UPDATE to lock the row and prevent race conditions
    stmt = select(Approval).where(Approval.id == approval_id).with_for_update()
    result = db.execute(stmt)
    approval = result.scalar_one_or_none()

    if not approval:
        logger.error(f"Approval {approval_id} not found")
        return False

    if approval.status != "pending":
        logger.warning(f"Approval {approval_id} is not in pending status: {approval.status}")
        return False

    # Verify reviewer has admin or reviewer role
    if not _has_reviewer_role(reviewer_id, db):
        logger.warning(f"User {reviewer_id} does not have admin/reviewer role for approval {approval_id}")
        return False

    approval.status = "rejected"
    approval.resolved_at = datetime.utcnow()
    approval.reviewer_id = reviewer_id

    db.commit()

    logger.info(f"Approval {approval_id} rejected by user {reviewer_id}")
    return True


def get_approval(approval_id: int, db: Session) -> Approval | None:
    """Get a specific approval by ID."""
    stmt = select(Approval).where(Approval.id == approval_id)
    result = db.execute(stmt)
    return result.scalar_one_or_none()


def check_approval_required(
    approval_id: int,
    db: Session,
) -> bool:
    """Check if an approval is required and pending.

    Args:
        approval_id: ID of the approval request
        db: Database session

    Returns:
        True if approval is pending and required
    """
    approval = get_approval(approval_id, db)
    if not approval:
        return False

    return approval.status == "pending"