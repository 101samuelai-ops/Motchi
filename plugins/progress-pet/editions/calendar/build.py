#!/usr/bin/env python3
"""Calendar edition entry point; preserves the existing signed Android build."""
from pathlib import Path
import subprocess
import sys


if __name__ == '__main__':
    source = Path(__file__).resolve().parents[2] / 'android/build.py'
    raise SystemExit(subprocess.call([sys.executable, str(source), *sys.argv[1:]]))
