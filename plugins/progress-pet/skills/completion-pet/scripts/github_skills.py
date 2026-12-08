"""Discover public GitHub skills and save pinned copies in the local Hub library."""
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
import ssl
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.parse import quote, unquote, urlsplit
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile


MAX_ARCHIVE_BYTES = 32 * 1024 * 1024
MAX_SKILL_BYTES = 16 * 1024 * 1024
MAX_SKILL_FILES = 256
MAX_PREVIEW_BYTES = 64 * 1024


def search(query):
    if not isinstance(query, str) or len(query) > 120:
        raise ValueError("Enter a skill search of up to 120 characters.")
    terms = re.findall(r"[\w-]+", query)
    if not any(re.search(r"\w", term) for term in terms):
        raise ValueError("Enter a name or keyword for the skill.")
    keywords = " ".join(terms)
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
             "--raw-field", f"q={keywords} filename:SKILL.md", "--field", "per_page=50"],
            capture_output=True, encoding="utf-8", errors="replace", timeout=22, **flags,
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


def portable_part(part):
    return (part not in ("", ".", "..") and not part.endswith((" ", "."))
            and not re.search(r'[<>:"/\\|?*\x00-\x1f\x7f]', part)
            and not PureWindowsPath(part).is_reserved())


def source(url):
    if not isinstance(url, str) or len(url) > 4096:
        raise ValueError("Choose a GitHub skill from the search results.")
    parsed = urlsplit(url)
    match = re.fullmatch(r"/([\w.-]+/[\w.-]+)/blob/([0-9a-f]{40})/(.+)", parsed.path, re.ASCII)
    if parsed.scheme != "https" or parsed.netloc != "github.com" or not match:
        raise ValueError("Choose a GitHub skill pinned to a revision.")
    repository, revision, encoded_path = match.groups()
    path = unquote(encoded_path)
    if not all(portable_part(part) for part in repository.split("/") + path.split("/")) or path.split("/")[-1] != "SKILL.md":
        raise ValueError("This skill has an unsupported GitHub path.")
    return repository, revision, path


def skill_link(repository, revision, path):
    return {
        "name": PurePosixPath(path).parent.name or repository.split("/")[1],
        "repository": repository,
        "path": path,
        "url": f"https://github.com/{repository}/blob/{revision}/{quote(path)}",
        "downloadUrl": f"https://raw.githubusercontent.com/{repository}/{revision}/{quote(path)}",
    }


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
        if repository.get("private") is not False:
            continue
        try:
            repo, revision, target = source(html_url)
        except ValueError:
            continue
        if repo != name or target != path:
            continue
        skill = skill_link(repo, revision, target)
        if skill["url"] in seen:
            continue
        seen.add(skill["url"])
        results.append(skill)
    return results


def _entry(root, url):
    skill = skill_link(*source(url))
    identity = hashlib.sha256(skill["url"].encode()).hexdigest()
    return root / identity, skill


def _extract_skill(archive, path, destination):
    folder = path.removesuffix("SKILL.md")
    total = 0
    seen = set()
    with ZipFile(BytesIO(archive)) as bundle:
        for member in bundle.infolist():
            _, separator, repo_path = member.filename.partition("/")
            if not separator or not repo_path.startswith(folder) or member.is_dir():
                continue
            parts = repo_path[len(folder):].split("/")
            mode = stat.S_IFMT(member.external_attr >> 16)
            if mode not in (0, stat.S_IFREG) or not all(portable_part(part) for part in parts):
                raise ValueError("This skill archive contains an unsupported file.")
            key = "/".join(parts).casefold()
            total += member.file_size
            if key in seen or len(seen) >= MAX_SKILL_FILES or total > MAX_SKILL_BYTES:
                raise ValueError("This skill contains duplicate files or exceeds the library download limits.")
            seen.add(key)
            target = destination.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(member) as content, target.open("xb") as output:
                shutil.copyfileobj(content, output)
    entrypoint = destination / "SKILL.md"
    if not entrypoint.is_file():
        raise ValueError("GitHub's archive did not contain this SKILL.md.")
    try:
        entrypoint.read_text(encoding="utf-8")
    except UnicodeError:
        raise ValueError("This SKILL.md is not readable UTF-8 text.") from None


def download(root, url):
    destination, skill = _entry(root, url)
    if (destination / "package" / "SKILL.md").is_file():
        return skill
    repository, revision, path = source(skill["url"])
    try:
        context = ssl.create_default_context()
        if sys.platform == "darwin":
            # The frozen Python may point to a CA file outside the app bundle.
            context.load_verify_locations("/etc/ssl/cert.pem")
        with urlopen(f"https://codeload.github.com/{repository}/zip/{revision}",
                     context=context, timeout=12) as response:
            archive = response.read(MAX_ARCHIVE_BYTES + 1)
    except (URLError, OSError):
        raise ValueError("Could not download the pinned skill from GitHub. Check your connection and try again.") from None
    if len(archive) > MAX_ARCHIVE_BYTES:
        raise ValueError("The GitHub archive is too large to download to the skill library.")
    try:
        root.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".download-", dir=root) as scratch:
            staged = Path(scratch) / "skill"
            _extract_skill(archive, path, staged / "package")
            (staged / "source.json").write_text(json.dumps(skill), encoding="utf-8")
            try:
                staged.rename(destination)
            except OSError:
                if not (destination / "package" / "SKILL.md").is_file():
                    raise
    except (BadZipFile, OSError, NotImplementedError, RuntimeError):
        raise ValueError("Could not save this GitHub skill to the library.") from None
    return skill


def downloaded(root):
    skills = []
    for manifest in root.glob("*/source.json"):
        try:
            entry, skill = _entry(root, json.loads(manifest.read_text(encoding="utf-8"))["url"])
            if entry == manifest.parent and (entry / "package" / "SKILL.md").is_file():
                skills.append(skill)
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return sorted(skills, key=lambda skill: (skill["name"].casefold(), skill["url"]))


def preview(root, url):
    entry, _ = _entry(root, url)
    try:
        with (entry / "package" / "SKILL.md").open("rb") as content:
            body = content.read(MAX_PREVIEW_BYTES + 1)
    except OSError:
        raise ValueError("This downloaded skill is unavailable.") from None
    return {"body": body[:MAX_PREVIEW_BYTES].decode("utf-8", errors="replace"),
            "truncated": len(body) > MAX_PREVIEW_BYTES}
