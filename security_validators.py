"""
Security Validators Module

This module provides security validation functions for the warm transfer system,
including extension validation, rate limiting, and SIP URI validation.
"""

import re
import logging
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Optional

logger = logging.getLogger(__name__)


class TransferRateLimiter:
    """
    Rate limiter for transfer attempts to prevent abuse.

    Tracks transfer attempts per caller and enforces limits.
    """

    def __init__(self, max_transfers: int = 3, window_minutes: int = 10):
        """
        Initialize rate limiter.

        Args:
            max_transfers: Maximum number of transfers allowed per window
            window_minutes: Time window in minutes
        """
        self.max_transfers = max_transfers
        self.window = timedelta(minutes=window_minutes)
        self.attempts = defaultdict(list)  # caller_id -> list of timestamps
        logger.info(f"Rate limiter initialized: {max_transfers} transfers per {window_minutes} minutes")

    def can_transfer(self, caller_id: str) -> bool:
        """
        Check if a caller can attempt a transfer.

        Args:
            caller_id: Unique identifier for the caller (e.g., phone number, participant ID)

        Returns:
            bool: True if transfer is allowed, False if rate limit exceeded
        """
        now = datetime.now()

        # Clean up old attempts outside the window
        self.attempts[caller_id] = [
            timestamp for timestamp in self.attempts[caller_id]
            if now - timestamp < self.window
        ]

        # Check if limit exceeded
        if len(self.attempts[caller_id]) >= self.max_transfers:
            logger.warning(
                f"Rate limit exceeded for caller {caller_id}: "
                f"{len(self.attempts[caller_id])} attempts in last {self.window.total_seconds() / 60} minutes"
            )
            return False

        # Record this attempt
        self.attempts[caller_id].append(now)
        logger.debug(
            f"Transfer attempt recorded for {caller_id}: "
            f"{len(self.attempts[caller_id])}/{self.max_transfers}"
        )
        return True

    def reset_caller(self, caller_id: str):
        """Reset the rate limit for a specific caller."""
        if caller_id in self.attempts:
            del self.attempts[caller_id]
            logger.info(f"Rate limit reset for caller: {caller_id}")


def validate_extension(extension: str) -> bool:
    """
    Validate that an extension number is safe to call.

    Checks:
    - Must be exactly 3 digits
    - Cannot be emergency numbers (000, 911, 112, 999, 110)

    Args:
        extension: Extension number to validate

    Returns:
        bool: True if valid and safe to call, False otherwise
    """
    # Must be exactly 3 digits
    if not re.match(r'^\d{3}$', extension):
        logger.warning(f"Extension validation failed: '{extension}' is not 3 digits")
        return False

    # Block emergency numbers
    BLOCKED_NUMBERS = {'000', '911', '112', '999', '110'}
    if extension in BLOCKED_NUMBERS:
        logger.error(f"SECURITY ALERT: Attempted to call emergency number: {extension}")
        return False

    logger.debug(f"Extension {extension} passed validation")
    return True


def validate_sip_uri(uri: str, allowed_domain: Optional[str] = None) -> bool:
    """
    Validate a SIP URI for security.

    Ensures the URI:
    - Matches SIP URI format
    - Points to allowed domain (if specified)
    - Extension part is valid

    Args:
        uri: SIP URI to validate (e.g., "sip:301@pbx.techpath.cloud")
        allowed_domain: Optional domain to restrict to (e.g., "pbx.techpath.cloud")

    Returns:
        bool: True if valid, False otherwise
    """
    # Match SIP URI pattern: sip:extension@domain
    pattern = r'^sip:(\d{3})@([\w\.\-]+)$'
    match = re.match(pattern, uri)

    if not match:
        logger.warning(f"SIP URI validation failed: invalid format '{uri}'")
        return False

    extension, domain = match.groups()

    # Validate extension part
    if not validate_extension(extension):
        return False

    # Validate domain if specified
    if allowed_domain and domain != allowed_domain:
        logger.warning(
            f"SIP URI validation failed: domain '{domain}' "
            f"does not match allowed domain '{allowed_domain}'"
        )
        return False

    logger.debug(f"SIP URI {uri} passed validation")
    return True


def sanitize_caller_input(text: str, max_length: int = 500) -> str:
    """
    Sanitize caller input to prevent injection attacks.

    Args:
        text: Input text from caller
        max_length: Maximum allowed length

    Returns:
        str: Sanitized text
    """
    # Truncate to max length
    text = text[:max_length]

    # Remove any control characters
    text = ''.join(char for char in text if char.isprintable() or char.isspace())

    # Trim whitespace
    text = text.strip()

    return text


def validate_ticket_number(ticket_number: str) -> bool:
    """
    Validate ticket number format.

    Args:
        ticket_number: Ticket number to validate

    Returns:
        bool: True if valid format
    """
    # ConnectWise tickets are typically numeric
    if not ticket_number.isdigit():
        logger.warning(f"Invalid ticket number format: '{ticket_number}'")
        return False

    # Reasonable length check (ConnectWise tickets are usually 4-7 digits)
    if len(ticket_number) < 1 or len(ticket_number) > 10:
        logger.warning(f"Ticket number length out of range: '{ticket_number}'")
        return False

    return True


# Global rate limiter instance
# Can be configured via environment variables if needed
transfer_rate_limiter = TransferRateLimiter(max_transfers=3, window_minutes=10)
