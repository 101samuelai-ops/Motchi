"""Export the agent-only Companion skill, without the Hub or native runtime."""
from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    tool = Path(__file__).resolve().parents[1] / "tools/package_skill.py"
    raise SystemExit(subprocess.call([sys.executable, str(tool), "motchi-companion", *sys.argv[1:]]))
