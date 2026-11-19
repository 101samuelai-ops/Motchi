"""Deterministic text-only creator exports for the two current Motchi products."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MEMBERS = ("SKILL.md", "LICENSE.txt")


def package(product, output):
    if product not in ("motchi-companion", "motchi-hub"):
        raise ValueError("Unknown product")
    output = Path(output).resolve()
    manifest = output.with_suffix(".manifest.json")
    if output.exists() or manifest.exists() or output.suffix != ".zip":
        raise ValueError("Choose a new .zip filename")
    files = {}
    for name in MEMBERS:
        path = ROOT / product / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("Missing or linked skill member: " + name)
        data = path.read_bytes()
        data.decode("utf-8")
        files[product + "/" + name] = data
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name, (2026, 11, 19, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    with zipfile.ZipFile(output) as archive:
        if archive.testzip() or set(archive.namelist()) != set(files):
            raise ValueError("Archive verification failed")
        assert all(archive.read(k) == v for k, v in files.items())
    result = {"product": product, "version": "1.0.0", "kind": "creator-skill-export",
              "marketplaceApproved": False, "runtimeIncluded": False,
              "runtimeRequired": product == "motchi-hub",
              "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
              "files": {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}}
    manifest.write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("product", choices=("motchi-companion", "motchi-hub"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(package(args.product, args.output)))
