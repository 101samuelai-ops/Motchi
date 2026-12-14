"""GitHub desktop sign-in and cross-OS Friends Mailbox sync via private GitHub Gists."""
from __future__ import annotations

import json
import os
import platform
import secrets
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

GIST_DESCRIPTION = "Motchi Hub Friends Mailbox Sync"
GIST_PROFILE_FILE = "motchi_profile.json"
MAX_SHARED_FILES = 12
MAX_FILE_BYTES = 24_000


def current_os() -> str:
    sys_name = platform.system().lower()
    if sys_name == "darwin":
        return "macOS"
    if sys_name == "windows":
        return "Windows"
    return "Linux"


def _gh_binary() -> str | None:
    found = shutil.which("gh")
    if found:
        return found
    for candidate in ("/opt/homebrew/bin/gh", "/usr/local/bin/gh", "C:\\Program Files\\GitHub CLI\\gh.exe"):
        if os.path.isfile(candidate):
            return candidate
    return None


def _gh_cli_token() -> str | None:
    gh = _gh_binary()
    if not gh:
        return None
    try:
        out = subprocess.check_output([gh, "auth", "token"], stderr=subprocess.DEVNULL, text=True, timeout=6).strip()
        return out or None
    except Exception:
        return None


def _token(store, explicit: str | None = None) -> str | None:
    if explicit and explicit.strip():
        return explicit.strip()
    saved = store.setting("hub_github_token")
    if isinstance(saved, str) and saved.strip():
        return saved.strip()
    return _gh_cli_token()


def _ssl_context():
    import ssl
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _gh_api(method: str, path: str, token: str, payload: dict | None = None):
    # Prefer `gh api` when no custom token override is needed — avoids macOS Python SSL cert issues
    gh = _gh_binary()
    if gh and not path.startswith("https://"):
        try:
            cmd = [gh, "api", "-X", method.upper(), path]
            inp = None
            if payload is not None:
                cmd += ["--input", "-"]
                inp = json.dumps(payload)
            env = {**os.environ, "GH_TOKEN": token}
            out = subprocess.check_output(cmd, input=inp, stderr=subprocess.PIPE, text=True, timeout=12, env=env)
            return json.loads(out) if out.strip() else {}
        except subprocess.CalledProcessError as err:
            detail = (err.stderr or "").strip()[:200]
            if detail:
                raise ValueError(f"GitHub API error: {detail}")
        except Exception:
            pass
    url = path if path.startswith("https://") else f"https://api.github.com{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "User-Agent": "Motchi-Hub",
            **({"Content-Type": "application/json"} if data is not None else {}),
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=12, context=_ssl_context()) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace")[:200]
        raise ValueError(f"GitHub API error ({err.code}): {detail or err.reason}")
    except Exception as err:
        raise ValueError(f"Could not reach GitHub: {err}")


def _local_agent_statuses(workbench) -> list[dict]:
    """Summarize local connected agents for friends to inspect."""
    statuses: list[dict] = []
    seen: set[str] = set()
    try:
        projects = workbench.store.list_projects()
        for p in projects:
            for m in workbench.mail.list(p["id"]):
                agent = str(m.get("agent") or "").strip().lower()
                if not agent or agent == "motchi" or agent in seen:
                    continue
                seen.add(agent)
                statuses.append({"id": agent, "status": "online"})
    except Exception:
        pass
    try:
        roles = workbench.routing.settings().get("roles") or {}
        for agent in roles.values():
            key = str(agent or "").strip().lower()
            if key and key != "motchi" and key not in seen:
                seen.add(key)
                statuses.append({"id": key, "status": "idle"})
    except Exception:
        pass
    return statuses[:12]


