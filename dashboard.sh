#!/bin/bash
# Opens the VentureFactory.AI Content Engine dashboard in your browser.
cd "$(dirname "$0")" || exit 1
exec python3 dashboard.py
