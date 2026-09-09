#!/usr/bin/env python3
"""
create_portal_user.py - Provision a web portal login for one person.

This does NOT create a new blockchain identity - it maps a portal
username/password to a person's EXISTING on-chain identity (their own
keystore directory + address). Run whitelist/whitelist-by-admin/
whitelist-judge via cli.py FIRST so the address is actually authorized
on-chain; this script only wires up the web login.

Usage:
    python create_portal_user.py \\
        --username sahal \\
        --full-name "Sahal Shaikh" \\
        --address 0x531787152F32cCfD61C9333e858c5f752a17AA6D \\
        --keystore-dir ./personal-keystores/sahal \\
        --role "Investigator - Forensic Lab"

If a person doesn't have their own personal-keystores/<name>/ directory
yet, generate one first:
    docker run --rm --user "$(id -u):$(id -g)" \\
        -v "$(pwd)/personal-keystores/sahal:/app/geth-data" \\
        integrity-fabric-app \\
        geth --datadir /app/geth-data account new --password /app/passphrase.txt
(then copy their address into the whitelist command and into --address here)
"""

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from app.web.models import PortalUser, init_db


def main():
    parser = argparse.ArgumentParser(description='Create a web portal login for a person')
    parser.add_argument('--username', required=True, help='Login username')
    parser.add_argument('--full-name', required=True, help='Display name')
    parser.add_argument('--address', required=True, help="Person's Ethereum address (must already be whitelisted on-chain)")
    parser.add_argument('--keystore-dir', required=True, help="Path to THIS PERSON's own keystore directory")
    parser.add_argument('--passphrase-file', default=None, help='Override passphrase file (default: keystores/passphrase.txt)')
    parser.add_argument('--role', required=True, help='Display role label, e.g. "Investigator", "Chief", "Judge", "Department Admin - Police"')
    parser.add_argument('--password', default=None, help='Portal login password (omit to be prompted securely)')

    args = parser.parse_args()

    if not Path(args.keystore_dir).exists():
        print(f"⚠  Warning: keystore dir '{args.keystore_dir}' does not exist yet on this machine.")
        print("   That's fine if you're provisioning ahead of generating the keystore, but")
        print("   login will fail to sign anything until the keystore file is actually there.")

    password = args.password
    if not password:
        password = getpass.getpass("Set portal login password: ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            print("✗ Passwords did not match.")
            return 1

    if PortalUser.get_by_username(args.username):
        print(f"✗ Username '{args.username}' already exists.")
        return 1

    init_db()
    user = PortalUser.create(
        username=args.username,
        password=password,
        full_name=args.full_name,
        eth_address=args.address,
        keystore_dir=args.keystore_dir,
        role_label=args.role,
        passphrase_file=args.passphrase_file,
    )

    print(f"✓ Portal login created for {user.full_name}")
    print(f"  Username:     {user.username}")
    print(f"  Address:      {user.eth_address}")
    print(f"  Keystore dir: {user.keystore_dir}")
    print(f"  Role label:   {user.role_label}")
    print()
    print("  Reminder: this only creates the WEB LOGIN. If this address isn't")
    print("  already whitelisted on-chain, run the appropriate cli.py whitelist")
    print("  command first, or portal actions will correctly fail on-chain.")
    return 0


if __name__ == '__main__':
    sys.exit(main())
