#!/usr/bin/env python3
"""
list_portal_users.py - Show every portal account with its exact ID and
username casing, so duplicate/near-duplicate accounts (e.g. 'salman' vs
'Salman') can be told apart before deleting or resetting either one.

Usage:
    python list_portal_users.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from app.web.models import PortalUser


def main():
    users = PortalUser.list_all()
    if not users:
        print("No portal users found.")
        return 0

    print(f"{'ID':<4} {'Username':<16} {'Full Name':<25} {'Address':<44} {'Keystore Dir'}")
    print("-" * 130)
    for u in users:
        print(f"{u.id:<4} {u.username:<16} {u.full_name:<25} {u.eth_address:<44} {u.keystore_dir}")

    # Flag likely duplicates: same address appearing under more than one row.
    seen = {}
    for u in users:
        seen.setdefault(u.eth_address.lower(), []).append(u)
    dupes = {addr: rows for addr, rows in seen.items() if len(rows) > 1}
    if dupes:
        print("\n⚠  Possible duplicate accounts (same address, multiple logins):")
        for addr, rows in dupes.items():
            ids = ', '.join(f"id={u.id} ({u.username})" for u in rows)
            print(f"  {addr}: {ids}")

    return 0


if __name__ == '__main__':
    sys.exit(main())
