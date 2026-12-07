#!/bin/bash
# VentureFactory.AI Content Engine: bash run.sh "your raw idea"     (first time: bash run.sh --setup)
cd "$(dirname "$0")" || exit 1
exec python3 content_engine.py "$@"
