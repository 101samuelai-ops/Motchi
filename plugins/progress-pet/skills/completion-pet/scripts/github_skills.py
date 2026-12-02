"""Discover public SKILL.md files using GitHub CLI authentication."""
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
from urllib.parse import quote, unquote, urlsplit


def search(query):
    if not isinstance(query, str) or len(query) > 120:
        raise ValueError("Enter a skill search of up to 120 characters.")
    terms = re.findall(r"[\w-]+", query)
    if not any(re.search(r"\w", term) for term in terms):
        raise ValueError("Enter a name or keyword for the skill.")
    keywords = " ".join(f'"{term}"' for term in terms)
    candidates = [Path("/opt/homebrew/bin/gh"), Path("/usr/local/bin/gh")]
    if os.name == "nt":
        candidates = [Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "GitHub CLI/gh.exe"]
    command = shutil.which("gh") or next((str(path) for path in candidates if path.is_file()), None)
    if not command:
        raise ValueError("Install GitHub CLI and run gh auth login to search GitHub.")

    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    try:
        response = subprocess.run(
            [command, "api", "--hostname", "github.com", "--method", "GET", "search/code",
             "--raw-field", f"q={keywords} filename:SKILL.md is:public", "--field", "per_page=30"],
            capture_output=True, encoding="utf-8", errors="replace", timeout=12, **flags,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise ValueError("GitHub search did not respond. Try again shortly.") from None
    if response.returncode:
        error = response.stderr.lower()
        if "rate limit" in error or "http 429" in error:
            raise ValueError("GitHub's search limit was reached. Try again shortly.")
        if any(value in error for value in ("gh auth login", "http 401", "requires authentication")):
            raise ValueError("Sign in with gh auth login to search GitHub.")
        raise ValueError("GitHub search is unavailable. Check your GitHub CLI sign-in and connection.")
    try:
        payload = json.loads(response.stdout)
        return {"items": skill_links(payload["items"]), "partial": payload.get("incomplete_results") is True}
    except (ValueError, TypeError, KeyError):
        raise ValueError("GitHub returned an unreadable search response.") from None


def skill_links(items):
    if not isinstance(items, list):
        raise ValueError("Invalid search results.")
    results = []
    seen = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        repository = item.get("repository") or {}
        if not isinstance(repository, dict):
            continue
        name = repository.get("full_name", "")
        path = item.get("path", "")
        html_url = item.get("html_url", "")
        if not all(isinstance(value, str) for value in (name, path, html_url)):
            continue
        if repository.get("private") is not False or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", name):
            continue
        parts = path.split("/")
        if parts[-1] != "SKILL.md" or any(part in ("", ".", "..") for part in parts):
            continue
        url = urlsplit(html_url)
        prefix = f"/{name}/blob/"
        if url.scheme != "https" or url.netloc != "github.com" or not url.path.startswith(prefix):
            continue
        revision, _, target = url.path[len(prefix):].partition("/")
        if not re.fullmatch(r"[0-9a-f]{40}", revision) or unquote(target) != path:
            continue
        link = f"https://github.com{prefix}{revision}/{quote(path)}"
        if link in seen:
            continue
        seen.add(link)
        results.append({
            "name": PurePosixPath(path).parent.name or name.split("/")[1],
            "repository": name, "path": path,
            "url": link,
        })
    return results