def _ensure_sync_gist(token: str, acc: dict, agents: list[dict]) -> str | None:
    profile = {
        "handle": acc.get("handle") or "",
        "githubLogin": acc.get("githubLogin") or "",
        "mailboxId": acc.get("mailboxId") or "",
        "os": current_os(),
        "updatedAt": int(time.time()),
        "agents": agents,
    }
    gist_id = str(acc.get("syncGistId") or "").strip()
    body = {
        "description": GIST_DESCRIPTION,
        "public": False,
        "files": {GIST_PROFILE_FILE: {"content": json.dumps(profile, indent=2)}},
    }
    if gist_id:
        try:
            _gh_api("PATCH", f"/gists/{gist_id}", token, body)
            return gist_id
        except ValueError:
            gist_id = ""
    # Try to find an existing Motchi sync gist before creating a new one
    try:
        gists = _gh_api("GET", "/gists?per_page=30", token)
        if isinstance(gists, list):
            for g in gists:
                if isinstance(g, dict) and g.get("description") == GIST_DESCRIPTION and GIST_PROFILE_FILE in (g.get("files") or {}):
                    found_id = str(g.get("id") or "")
                    if found_id:
                        _gh_api("PATCH", f"/gists/{found_id}", token, body)
                        return found_id
    except ValueError:
        pass
    created = _gh_api("POST", "/gists", token, body)
    return str(created.get("id") or "") or None


def _parse_invite(raw: str) -> tuple[str, str]:
    """Accept 'motchi-gh:<login>:<gist_id>', '<login>:<gist_id>', or '<gist_id>'."""
    text = raw.strip()
    if text.startswith("motchi-gh:"):
        parts = text.split(":", 2)
        if len(parts) == 3:
            return parts[1].strip(), parts[2].strip()
    if ":" in text and not text.startswith("http"):
        left, right = text.split(":", 1)
        return left.strip(), right.strip()
    return "", text


def _ensure_account(store) -> dict:
    saved = store.setting("hub_account")
    acc = dict(saved) if isinstance(saved, dict) else {}
    changed = False
    if not acc.get("mailboxId"):
        acc["mailboxId"] = "motchi-mb-" + secrets.token_hex(6)
        changed = True
    if not acc.get("inviteCode"):
        acc["inviteCode"] = secrets.token_hex(4).upper()
        changed = True
    acc.setdefault("signedIn", False)
    acc.setdefault("handle", "")
    acc.setdefault("email", "")
    acc.setdefault("githubLogin", "")
    acc.setdefault("avatarUrl", "")
    acc.setdefault("provider", "github")
    acc.setdefault("syncGistId", "")
    acc.setdefault("os", current_os())
    # Migrate legacy contacts -> friends list
    if "friends" not in acc:
        friends = []
        for c in acc.get("contacts") or []:
            if isinstance(c, dict) and c.get("mailboxId"):
                friends.append({
                    "id": c["mailboxId"],
                    "name": c.get("name") or c["mailboxId"],
                    "githubLogin": "",
                    "gistId": "",
                    "os": "Unknown",
                    "trusted": False,
                    "agents": [],
                    "messages": [],
                })
        acc["friends"] = friends
        changed = True
    if changed:
        store.setting("hub_account", acc)
    return acc


def _public_account(acc: dict) -> dict:
    out = dict(acc)
    out["os"] = current_os()
    out["ghCliAvailable"] = bool(_gh_binary())
    if out.get("githubLogin") and out.get("syncGistId"):
        out["shareCode"] = f"motchi-gh:{out['githubLogin']}:{out['syncGistId']}"
    else:
        out["shareCode"] = out.get("mailboxId") or ""
    # Keep contacts mirror for backward compatibility
    out["contacts"] = [
        {"name": f.get("name") or f.get("githubLogin") or f.get("id"), "mailboxId": f.get("id"), "status": f.get("os") or "ready"}
        for f in (out.get("friends") or [])
        if isinstance(f, dict)
    ]
    return out


def _pack_project_folder(project_path: Path) -> list[dict]:
    files: list[dict] = []
    if not project_path.is_dir():
        return files
    for entry in sorted(project_path.iterdir()):
        if len(files) >= MAX_SHARED_FILES:
            break
        if entry.name.startswith(".") or not entry.is_file():
            continue
        try:
            raw = entry.read_bytes()
            if len(raw) > MAX_FILE_BYTES or b"\x00" in raw:
                continue
            files.append({"name": entry.name, "content": raw.decode("utf-8", errors="replace")})
        except OSError:
            continue
    return files


