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


def _gh_command():
    candidates = [Path("/opt/homebrew/bin/gh"), Path("/usr/local/bin/gh")]
    if os.name == "nt":
        candidates = [Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "GitHub CLI/gh.exe"]
    command = shutil.which("gh") or next((str(path) for path in candidates if path.is_file()), None)
    if not command:
        raise ValueError("Install GitHub CLI and run gh auth login to search GitHub.")
    return command


def _public_github_get(url):
    from urllib.error import HTTPError
    from urllib.request import Request
    try:
        try:
            import certifi
            ctx = ssl.create_default_context(cafile=certifi.where())
        except Exception:
            ctx = ssl.create_default_context()
        req = Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "Motchi-Hub",
            },
        )
        with urlopen(req, timeout=16, context=ctx) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except HTTPError:
        raise
    except Exception:
        # Built-in OS curl uses the native system certificate store on macOS/Windows/Linux (no sign-in needed)
        curl = shutil.which("curl") or ("/usr/bin/curl" if os.path.isfile("/usr/bin/curl") else None)
        if not curl:
            raise
        flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        out = subprocess.check_output(
            [curl, "-sSLf", "-H", "Accept: application/vnd.github+json", "-H", "User-Agent: Motchi-Hub", url],
            text=True, timeout=18, **flags,
        )
        return json.loads(out)


def search_repositories(query):
    if not isinstance(query, str) or len(query) > 120:
        raise ValueError("Enter a repository search of up to 120 characters.")
    cleaned = query.strip()
    if not cleaned:
        raise ValueError("Enter a repository name or keyword.")
    # Public GitHub repository search works without any GitHub sign-in or CLI
    url = f"https://api.github.com/search/repositories?q={quote(cleaned)}&per_page=25"
    payload = None
    try:
        payload = _public_github_get(url)
    except Exception as err:
        err_str = str(err).lower()
        if "429" in err_str or "403" in err_str or "rate limit" in err_str:
            # Optional authenticated gh CLI fallback if public rate limit is hit
            try:
                command = _gh_command()
                flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
                response = subprocess.run(
                    [command, "api", "--hostname", "github.com", "--method", "GET", "search/repositories",
                     "--raw-field", f"q={cleaned}", "--field", "per_page=25"],
                    capture_output=True, encoding="utf-8", errors="replace", timeout=22, **flags,
                )
                if response.returncode == 0:
                    payload = json.loads(response.stdout)
            except Exception:
                pass
        if payload is None:
            raise ValueError("GitHub search did not respond. Check your internet connection and try again.") from None
    try:
        items = []
        for repo in payload.get("items") or []:
            if not isinstance(repo, dict) or repo.get("private") is not False:
                continue
            full_name = repo.get("full_name", "")
            if not isinstance(full_name, str) or not re.fullmatch(r"[\w.-]+/[\w.-]+", full_name, re.ASCII):
                continue
            items.append({
                "fullName": full_name,
                "name": repo.get("name") or full_name.split("/")[1],
                "description": (repo.get("description") or "")[:240],
                "stars": int(repo.get("stargazers_count") or 0),
                "language": repo.get("language") or "",
                "topics": [t for t in (repo.get("topics") or []) if isinstance(t, str)][:6],
                "updatedAt": repo.get("updated_at") or "",
                "defaultBranch": repo.get("default_branch") or "main",
                "url": f"https://github.com/{full_name}",
            })
        return {"items": items, "total": int(payload.get("total_count") or len(items)),
                "partial": payload.get("incomplete_results") is True}
    except (ValueError, TypeError, KeyError):
        raise ValueError("GitHub returned an unreadable repository search response.") from None


