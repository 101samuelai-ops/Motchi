#!/usr/bin/env python3
"""Compatibility entry point; canonical calendar source is at repository root."""
from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    source = Path(__file__).resolve().parents[3] / 'smart-digital-calendar/android/preview.py'
    raise SystemExit(subprocess.call([sys.executable, str(source), *sys.argv[1:]]))
