"""
Shared utilities for TechPath PBX Voice Agents

This package contains shared functionality used across multiple agents.
"""

from .session_manager import WarmTransferSessionManager, ConsultationAgent, TransferContext
from .ldap_lookup import async_lookup_extension_by_name, LDAPLookupError, NoMatchError, MultipleMatchesError
from .security_validators import transfer_rate_limiter, validate_extension
from .hold_music import HoldMusicPlayer, start_hold_music, stop_hold_music
from .instructions import SECURITY_GUARDRAILS, get_department_info

__all__ = [
    "WarmTransferSessionManager",
    "ConsultationAgent",
    "TransferContext",
    "async_lookup_extension_by_name",
    "LDAPLookupError",
    "NoMatchError",
    "MultipleMatchesError",
    "transfer_rate_limiter",
    "validate_extension",
    "HoldMusicPlayer",
    "start_hold_music",
    "stop_hold_music",
    "SECURITY_GUARDRAILS",
    "get_department_info",
]
