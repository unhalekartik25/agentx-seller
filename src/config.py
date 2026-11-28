"""Configuration & secret hygiene module for AgentX Challenge 2.

Follows non-negotiable security rules defined in .agents/rules/security.md.
"""

import os
import re
from pathlib import Path
from typing import Optional

try:
    from dotenv import load_dotenv

    # Load from repository root .env safely if present
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if env_path.exists():
        load_dotenv(dotenv_path=env_path)
except ImportError:
    pass

# Secret masking patterns
SECRET_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z-_]{35}"),               # Google API Key
    re.compile(r"sk-[a-zA-Z0-9_-]{20,}"),              # OpenAI API Key
    re.compile(r"gsk_[a-zA-Z0-9_-]{20,}"),             # Groq API Key
    re.compile(r"Bearer\s+[a-zA-Z0-9_\-\.]{20,}", re.I), # Generic Bearer Token
    re.compile(r"(?i)(api[_-]?key|secret|token)\s*[:=]\s*['\"][a-zA-Z0-9_\-]{8,}['\"]"),
]


def redact_secrets(text: str) -> str:
    """Mask potential secret patterns with [REDACTED]."""
    if not isinstance(text, str):
        text = str(text)

    redacted = text
    for pattern in SECRET_PATTERNS:
        redacted = pattern.sub("[REDACTED]", redacted)

    # Also mask whatever actual key might be in env if non-empty
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if api_key and len(api_key) >= 6:
        redacted = redacted.replace(api_key, "[REDACTED]")

    return redacted


def get_llm_api_key() -> str:
    """Safely return LLM_API_KEY or empty string if not set."""
    return os.getenv("LLM_API_KEY", "").strip()


def get_llm_provider() -> str:
    """Return LLM_PROVIDER, default 'gemini'."""
    return os.getenv("LLM_PROVIDER", "gemini").strip()


def get_llm_model() -> str:
    """Return LLM_MODEL, default 'gemini-2.5-flash'."""
    return os.getenv("LLM_MODEL", "gemini-2.5-flash").strip()


def is_offline_mode() -> bool:
    """Return True if LLM_API_KEY is unset or blank."""
    return len(get_llm_api_key()) == 0
