#!/usr/bin/env python3
"""
fix_portal_identity.py - Correct a portal account's keystore_dir/address
without touching their username or password.

Use this when a portal login was provisioned pointing at the wrong
keystore path (e.g. created before the keystore actually existed, or the
person's real identity lives somewhere else on disk).

Usage:
    python fix_portal_identity.py --username salman --keystore-dir ./personal-keystores/detective/keystore
    python fix_portal_identity.py --username salman --keystore-dir ./personal-keystores/detective/keystore --address 0x2A0a07c02Df40ADd8dE93E75D3459CDCE711Ec70
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from app.web.models import PortalUser, get_db


def main():
    parser = argparse.ArgumentParser(description="Fix a portal account's keystore/address mapping")
    parser.add_argument('--username', required=True)
    parser.add_argument('--keystore-dir', required=True, help='Correct path to the directory containing the UTC--* keystore file')
    parser.add_argument('--address', default=None, help='Only needed if the address is also wrong / ambiguous in that directory')
    parser.add_argument('--passphrase-file', default=None, help='Override passphrase file path if not the default')
    args = parser.parse_args()

    user = PortalUser.get_by_username(args.username)
    if user is None:
        print(f"✗ No portal user found with username '{args.username}'.")
        return 1

    if not Path(args.keystore_dir).exists():
        print(f"⚠  Warning: '{args.keystore_dir}' does not exist on this machine yet.")
        proceed = input("  Continue anyway? (y/n): ").lower()
        if proceed != 'y':
            return 1

    conn = get_db()
    conn.execute(
        "UPDATE portal_users SET keystore_dir = ?, eth_address = COALESCE(?, eth_address), passphrase_file = ? WHERE id = ?",
        (args.keystore_dir, args.address, args.passphrase_file, user.id),
    )
    conn.commit()
    conn.close()

    updated = PortalUser.get_by_username(args.username)
    print(f"✓ Updated {updated.full_name} ({updated.username})")
    print(f"  Keystore dir: {updated.keystore_dir}")
    print(f"  Address:      {updated.eth_address}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
