#!/usr/bin/env python3
"""
run_portal.py - Entry point for the Integrity Fabric web portal.

Usage:
    python run_portal.py

Runs on http://127.0.0.1:5050 by default.
"""

import os
from app.web import create_app

app = create_app()

if __name__ == '__main__':
    port = int(os.getenv('PORTAL_PORT', 5050))
    app.run(host='0.0.0.0', port=port, debug=True, threaded=False)
