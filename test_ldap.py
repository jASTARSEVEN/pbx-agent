"""
Test script for LDAP lookup functionality
"""
import asyncio
from dotenv import load_dotenv
from ldap_lookup import (
    connect_ldap,
    lookup_extension_by_name,
    async_lookup_extension_by_name,
    validate_extension,
    LDAPLookupError,
    NoMatchError,
    MultipleMatchesError
)

# Load environment variables
load_dotenv()

def test_ldap_connection():
    """Test basic LDAP connection"""
    print("Testing LDAP connection...")
    try:
        conn = connect_ldap()
        if conn.bound:
            print("[OK] LDAP connection successful")
            conn.unbind()
            return True
        else:
            print("[FAIL] LDAP connection failed - not bound")
            return False
    except Exception as e:
        print(f"[FAIL] LDAP connection error: {e}")
        return False

def test_extension_validation():
    """Test extension validation logic"""
    print("\nTesting extension validation...")

    test_cases = [
        ("123", True, "Valid 3-digit extension"),
        ("254", True, "Valid extension 254"),
        ("999", True, "Valid extension 999"),
        ("911", False, "Emergency number (blocked)"),
        ("000", False, "Emergency number (blocked)"),
        ("12", False, "Too short"),
        ("1234", False, "Too long"),
        ("abc", False, "Non-numeric"),
    ]

    for ext, expected, description in test_cases:
        result = validate_extension(ext)
        status = "[OK]" if result == expected else "[FAIL]"
        print(f"{status} {description}: '{ext}' -> {result}")

def test_lookup_by_name():
    """Test looking up extensions by name"""
    print("\nTesting LDAP lookup by name...")

    # Test names - you should replace these with actual names from your LDAP
    test_names = [
        "Cameron",  # Your name - should find extension
        # Add more test names here
    ]

    for name in test_names:
        try:
            extension = lookup_extension_by_name(name)
            print(f"[OK] Found extension for '{name}': {extension}")
        except NoMatchError:
            print(f"[WARN] No match found for '{name}'")
        except MultipleMatchesError as e:
            print(f"[WARN] Multiple matches for '{name}': {e}")
        except LDAPLookupError as e:
            print(f"[FAIL] LDAP error for '{name}': {e}")

async def test_async_lookup():
    """Test async lookup wrapper"""
    print("\nTesting async LDAP lookup...")

    try:
        extension = await async_lookup_extension_by_name("Cameron")
        print(f"[OK] Async lookup successful: Cameron -> {extension}")
    except NoMatchError:
        print(f"[WARN] No match found for 'Cameron'")
    except MultipleMatchesError as e:
        print(f"[WARN] Multiple matches: {e}")
    except LDAPLookupError as e:
        print(f"[FAIL] LDAP error: {e}")

def main():
    """Run all tests"""
    print("=" * 60)
    print("LDAP Lookup Test Suite")
    print("=" * 60)

    # Test 1: Connection
    if not test_ldap_connection():
        print("\n[FAIL] LDAP connection failed - stopping tests")
        return

    # Test 2: Extension validation
    test_extension_validation()

    # Test 3: Lookup by name (synchronous)
    test_lookup_by_name()

    # Test 4: Async lookup
    print("\nRunning async tests...")
    asyncio.run(test_async_lookup())

    print("\n" + "=" * 60)
    print("Tests complete!")
    print("=" * 60)

if __name__ == "__main__":
    main()
