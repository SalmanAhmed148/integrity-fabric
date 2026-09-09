#!/usr/bin/env python3
"""
reset_portal_password.py - Reset a forgotten portal login password.

This only resets the WEB LOGIN password (session auth). It never touches
the person's keystore passphrase or private key - those are untouched by
this script, so on-chain signing identity is unaffected.

Usage:
    python reset_portal_password.py --username salman
"""

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from app.web.models import PortalUser


def main():
    parser = argparse.ArgumentParser(description='Reset a portal user login password')
    parser.add_argument('--username', required=True)
    parser.add_argument('--password', default=None, help='New password (omit to be prompted securely)')
    args = parser.parse_args()

    user = PortalUser.get_by_username(args.username)
    if user is None:
        print(f"✗ No portal user found with username '{args.username}'.")
        return 1

    password = args.password
    if not password:
        password = getpass.getpass("New portal login password: ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            print("✗ Passwords did not match.")
            return 1

    user.set_password(password)
    print(f"✓ Password reset for {user.full_name} ({user.username}).")
    return 0


if __name__ == '__main__':
    sys.exit(main())