def download_repository(root, repository):
    if not isinstance(repository, str) or not re.fullmatch(r"[\w.-]+/[\w.-]+", repository.strip(), re.ASCII):
        raise ValueError("Choose a valid GitHub repository (owner/name).")
    repository = repository.strip()
    if not all(portable_part(part) for part in repository.split("/")):
        raise ValueError("This repository name is not supported.")
    revision = ""
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    try:
        command = _gh_command()
        meta = subprocess.run(
            [command, "api", "--hostname", "github.com", f"repos/{repository}", "--jq", ".default_branch"],
            capture_output=True, encoding="utf-8", errors="replace", timeout=15, **flags,
        )
        branch = (meta.stdout.strip() if meta.returncode == 0 else "") or "main"
        sha_res = subprocess.run(
            [command, "api", "--hostname", "github.com", f"repos/{repository}/commits/{quote(branch, safe='')}", "--jq", ".sha"],
            capture_output=True, encoding="utf-8", errors="replace", timeout=15, **flags,
        )
        if sha_res.returncode == 0:
            revision = sha_res.stdout.strip()
    except (ValueError, OSError, subprocess.TimeoutExpired):
        revision = ""
    if not re.fullmatch(r"[0-9a-f]{40}", revision, re.ASCII):
        try:
            repo_meta = _public_github_get(f"https://api.github.com/repos/{repository}")
            branch = (repo_meta.get("default_branch") if isinstance(repo_meta, dict) else None) or "main"
            commit_meta = _public_github_get(f"https://api.github.com/repos/{repository}/commits/{quote(branch, safe='')}")
            revision = str((commit_meta or {}).get("sha") or "").strip()
        except Exception:
            raise ValueError("Could not read repository metadata from GitHub.") from None
    if not re.fullmatch(r"[0-9a-f]{40}", revision, re.ASCII):
        raise ValueError("Could not resolve the repository's latest commit.")
    try:
        context = ssl.create_default_context()
        if sys.platform == "darwin":
            context.load_verify_locations("/etc/ssl/cert.pem")
        with urlopen(f"https://codeload.github.com/{repository}/zip/{revision}",
                     context=context, timeout=20) as response:
            archive = response.read(MAX_ARCHIVE_BYTES + 1)
    except (URLError, OSError):
        raise ValueError("Could not download this repository from GitHub. Check your connection and try again.") from None
    if len(archive) > MAX_ARCHIVE_BYTES:
        raise ValueError("This GitHub repository archive exceeds the 32 MB library limit.")
    try:
        with ZipFile(BytesIO(archive)) as bundle:
            skill_paths = []
            for member in bundle.infolist():
                if member.is_dir():
                    continue
                _, sep, repo_path = member.filename.partition("/")
                if not sep or not repo_path:
                    continue
                parts = repo_path.split("/")
                if parts[-1] == "SKILL.md" and all(portable_part(p) for p in parts):
                    skill_paths.append(repo_path)
            skill_paths = sorted(set(skill_paths))[:40]
    except BadZipFile:
        raise ValueError("GitHub returned an invalid repository archive.") from None
    if not skill_paths:
        raise ValueError("No SKILL.md files were found in this repository.")
    saved = []
    root.mkdir(parents=True, exist_ok=True)
    for path in skill_paths:
        skill = skill_link(repository, revision, path)
        destination, _ = _entry(root, skill["url"])
        if not (destination / "package" / "SKILL.md").is_file():
            try:
                with TemporaryDirectory(prefix=".download-", dir=root) as scratch:
                    staged = Path(scratch) / "skill"
                    _extract_skill(archive, path, staged / "package")
                    (staged / "source.json").write_text(json.dumps(skill), encoding="utf-8")
                    try:
                        staged.rename(destination)
                    except OSError:
                        if not (destination / "package" / "SKILL.md").is_file():
                            raise
            except (BadZipFile, OSError, ValueError):
                continue
        if (destination / "package" / "SKILL.md").is_file():
            saved.append(skill)
    if not saved:
        raise ValueError("Could not extract any valid SKILL.md files from this repository.")
    return {"repository": repository, "revision": revision, "skills": saved}


def _strip_frontmatter(text: str) -> str:
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            return parts[2].strip()
    return text.strip()


def _skill_roots(project_path=None):
    roots = []
    if project_path:
        proj = Path(project_path)
        roots.extend([proj / ".agents" / "skills", proj / "skills"])
    home = Path.home()
    roots.extend([
        home / ".agents" / "skills",
        home / ".codex" / "skills",
        home / ".claude" / "skills",
        home / ".gemini" / "config" / "skills",
        home / ".hermes" / "skills",
    ])
    return roots


def resolve_skills(names, library_root, project_path=None, max_per_skill=2500, max_total=8000):
    """Resolve attached skill names to bounded SKILL.md instruction bodies."""
    if not names:
        return []
    wanted = []
    for raw in names:
        if isinstance(raw, str):
            clean = raw.strip()
            if clean and len(clean) <= 80 and "\n" not in clean and "\r" not in clean and clean not in wanted:
                wanted.append(clean)
                if len(wanted) >= 12:
                    break
    if not wanted:
        return []

    index = {}
    root = Path(library_root)
    if root.is_dir():
        for folder in sorted(root.iterdir()):
            meta_file = folder / "source.json"
            skill_md = folder / "package" / "SKILL.md"
            if not (meta_file.is_file() and skill_md.is_file()):
                continue
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
                key = str(meta.get("name") or folder.name).strip().casefold()
                if key and key not in index:
                    index[key] = (str(meta.get("name") or folder.name), "downloaded", skill_md)
            except (OSError, ValueError):
                continue

    for base in _skill_roots(project_path):
        if not base.is_dir():
            continue
        try:
            entries = sorted(base.iterdir())
        except OSError:
            continue
        for entry in entries:
            skill_md = entry / "SKILL.md"
            if not skill_md.is_file():
                continue
            key = entry.name.strip().casefold()
            if key and key not in index:
                index[key] = (entry.name, "local", skill_md)

    resolved = []
    used = 0
    for name in wanted:
        hit = index.get(name.casefold())
        if not hit:
            continue
        label, source, skill_md = hit
        try:
            body = _strip_frontmatter(skill_md.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        if not body:
            continue
        remaining = max_total - used
        if remaining <= 120:
            break
        snippet = body[: min(max_per_skill, remaining)].strip()
        if len(body) > len(snippet):
            snippet += "\n…(truncated)"
        resolved.append({"name": label, "source": source, "path": str(skill_md), "body": snippet})
        used += len(snippet)
    return resolved


def format_skills_prompt(resolved) -> str:
    if not resolved:
        return ""
    blocks = [f"[Skill: {item['name']}]\n{item['body']}" for item in resolved]
    return "ATTACHED SKILLS (follow these instructions for this request):\n\n" + "\n\n".join(blocks)

