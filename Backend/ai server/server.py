#!/usr/bin/env python3
"""
server.py — Standard entrypoint matching the other Backend/*/server.* services.
Reads the configured port from ../shared/config/config.json and launches run_server.main().

Usage:
    python server.py
    python server.py --dev
"""
from run_server import main

if __name__ == "__main__":
    main()
