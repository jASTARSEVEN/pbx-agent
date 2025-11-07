"""
Test reverse LDAP lookup - find name by extension
"""
from dotenv import load_dotenv
from ldap_lookup import connect_ldap
import os

load_dotenv()

def lookup_name_by_extension(extension: str):
    """Look up a person's name by their extension"""
    print(f"Looking up extension {extension}...")

    try:
        conn = connect_ldap()
        base_dn = os.getenv('VODIA_LDAP_BASE_DN', 'ou=people')

        # Search for the extension in telephoneNumber field
        search_filter = f'(telephoneNumber={extension})'

        conn.search(
            search_base=base_dn,
            search_filter=search_filter,
            attributes=['cn', 'sn', 'gn', 'telephoneNumber', 'mail']
        )

        if not conn.entries:
            print(f"[WARN] No user found with extension {extension}")
            return None

        if len(conn.entries) > 1:
            print(f"[WARN] Multiple users found with extension {extension}:")
            for entry in conn.entries:
                print(f"  - {entry.cn if hasattr(entry, 'cn') else 'Unknown'}")
            return None

        # Found exactly one match
        entry = conn.entries[0]

        print(f"\n[OK] Found user:")
        print(f"  Common Name: {entry.cn if hasattr(entry, 'cn') else 'N/A'}")
        print(f"  Surname: {entry.sn if hasattr(entry, 'sn') else 'N/A'}")
        print(f"  Given Name: {entry.gn if hasattr(entry, 'gn') else 'N/A'}")
        print(f"  Extension: {entry.telephoneNumber if hasattr(entry, 'telephoneNumber') else 'N/A'}")
        if hasattr(entry, 'mail'):
            print(f"  Email: {entry.mail}")

        conn.unbind()
        return entry

    except Exception as e:
        print(f"[FAIL] Error looking up extension: {e}")
        return None

if __name__ == "__main__":
    print("=" * 60)
    print("LDAP Reverse Lookup Test")
    print("=" * 60)

    # Test with extension 233
    lookup_name_by_extension("233")

    print("\n" + "=" * 60)
    print("Test complete!")
    print("=" * 60)
