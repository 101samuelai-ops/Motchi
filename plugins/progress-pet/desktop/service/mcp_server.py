"""Official MCP SDK stdio entrypoint; never writes diagnostics to stdout."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import sys

from store import Store, VERSION


def default_state():
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "MotchiDesktop"
    return Path.home() / "Library/Application Support/MotchiDesktop"


STRING = {"type": "string", "minLength": 1}
CONTEXT = {k: STRING for k in ("project_id", "agent_id", "conversation_id", "run_id")}


def schema(properties=None, required=()):
    return {"type": "object", "properties": properties or {}, "required": list(required), "additionalProperties": False}


TOOLS = [
    ("get_capabilities", "Inspect verified functions and delivery limits before using Motchi.", schema()),
    ("register_project", "Register a project folder already selected by the user in Motchi.",
     schema({"project_path": STRING, "project_name": STRING}, ["project_path"])),
    ("list_projects", "List registered projects once per canonical folder; unknown progress stays unknown.", schema()),
    ("get_progress", "Get exact request-plan progress and separate overall checklist counts, evidence and freshness.",
     schema({"project_id": STRING}, ["project_id"])),
    ("get_checklist", "Get prioritized unfinished overall tasks by default, retaining full completion counts.",
     schema({"project_id": STRING, "include_completed": {"type": "boolean"}}, ["project_id"])),
    ("get_context", "Read bounded supplied visible history and its coverage for one exact project. Never implies access to hidden or missing history.",
     schema({"project_id": STRING}, ["project_id"])),
    ("publish_plan", "Publish a monotonic plan snapshot for this exact agent/conversation/run. Ending a run never completes project tasks.",
     schema({**CONTEXT, "event_id": STRING, "sequence": {"type": "integer", "minimum": 0},
             "status": {"enum": ["active", "finished", "failed", "interrupted"]},
             "steps": {"type": "array", "maxItems": 200, "items": schema(
                 {"id": STRING, "title": STRING, "status": {"enum": ["pending", "in_progress", "completed", "blocked"]}},
                 ["id", "title", "status"])}}, [*CONTEXT, "event_id", "sequence", "steps"])),
    ("record_update", "Record visible messages and evidence-backed task changes. Reuse task IDs for semantic duplicates; never report unseen history.",
     schema({**CONTEXT, "event_id": STRING,
             "messages": {"type": "array", "maxItems": 100, "items": schema(
                 {"id": STRING, "role": {"enum": ["user", "assistant"]}, "text": STRING}, ["id", "role", "text"])},
             "tasks": {"type": "array", "maxItems": 200, "items": {"type": "object"}},
             "coverage": {"type": "object"}}, [*CONTEXT, "event_id", "messages"])),
    ("propose_work", "Create an editable draft. Only confirmation in Motchi queues it; this tool sends no implementation instruction.",
     schema({**CONTEXT, "operation_id": STRING, "instruction": STRING}, [*CONTEXT, "operation_id", "instruction"])),
    ("get_pending_work", "Pick up user-confirmed work for this exact run once. A lost receipt is uncertain and is not replayed.",
     schema(CONTEXT, CONTEXT)),
    ("acknowledge_work", "Report accepted or failed work for the exact destination after pickup.",
     schema({**CONTEXT, "operation_id": STRING, "status": {"enum": ["accepted", "failed"]}},
            [*CONTEXT, "operation_id", "status"])),
    ("ask_user", "Ask an ordinary project clarification in the dog. This is not a permission/approval channel.",
     schema({"project_id": STRING, "project_path": STRING, "project_name": STRING, "question": STRING,
             "thread_id": STRING, "options": {"type": "array", "maxItems": 6, "items": STRING}}, ["question"])),
    ("wait_for_reply", "Wait for the original question, up to 45 seconds per call and nine minutes total. Pending is not an answer.",
     schema({"question_id": STRING}, ["question_id"])),
]


def capabilities():
    return {"protocol": 1, "version": VERSION, "platforms": ["darwin-arm64", "win32-x64"],
            "status": "development prototype; platform/host acceptance pending",
            "agents": {a: {"project_events": True, "confirmed_work_pickup": True,
                           "unsolicited_steering": False, "native_approvals": False,
                           "verified_host": False} for a in ("codex", "claude-code", "cursor")},
            "legacy_codex": "Existing Mac companion retains its own supported live steering/approval routes.",
            "history": "Only approved-folder checklist import and explicitly supplied visible messages.",
            "voice": "Local opt-in microphone; models configured separately; no speaker identity/full duplex."}


def dispatch(store, name, args):
    if name == "get_capabilities":
        return capabilities()
    if name == "register_project":
        return store.register(args)
    if name == "list_projects":
        return store.list_projects()
    if name == "get_context":
        return store.context(args["project_id"])
    if name in ("get_progress", "get_checklist"):
        project = store.project(args["project_id"])
        if name == "get_progress":
            return project
        return {"project_id": project["id"], "revision": project["revision"], "overall": project["overall"],
                "tasks": project["tasks"] if args.get("include_completed") else project["remaining"],
                "coverage": project["coverage"]}
    if name in ("publish_plan", "record_update"):
        return store.event(name, args)
    if name == "propose_work":
        return store.propose_work(args)
    if name == "get_pending_work":
        return store.pending_work(args)
    if name == "acknowledge_work":
        return store.receipt(args)
    if name == "ask_user":
        return store.ask_user(args)
    if name == "wait_for_reply":
        return store.wait_reply(args["question_id"], seconds=45)
    raise ValueError("Unknown Motchi tool.")


async def run(store):
    import anyio
    from mcp.server import Server
    from mcp.server.stdio import stdio_server
    from mcp import types
    server = Server("motchi", version=VERSION)

    @server.list_tools()
    async def tools():
        return [types.Tool(name=name, description=description, inputSchema=spec)
                for name, description, spec in TOOLS]

    @server.call_tool()
    async def call(name, arguments):
        try:
            result = await asyncio.to_thread(dispatch, store, name, arguments or {})
            return [types.TextContent(type="text", text=json.dumps(result, ensure_ascii=False))]
        except (ValueError, KeyError, TypeError) as exc:
            return types.CallToolResult(isError=True, content=[types.TextContent(type="text", text=str(exc))])

    # Reuse the process-owned UTF-8 wrappers. A second TextIOWrapper around
    # their buffers can close the originals during frozen-app shutdown.
    async with stdio_server(stdin=anyio.wrap_file(sys.stdin), stdout=anyio.wrap_file(sys.stdout)) as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf8")
    sys.stdout.reconfigure(encoding="utf8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", type=Path, default=default_state())
    args = parser.parse_args()
    asyncio.run(run(Store(args.state)))
