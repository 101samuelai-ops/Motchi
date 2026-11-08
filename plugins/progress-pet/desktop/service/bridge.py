"""Private parent/sidecar JSON-lines RPC; no network listener."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys
import threading

from store import Store
from mcp_server import capabilities, default_state, dispatch


class Bridge:
    def __init__(self, state, emit):
        self.store = Store(state)
        self.emit = emit
        self.voice = None

    def call(self, name, args):
        if name == "snapshot":
            for p in self.store.list_projects():
                self.store.import_legacy(p["id"])
            return {"projects": self.store.list_projects(), "drafts": self.store.drafts(),
                    "questions": self.store.questions(), "capabilities": capabilities()}
        if name == "select_project":
            self.store.allow_root(args["path"])
            return self.store.register({"project_path": args["path"], "project_name": args.get("name")})
        if name == "manual_task":
            return self.store.manual_task(args["project_id"], args["task_id"], args["status"], args["revision"])
        if name == "undo":
            return self.store.undo(args["project_id"], args["revision"])
        if name == "confirm_work":
            return self.store.confirm_work(args["operation_id"], args["instruction"], args["digest"], args.get("task_id"))
        if name == "get_context":
            return self.store.context(args["project_id"])
        if name == "pending_reviews":
            return self.store.pending_reviews()
        if name == "apply_review":
            return self.store.apply_review(args)
        if name == "reply":
            return self.store.reply(args["question_id"], args["answer"])
        if name in ("voice_setup", "audio", "voice_activate", "voice_finish", "voice_pause", "voice_playback", "voice_end", "voice_preferences"):
            if self.voice is None:
                from voice import Voice
                self.voice = Voice(self.store.folder, self.emit)
            return self.voice.call(name, args)
        return dispatch(self.store, name, args)


def main():
    sys.stdin.reconfigure(encoding="utf8")
    sys.stdout.reconfigure(encoding="utf8")
    os.environ.setdefault("PYTHONUTF8", "1")
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", type=Path, default=default_state())
    args = parser.parse_args()
    lock = threading.Lock()

    def emit(value):
        with lock:
            print(json.dumps(value, ensure_ascii=False), flush=True)

    bridge = Bridge(args.state, emit)

    def request(value):
        try:
            result = bridge.call(value["method"], value.get("params", {}))
            emit({"id": value["id"], "result": result})
        except Exception as exc:
            # No traceback, provider response or credential in user-facing errors.
            message = str(exc) if isinstance(exc, (ValueError, KeyError)) else "Local runtime operation failed."
            emit({"id": value.get("id"), "error": message[:500]})

    emit({"event": "ready", "protocol": 1})
    with ThreadPoolExecutor(max_workers=6) as pool, ThreadPoolExecutor(max_workers=1) as audio_pool:
        for line in sys.stdin:
            if len(line) > 1_000_000:
                break
            try:
                value = json.loads(line)
                if not isinstance(value.get("id"), int):
                    continue
                (audio_pool if value.get("method") == "audio" else pool).submit(request, value)
            except (ValueError, TypeError, AttributeError):
                continue
    if bridge.voice:
        bridge.voice.close()


if __name__ == "__main__":
    main()
