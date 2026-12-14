#!/usr/bin/env python3
"""Build and run the local macOS cursor completion companion."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import platform
import subprocess
import sys
import tempfile
from release_version import VERSION


RUNTIME_ASSETS = ('release_version.py', 'account_connections.py', 'agent-hud-theme.css', 'agent-hud-settings.css', 'motchi-ui.css', 'hud-surface.js', 'microphone-control.js', 'process_shutdown.py', 'notice.html', 'agent_conversation.py', 'task_routing.py', 'hub_routing.py', 'role_profiles.py', 'local_hermes.py', 'turn_policy.py', 'motchi-pet.js', 'phone_status.py', 'phone_secure.py', 'phone_relay.py', 'PhoneCrypto.swift', 'phone_control.py', 'phone-status.html', 'phone-status.js', 'phone-status.css', 'phone-index.html', 'phone-app.js', 'phone-secure.js', 'phone-qr.js', 'jsQR-LICENSE.txt', 'phone-style.css', 'phone-voice.js', 'phone-manifest.webmanifest', 'phone-sw.js', 'phone-icon-192.png', 'phone-icon-512.png', 'phone-icon-180.png', 'credit_status.py', 'hud_settings.py', 'hud_context.py', 'hud_conversation.py', 'discussion_session.py', 'motchi_prompt.py', 'chat_runtime.py', 'chat_attachments.py', 'chat_tokens.py', 'chat_controller.py', 'chat_http.py', 'chat_workbench.py', 'hub_workflow.py', 'o200k_base.tiktoken', 'Tiktoken-LICENSE.txt', 'hud.css', 'hud.js', 'hud-agents.js', 'hud-agent-artwork.js', 'HUD-THIRD-PARTY-NOTICES.txt', 'AgentHUD-LICENSE.txt', 'project_planning.py', 'attention_inbox.py', 'planning-ui.js', 'project_memory.py', 'task_lifecycle.py', 'question_reply.py', 'dog_bridge.py', 'provider_access.py', 'dialog.html', 'characters.js', 'request_plan.py', 'codex_control.py', 'checklist_sync.py', 'hook_approvals.py', 'android_host.py', 'codex_service.py', 'agent_store.py', 'agent_mailbox.py', 'workbench.py', 'agent_adapter.py', 'agent_mcp.py', 'agent_state.py', 'voice_companion.py', 'mac_voice.py', 'desktop_voice.py', 'microphone_policy.py', 'doubao_speech.py', 'configure_doubao.py', 'qwen_speech.py', 'qwen_worker.py', 'configure_qwen.py', 'project_discussion.py', 'progress_scope.py', 'companion_settings.py', 'speaker_focus.py', 'natural_speech.py', 'voice_expression.py', 'expressive_voice_worker.py', 'configure_expressive_voice.py', 'expressive-voice-model.json', 'local_voice_models.py', 'local_voice_worker.py', 'configure_voice_models.py', 'voice-pronunciation.txt', 'work_receipts.py', 'wake_detector.py', 'wake_worker.py', 'configure_wake.py', 'smart_turn.py', 'smart_turn_worker.py', 'configure_smart_turn.py')

RUNTIME_ASSETS += ('orchestra.py', 'paper_plane_format.py', 'babeltele_fields.tsv', 'chat_coordination.py', 'chat_handoff.py', 'agent_wake.py', 'friends_mailbox.py', 'slash_actions.py', 'antigravity_slash.py', 'github_skills.py', 'github_updates.py')

def runtime_source(source, name):
    local = source.with_name(name)
    if name == "motchi-pet.js" and not local.is_file():
        return source.parents[3] / "hud-companion/motion/motchi-pet.js"
    if name in ("hud.css", "hud.js", "hud-agents.js", "hud-agent-artwork.js", "HUD-THIRD-PARTY-NOTICES.txt", "AgentHUD-LICENSE.txt") and not local.is_file():
        return source.parents[3] / "hud-companion" / name
    return local

def checklist_source(source):
    bundled = source.with_name("progress_pet.py")
    return bundled if bundled.is_file() else source.parent.parent.parent / "progress-pet/scripts/progress_pet.py"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--edition", choices=("combined", "codex"), default="combined")
    parser.add_argument("--hud", action="store_true", help="Use the movable Motchi island")
    parser.add_argument("--pet", choices=("dog",), default="dog", help="Dog animation (only supported companion)")
    parser.add_argument("--report-on-start", action="store_true", help="Open the live cursor progress report after starting")
    parser.add_argument("--report", action="store_true", help="Ask this project's running watcher to show its live progress report")
    parser.add_argument("--self-test", action="store_true", help="Check the native double right-click recognizer")
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--preview-on-start", action="store_true", help="Show a labeled preview, then keep watching")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--prepare-app", action="store_true", help="Prepare a double-clickable Mac app instead of running in this terminal")
    parser.add_argument("--replace", action="store_true", help="Replace an older watcher for this same project")
    parser.add_argument("--stop", action="store_true", help="Ask this project's dog watcher to stop")
    parser.add_argument("--render-preview", help="Export the animation frames for visual review")
    parser.add_argument("--duration", type=float, default=1.5, help="Total announcement lifetime including animation (default 1.5; 0.5–60)")
    args = parser.parse_args()
    project = Path(args.project).expanduser().resolve()
    if sys.platform != "darwin":
        parser.error("The desktop companion requires macOS")
    if not project.is_dir():
        parser.error("Project directory does not exist")
    if not 0.5 <= args.duration <= 60:
        parser.error("Duration must be between 0.5 and 60 seconds")
    cache = Path(tempfile.gettempdir()) / f"progress-pet-desktop-{os.getuid()}"
    cache.mkdir(mode=0o700, exist_ok=True)
    key = hashlib.sha256(str(project).encode()).hexdigest()[:24]
    if args.stop:
        (cache / "hub.lock.stop").write_text("stop\n")
        (cache / f"{key}.lock.stop").write_text("stop\n")
        print("Stop request sent to this project's Progress Dog watcher.")
        return
    if args.report:
        (cache / "hub.lock.report").write_text("report\n")
        print("Report request sent. The project's Progress Dog watcher must be running.")
        return
    compiler = shutil.which("swiftc")
    if not compiler:
        parser.error("Swift is unavailable. Apple's command line tools are required.")
    source = Path(__file__).with_name("CompletionPet.swift")
    minimum_macos = "14.0"
    target = f"{platform.machine()}-apple-macosx{minimum_macos}"
    sdk = subprocess.check_output(["xcrun", "--show-sdk-path"], text=True).strip()
    swift = [compiler, "-target", target, "-sdk", sdk]
    digest = hashlib.sha256((args.edition + target + sdk).encode() + b"".join(runtime_source(source, n).read_bytes() for n in ("CompletionPet.swift", "MacMicrophone.swift", "completion_pet.py", *RUNTIME_ASSETS)) + checklist_source(source).read_bytes()).hexdigest()[:16]
    build = cache / digest
    bundle = build / "Motchi.app"
    binary = bundle / "Contents" / "MacOS" / "CompletionPet"
    with (cache / "build.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not binary.exists():
            binary.parent.mkdir(parents=True, exist_ok=True)
            print("Building desktop companion (first launch)…", flush=True)
            temporary = binary.with_suffix(".building")
            subprocess.run([*swift, str(source), "-module-cache-path", str(cache / "modules"),
                            "-o", str(temporary)], check=True)
            info = {"CFBundleIdentifier": "local.progress-pet.completion.dog", "CFBundleName": "Motchi",
                    "CFBundleExecutable": "CompletionPet", "CFBundlePackageType": "APPL", "LSUIElement": True,
                    "NSHighResolutionCapable": True, "CFBundleShortVersionString": VERSION, "CFBundleVersion": VERSION,
                    "LSMinimumSystemVersion": minimum_macos,
                    "NSMicrophoneUsageDescription": "Motchi uses your Mac microphone for wake-name conversations. Local recognition is the default; a separately configured cloud recognizer receives addressed speech only."}
            (bundle / "Contents" / "Info.plist").write_bytes(plistlib.dumps(info))
            temporary.replace(binary)
    phone_crypto = build / "PhoneCrypto"
    if not phone_crypto.exists():
        subprocess.run([*swift, str(source.with_name("PhoneCrypto.swift")), "-o", str(phone_crypto)], check=True)
    if args.self_test:
        os.execv(str(binary), [str(binary), "--self-test"])
    if args.render_preview:
        os.execv(str(binary), [str(binary), "--render-preview", str(Path(args.render_preview).resolve())])
    if args.prepare_app:
        app_key = "hub.dog" + ("-preview" if args.preview else "")
        app = cache / "apps" / app_key / digest / "Motchi.app"
        executable = app / "Contents" / "MacOS" / "CompletionPet"
        resources = app / "Contents" / "Resources"
        executable.parent.mkdir(parents=True, exist_ok=True)
        resources.mkdir(parents=True, exist_ok=True)
        staged = executable.with_suffix(".new")
        shutil.copy2(binary, staged)
        staged.replace(executable)
        info = plistlib.loads((bundle / "Contents" / "Info.plist").read_bytes())
        info["CFBundleIdentifier"] = "local.progress-pet.hub.v" + digest[:8]
        (app / "Contents" / "Info.plist").write_bytes(plistlib.dumps(info))
        subprocess.run([*swift, str(source.with_name("MacMicrophone.swift")), "-o", str(resources / "MacMicrophone")], check=True)
        shutil.copy2(phone_crypto, resources / "PhoneCrypto")
        for asset in RUNTIME_ASSETS:
            shutil.copy2(runtime_source(source, asset), resources / asset)
        shutil.copy2(checklist_source(source), resources / "progress_pet.py")
        configuration = {"--project": str(project), "--edition": args.edition, "--pet": args.pet, "--duration": str(args.duration),
                         "--hud": args.hud, "--lock": str(cache / "hub.lock"), "--preview": args.preview, "--once": args.once,
                         "--preview-on-start": args.preview_on_start, "--report-on-start": args.report_on_start,
                         "--replace": args.replace, "--replace-prefix": "local.progress-pet.hub", "--python": sys.executable,
                         "--log": str(app.parent / "events.log")}
        (resources / "launch.json").write_text(json.dumps(configuration), encoding="utf-8")
        print(f"Desktop app ready: {app}", flush=True)
        print("Open this app to start. Use its dog menu to preview or quit.", flush=True)
        return
    dialog_path = source.with_name("dialog.html")
    # The shared character and HUD assets live outside scripts; direct CLI launches need
    # the same adjacent resource layout as a prepared app/source package.
    ui = build / "hud-ui"
    ui.mkdir(exist_ok=True)
    for name in ("dialog.html", "agent-hud-theme.css", "agent-hud-settings.css", "motchi-ui.css", "hud-surface.js", "microphone-control.js", "motchi-pet.js", "characters.js", "planning-ui.js", "hud.js", "hud.css", "hud-agents.js", "hud-agent-artwork.js"):
        shutil.copy2(runtime_source(source, name), ui / name)
    dialog_path = ui / "dialog.html"
    command = [str(binary), "--project", str(project), "--edition", args.edition, "--pet", args.pet,
               "--duration", str(args.duration), "--lock", str(cache / "hub.lock"),
               "--replace-prefix", "local.progress-pet.hub", "--python", sys.executable,
               "--bridge", str(source.with_name("dog_bridge.py")), "--dialog", str(dialog_path)]
    for flag in ("hud", "preview", "once", "preview-on-start", "report-on-start", "replace"):
        if getattr(args, flag.replace("-", "_")):
            command.append(f"--{flag}")
    os.environ["MOTCHI_PHONE_CRYPTO"] = str(phone_crypto)
    os.execv(str(binary), command)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError:
        sys.exit("Progress Pet: Swift compilation failed; see the compiler diagnostics above.")
    except OSError as exc:
        sys.exit(f"Progress Pet: {exc}")
