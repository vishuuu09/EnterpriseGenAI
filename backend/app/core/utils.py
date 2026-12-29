"""Core utilities and helpers for EnterpriseGenAI."""

import hashlib
import re
from datetime import UTC, datetime, timedelta
from typing import Any

from jose import JWTError, jwt
from passlib.context import CryptContext

from .config import settings


def generate_id() -> str:
    """Generate a unique ID."""
    return hashlib.uuid4().hex[:12]


def format_datetime(dt: datetime) -> str:
    """Format datetime to ISO string."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.utcnow().tzinfo)
    return dt.isoformat()


def parse_datetime(dt_str: str) -> datetime | None:
    """Parse ISO datetime string."""
    try:
        return datetime.fromisoformat(dt_str)
    except (ValueError, TypeError):
        return None


def sanitize_filename(filename: str) -> str:
    """Sanitize filename for safe file system storage."""
    # Remove or replace dangerous characters
    sanitized = re.sub(r'[<>:"/\\|?*]', '_', filename)
    # Limit length
    if len(sanitized) > 200:
        name, ext = sanitized.rsplit('.', 1) if '.' in sanitized else (sanitized, '')
        sanitized = name[:200-len(ext)-1] + '.' + ext if ext else name[:200]
    return sanitized


def validate_file_upload(
    filename: str,
    file_size: int,
    allowed_types: list[str] | None = None
) -> tuple[bool, str | None]:
    """Validate file upload.

    Returns:
        Tuple of (is_valid, error_message)
    """
    if allowed_types is None:
        allowed_types = settings.allowed_extensions

    # Check extension
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    if ext not in allowed_types:
        return False, f"File type '{ext}' not allowed. Allowed: {', '.join(allowed_types)}"

    # Check size
    max_size = settings.max_upload_size
    if file_size > max_size:
        max_mb = max_size // (1024 * 1024)
        return False, f"File size {file_size // (1024*1024)}MB exceeds limit of {max_mb}MB"

    # Check for empty filename
    if not filename.strip():
        return False, "Filename is empty"

    return True, None


def hash_password(password: str) -> str:
    """Hash a password using bcrypt."""
    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    """Verify password against hash."""
    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    return pwd_context.verify(plain, hashed)


def create_jwt_token(
    subject: str | int,
    expires_minutes: int | None = None,
) -> str:
    """Create a JWT access token."""
    from datetime import datetime

    if expires_minutes is None:
        expires_minutes = settings.access_token_expire_minutes

    expire = datetime.now(UTC) + timedelta(minutes=expires_minutes)
    to_encode = {"exp": expire, "sub": str(subject)}

    encoded = jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)
    return encoded


def decode_jwt_token(token: str) -> dict | None:
    """Decode and validate JWT token."""
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.algorithm]
        )
        return payload
    except JWTError:
        return None


def format_file_size(size_bytes: int) -> str:
    """Format file size in human-readable format."""
    if size_bytes == 0:
        return "0 B"

    size_names = ["B", "KB", "MB", "GB", "TB"]
    i = int(min(size_bytes.bit_length() / 8, len(size_names) - 1))
    p = 2**8 * i
    s = float(size_bytes) / p
    return f"{s:.2f} {size_names[i]}"


def truncate_text(text: str, max_length: int = 200) -> str:
    """Truncate text with ellipsis if needed."""
    if not text or len(text) <= max_length:
        return text
    return text[:max_length - 3] + "..."


def sanitize_query(query: str) -> str:
    """Sanitize user query to prevent injection."""
    if not query:
        return query

    # Remove potentially dangerous characters
    sanitized = re.sub(r'[<>`|;\'"]', '', query)

    # Normalize whitespace
    sanitized = ' '.join(sanitized.split())

    return sanitized.strip()


def deep_copy_dict(d: dict[str, Any]) -> dict[str, Any]:
    """Deep copy a dictionary (simple implementation)."""
    import copy
    return copy.deepcopy(d)


def remove_none_values(d: dict[str, Any]) -> dict[str, Any]:
    """Remove None values from a dictionary recursively."""
    if isinstance(d, dict):
        return {k: remove_none_values(v) for k, v in d.items() if v is not None}
    elif isinstance(d, list):
        return [remove_none_values(v) for v in d if v is not None]
    return d


def merge_dicts(*dicts: dict[str, Any]) -> dict[str, Any]:
    """Merge multiple dictionaries, later values take precedence."""
    result = {}
    for d in dicts:
        if d:
            result.update(d)
    return result