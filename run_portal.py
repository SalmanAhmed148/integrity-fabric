#!/usr/bin/env python3
"""
run_portal.py - Entry point for the Integrity Fabric web portal.

Usage:
    python run_portal.py

Runs on http://127.0.0.1:5050 by default (deliberately NOT 5000/5001,
which are already used by the Flask-backend-per-node design in
docker-compose.yml and by IPFS's API - this is the standalone GUI
portal, separate from those). Single-threaded dev server is intentional
for now: signing goes through a decrypted-in-memory key per request, and
keeping it single-threaded avoids any chance of two requests interleaving
mid-signature during the testing phase. Revisit before any real
multi-user concurrent deployment.
"""

import os
from app.web import create_app

app = create_app()

if __name__ == '__main__':
    port = int(os.getenv('PORTAL_PORT', 5050))
    app.run(host='0.0.0.0', port=port, debug=True, threaded=False)
