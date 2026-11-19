"""Export a Hub developer share folder or a separate text-only Agensi candidate."""
import argparse
from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=("share", "agensi"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if args.format == "agensi":
        command = [sys.executable, str(root / "tools/package_skill.py"), "motchi-hub"]
    else:
        command = [sys.executable, str(root / "plugins/progress-pet/distribution/package.py")]
    raise SystemExit(subprocess.call([*command, "--output", str(args.output)]))
