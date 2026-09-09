#!/usr/bin/env python3
"""
delete_portal_user.py - Remove a portal account by its exact numeric ID.

Deliberately keyed by ID, not username - usernames now match
case-insensitively (so 'salman' and 'Salman' can collide), and ID is the
only unambiguous way to pick exactly one row when duplicates exist. Run
list_portal_users.py first to find the ID you want to remove.

This only deletes the WEB LOGIN. It does not touch anything on-chain -
the underlying address stays whitelisted (or not) exactly as it was.

Usage:
    python delete_portal_user.py --id 3
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from app.web.models import PortalUser, get_db


def main():
    parser = argparse.ArgumentParser(description='Delete a portal account by exact ID')
    parser.add_argument('--id', type=int, required=True)
    args = parser.parse_args()

    user = PortalUser.get_by_id(args.id)
    if user is None:
        print(f"✗ No portal user found with id={args.id}.")
        return 1

    print(f"About to delete: id={user.id} username={user.username} "
          f"full_name={user.full_name} address={user.eth_address}")
    confirm = input("Type 'yes' to confirm deletion: ").strip().lower()
    if confirm != 'yes':
        print("Cancelled.")
        return 0

    conn = get_db()
    conn.execute("DELETE FROM portal_users WHERE id = ?", (args.id,))
    conn.commit()
    conn.close()

    print(f"✓ Deleted portal account id={args.id} ({user.username}).")
    return 0


if __name__ == '__main__':
    sys.exit(main())