def handle_hub_account(workbench, args: dict) -> dict:
    store = workbench.store
    op = str(args.get("op") or "get").strip().lower()
    acc = _ensure_account(store)

    if op == "get":
        return _public_account(acc)

    if op == "sign_in" and str(args.get("provider") or "").strip().lower() in ("email", "local"):
        handle = str(args.get("handle") or "").strip()[:64]
        email = str(args.get("email") or "").strip()[:120]
        if not handle and not email:
            raise ValueError("Enter a display handle or email to sign in.")
        acc["signedIn"] = True
        acc["handle"] = handle or email.split("@")[0]
        acc["email"] = email
        acc["provider"] = str(args.get("provider") or "local").strip().lower()
        store.setting("hub_account", acc)
        return _public_account(acc)

    if op in ("github_detect", "github_sign_in", "sign_in"):
        explicit_token = str(args.get("token") or "").strip()
        tok = _token(store, explicit_token or None)
        if not tok:
            raise ValueError("No signed-in GitHub CLI (`gh`) found. Run `gh auth login` or paste a GitHub token with `gist` scope.")
        user = _gh_api("GET", "/user", tok)
        login = str(user.get("login") or "").strip()
        if not login:
            raise ValueError("GitHub did not return a valid account login.")
        if explicit_token:
            store.setting("hub_github_token", explicit_token)
        acc["signedIn"] = True
        acc["provider"] = "github"
        acc["githubLogin"] = login
        acc["handle"] = str(user.get("name") or login).strip()[:64]
        acc["email"] = str(user.get("email") or "").strip()[:120]
        acc["avatarUrl"] = str(user.get("avatar_url") or "").strip()
        acc["os"] = current_os()
        agents = _local_agent_statuses(workbench)
        try:
            gist_id = _ensure_sync_gist(tok, acc, agents)
            if gist_id:
                acc["syncGistId"] = gist_id
        except ValueError:
            # Token may lack gist scope; keep sign-in active and surface sync later
            pass
        store.setting("hub_account", acc)
        return _public_account(acc)

    if op == "sign_out":
        acc["signedIn"] = False
        store.setting("hub_github_token", "")
        store.setting("hub_account", acc)
        return _public_account(acc)

    if op in ("add_friend", "add_contact"):
        raw_code = str(args.get("inviteCode") or args.get("mailboxId") or "").strip()
        name = str(args.get("name") or "").strip()[:64]
        github_login, gist_id = _parse_invite(raw_code)
        if not github_login:
            github_login = str(args.get("githubLogin") or "").strip().lstrip("@")[:64]
        if not raw_code and not github_login:
            raise ValueError("Enter a friend's Motchi GitHub invite code or GitHub username.")
        fid = f"gh:{github_login}" if github_login else raw_code
        friend = {
            "id": fid,
            "name": name or (f"@{github_login}" if github_login else raw_code),
            "githubLogin": github_login,
            "gistId": gist_id,
            "os": "Unknown",
            "trusted": bool(args.get("trusted", False)),
            "agents": [],
            "messages": [],
            "lastSynced": 0,
        }
        tok = _token(store)
        if tok and gist_id:
            try:
                g = _gh_api("GET", f"/gists/{gist_id}", tok)
                content = ((g.get("files") or {}).get(GIST_PROFILE_FILE) or {}).get("content")
                if content:
                    prof = json.loads(content)
                    friend["name"] = name or prof.get("handle") or friend["name"]
                    friend["githubLogin"] = prof.get("githubLogin") or friend["githubLogin"]
                    friend["os"] = prof.get("os") or "Unknown"
                    friend["agents"] = prof.get("agents") if isinstance(prof.get("agents"), list) else []
                    friend["lastSynced"] = int(time.time())
            except Exception:
                pass
        friends = [f for f in (acc.get("friends") or []) if isinstance(f, dict) and f.get("id") != fid]
        friends.append(friend)
        acc["friends"] = friends[:50]
        store.setting("hub_account", acc)
        return _public_account(acc)

    if op in ("remove_friend", "remove_contact"):
        fid = str(args.get("friendId") or args.get("mailboxId") or "").strip()
        acc["friends"] = [f for f in (acc.get("friends") or []) if isinstance(f, dict) and f.get("id") != fid]
        store.setting("hub_account", acc)
        return _public_account(acc)

    if op == "toggle_trusted":
        fid = str(args.get("friendId") or "").strip()
        for f in acc.get("friends") or []:
            if isinstance(f, dict) and f.get("id") == fid:
                f["trusted"] = not bool(f.get("trusted"))
        store.setting("hub_account", acc)
        return _public_account(acc)

    if op == "sync_friends":
        tok = _token(store)
        if not tok or not acc.get("signedIn"):
            return _public_account(acc)
        agents = _local_agent_statuses(workbench)
        try:
            gist_id = _ensure_sync_gist(tok, acc, agents)
            if gist_id:
                acc["syncGistId"] = gist_id
        except ValueError:
            pass
        friends_list = [f for f in (acc.get("friends") or []) if isinstance(f, dict)]
        # 1. Refresh each friend's profile / OS / online agent statuses from their profile gist
        for f in friends_list:
            fgist = str(f.get("gistId") or "").strip()
            if not fgist:
                continue
            try:
                g = _gh_api("GET", f"/gists/{fgist}", tok)
                content = ((g.get("files") or {}).get(GIST_PROFILE_FILE) or {}).get("content")
                if content:
                    prof = json.loads(content)
                    f["os"] = prof.get("os") or f.get("os") or "Unknown"
                    f["agents"] = prof.get("agents") if isinstance(prof.get("agents"), list) else []
                    if prof.get("githubLogin"):
                        f["githubLogin"] = prof.get("githubLogin")
                f["lastSynced"] = int(time.time())
            except Exception:
                continue
        # 2. Pull incoming messages/handoffs/shared folders from our OWN sync gist inbox
        own_gist = str(acc.get("syncGistId") or "").strip()
        if own_gist:
            incoming_comments = []
            try:
                for page in range(1, 6):
                    batch = _gh_api("GET", f"/gists/{own_gist}/comments?per_page=100&page={page}", tok)
                    if not isinstance(batch, list) or not batch:
                        break
                    incoming_comments.extend(batch)
                    if len(batch) < 100:
                        break
            except Exception:
                incoming_comments = []
            my_login = str(acc.get("githubLogin") or "").strip().casefold()
            friends_by_login = {
                str(f.get("githubLogin") or "").strip().casefold(): f
                for f in friends_list if f.get("githubLogin")
            }
            for cm in incoming_comments:
                if not isinstance(cm, dict):
                    continue
                author_login = str(((cm.get("user") or {}).get("login") or "")).strip()
                author_key = author_login.casefold()
                if my_login and author_key and author_key == my_login:
                    continue
                try:
                    env = json.loads(cm.get("body") or "")
                except Exception:
                    continue
                if not isinstance(env, dict) or not env.get("kind"):
                    continue
                target_friend = friends_by_login.get(author_key) if author_key else None
                if not target_friend:
                    from_key = str(env.get("from") or "").strip().casefold()
                    target_friend = friends_by_login.get(from_key) or next(
                        (f for f in friends_list if str(f.get("name") or "").strip().casefold() == from_key),
                        None,
                    )
                if not target_friend:
                    continue
                cid = f"gh-c-{cm.get('id')}"
                merged = list(target_friend.get("messages") or [])
                if any(isinstance(m, dict) and m.get("id") == cid for m in merged):
                    continue
                env["id"] = cid
                env["direction"] = "incoming"
                env["status"] = "accepted" if target_friend.get("trusted") and env.get("kind") != "chat" else "pending"
                env.setdefault("at", int(time.time()))
                merged.append(env)
                target_friend["messages"] = merged[-60:]
                target_friend["lastSynced"] = int(time.time())
        store.setting("hub_account", acc)
        return _public_account(acc)

    if op == "send_friend_message":
        fid = str(args.get("friendId") or "").strip()
        kind = str(args.get("kind") or "chat").strip().lower()
        if kind not in ("chat", "handoff", "share_folder"):
            kind = "chat"
        text = str(args.get("text") or "").strip()[:4000]
        target_agent = str(args.get("agent") or "").strip()[:64]
        project_id = str(args.get("projectId") or "").strip()
        if kind == "chat" and not text:
            raise ValueError("Enter a message to send.")
        if kind == "handoff" and not text:
            raise ValueError("Enter a task description for the work handoff.")
        if kind == "share_folder" and not project_id:
            raise ValueError("Choose a project folder to share.")
        friend = next((f for f in (acc.get("friends") or []) if isinstance(f, dict) and f.get("id") == fid), None)
        if not friend:
            raise ValueError("Friend not found.")
        files = []
        folder_name = ""
        if kind == "share_folder" and project_id:
            proj = store.project(project_id)
            folder_name = proj["name"]
            files = _pack_project_folder(Path(proj["path"]))
            if not text:
                text = f"Shared project folder: {folder_name} ({len(files)} text files)"
        remote_envelope = {
            "kind": kind,
            "from": acc.get("githubLogin") or acc.get("handle") or "me",
            "fromOs": current_os(),
            "text": text,
            "agent": target_agent,
            "folderName": folder_name,
            "files": files,
            "at": int(time.time()),
        }
        envelope = {
            "id": f"local-{secrets.token_hex(6)}",
            **remote_envelope,
            "direction": "outgoing",
            "status": "sent",
        }
        tok = _token(store)
        fgist = str(friend.get("gistId") or "").strip()
        if tok and fgist:
            try:
                cm = _gh_api("POST", f"/gists/{fgist}/comments", tok, {"body": json.dumps(remote_envelope)})
                if isinstance(cm, dict) and cm.get("id"):
                    envelope["id"] = f"gh-c-{cm['id']}"
            except ValueError:
                envelope["status"] = "saved_locally"
        msgs = list(friend.get("messages") or [])
        msgs.append(envelope)
        friend["messages"] = msgs[-60:]
        store.setting("hub_account", acc)
        return _public_account(acc)

    if op == "respond_handoff":
        fid = str(args.get("friendId") or "").strip()
        mid = str(args.get("messageId") or "").strip()
        decision = str(args.get("decision") or "accept").strip().lower()
        friend = next((f for f in (acc.get("friends") or []) if isinstance(f, dict) and f.get("id") == fid), None)
        if not friend:
            raise ValueError("Friend not found.")
        msg = next((m for m in (friend.get("messages") or []) if isinstance(m, dict) and m.get("id") == mid), None)
        if not msg:
            raise ValueError("Message not found.")
        if decision == "decline":
            msg["status"] = "declined"
        else:
            msg["status"] = "accepted"
            if msg.get("kind") == "share_folder":
                folder_name = str(msg.get("folderName") or f"Shared from {friend.get('name') or 'Friend'}").strip()
                reserved = {"CON", "PRN", "AUX", "NUL", *{f"COM{i}" for i in range(1, 10)}, *{f"LPT{i}" for i in range(1, 10)}}
                safe = "".join(c for c in folder_name if c.isalnum() or c in " -_").strip(" .") or "Shared Project"
                if safe.upper() in reserved:
                    safe = f"Shared-{safe}"
                base_dir = (Path.home() / "Documents" / "Motchi Hub").resolve()
                dest = (base_dir / safe).resolve()
                if base_dir not in dest.parents:
                    raise ValueError("Invalid shared folder name.")
                dest.mkdir(parents=True, exist_ok=True)
                for fitem in msg.get("files") or []:
                    fname = Path(str(fitem.get("name") or "")).name
                    stem = Path(fname).stem.upper() if fname else ""
                    if fname and not fname.startswith(".") and stem not in reserved:
                        target = (dest / fname).resolve()
                        if dest in target.parents:
                            target.write_text(str(fitem.get("content") or ""), encoding="utf-8")
                store.allow_root(str(dest))
                store.register({"project_path": str(dest), "project_name": safe})
        store.setting("hub_account", acc)
        return _public_account(acc)

    return _public_account(acc)
