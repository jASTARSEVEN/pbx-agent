"""
LDAP Lookup Module for Vodia PBX

This module provides utilities for looking up technician extensions from the
Vodia PBX LDAP directory.
"""

import os
import logging
from typing import Optional, List, Tuple
from ldap3 import Server, Connection, ALL, NONE, SUBTREE
from ldap3.core.exceptions import LDAPException

logger = logging.getLogger(__name__)


class LDAPLookupError(Exception):
    """Base exception for LDAP lookup errors"""
    pass


class MultipleMatchesError(LDAPLookupError):
    """Raised when multiple matches are found for a name"""
    pass


class NoMatchError(LDAPLookupError):
    """Raised when no matches are found for a name"""
    pass


def connect_ldap() -> Connection:
    """
    Establish connection to Vodia LDAP server.

    Returns:
        Connection: Active LDAP connection

    Raises:
        LDAPLookupError: If connection fails
    """
    try:
        host = os.getenv('VODIA_LDAP_HOST', 'pbx.techpath.cloud')
        port = int(os.getenv('VODIA_LDAP_PORT', '388'))
        use_ssl = os.getenv('VODIA_LDAP_USE_SSL', 'false').lower() == 'true'
        username = os.getenv('VODIA_LDAP_USERNAME')
        password = os.getenv('VODIA_LDAP_PASSWORD')

        if not username or not password:
            raise LDAPLookupError("LDAP credentials not configured in environment")

        # Create server object without requesting server info
        # Vodia LDAP doesn't support all standard LDAP schema attributes
        server = Server(host, port=port, use_ssl=use_ssl, get_info=NONE)

        # Create connection
        conn = Connection(
            server,
            user=username,
            password=password,
            auto_bind=True,
            raise_exceptions=True
        )

        logger.info(f"Connected to LDAP server: {host}:{port}")
        return conn

    except LDAPException as e:
        logger.error(f"LDAP connection failed: {e}")
        raise LDAPLookupError(f"Failed to connect to LDAP server: {e}")
    except Exception as e:
        logger.error(f"Unexpected error connecting to LDAP: {e}")
        raise LDAPLookupError(f"Unexpected LDAP error: {e}")


def lookup_extension_by_name(name: str) -> str:
    """
    Look up a technician's extension number by their name.

    Args:
        name: Technician's name (first name, last name, or full name)

    Returns:
        str: Extension number (e.g., "350")

    Raises:
        NoMatchError: If no matching technician is found
        MultipleMatchesError: If multiple technicians match the name
        LDAPLookupError: If LDAP query fails
    """
    conn = None
    try:
        conn = connect_ldap()
        base_dn = os.getenv('VODIA_LDAP_BASE_DN', 'ou=people')

        # Search filter: match surname (sn) or given name (gn)
        # Following Vodia's pattern: (|(sn=%)(gn=%))
        search_filter = f'(|(sn=*{name}*)(gn=*{name}*)(cn=*{name}*))'

        logger.info(f"Searching LDAP for: {name}")
        logger.debug(f"Base DN: {base_dn}, Filter: {search_filter}")

        # Perform search
        conn.search(
            search_base=base_dn,
            search_filter=search_filter,
            search_scope=SUBTREE,
            attributes=['cn', 'sn', 'gn', 'givenName', 'telephoneNumber', 'mobile', 'mobileTelephoneNumber']
        )

        if not conn.entries:
            logger.warning(f"No LDAP matches found for name: {name}")
            raise NoMatchError(f"No technician found with name: {name}")

        # Process results
        matches: List[Tuple[str, str]] = []
        for entry in conn.entries:
            # Try to get extension from telephoneNumber or mobileTelephoneNumber
            extension = None

            if hasattr(entry, 'telephoneNumber') and entry.telephoneNumber.value:
                extension = str(entry.telephoneNumber.value)
            elif hasattr(entry, 'mobileTelephoneNumber') and entry.mobileTelephoneNumber.value:
                extension = str(entry.mobileTelephoneNumber.value)
            elif hasattr(entry, 'mobile') and entry.mobile.value:
                extension = str(entry.mobile.value)

            if extension:
                # Extract just the extension number if it's in a URI format
                if '@' in extension:
                    extension = extension.split('@')[0].replace('sip:', '')

                # Get display name
                display_name = str(entry.cn.value) if hasattr(entry, 'cn') else name
                matches.append((extension, display_name))
                logger.debug(f"Found match: {display_name} -> {extension}")

        if not matches:
            raise NoMatchError(f"No extension number found for: {name}")

        if len(matches) > 1:
            # Log all matches
            match_list = ", ".join([f"{n} ({e})" for e, n in matches])
            logger.warning(f"Multiple matches found for '{name}': {match_list}")
            raise MultipleMatchesError(
                f"Multiple technicians found matching '{name}'. Please provide a more specific name."
            )

        extension, display_name = matches[0]
        logger.info(f"Found extension {extension} for {display_name}")
        return extension

    except (NoMatchError, MultipleMatchesError):
        # Re-raise these as-is
        raise
    except LDAPException as e:
        logger.error(f"LDAP search failed: {e}")
        raise LDAPLookupError(f"LDAP search error: {e}")
    except Exception as e:
        logger.error(f"Unexpected error during LDAP lookup: {e}")
        raise LDAPLookupError(f"Unexpected error: {e}")
    finally:
        if conn:
            conn.unbind()


def validate_extension(extension: str) -> bool:
    """
    Validate that an extension number is in the correct format and safe to call.

    Args:
        extension: Extension number to validate

    Returns:
        bool: True if extension is valid, False otherwise
    """
    import re

    # Must be exactly 3 digits
    if not re.match(r'^\d{3}$', extension):
        logger.warning(f"Invalid extension format: {extension} (must be 3 digits)")
        return False

    # Block emergency numbers
    blocked = {'000', '911', '112', '999', '110'}
    if extension in blocked:
        logger.error(f"Blocked emergency number: {extension}")
        return False

    logger.debug(f"Extension {extension} passed validation")
    return True


# Async wrapper for use in LiveKit agents
async def async_lookup_extension_by_name(name: str) -> str:
    """
    Async wrapper for lookup_extension_by_name.

    Args:
        name: Technician's name

    Returns:
        str: Extension number

    Raises:
        NoMatchError: If no matching technician is found
        MultipleMatchesError: If multiple technicians match the name
        LDAPLookupError: If LDAP query fails
    """
    import asyncio

    # Run synchronous LDAP lookup in thread pool to avoid blocking
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, lookup_extension_by_name, name)
