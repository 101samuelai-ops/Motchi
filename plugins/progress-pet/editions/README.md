# Motchi product editions

The user-facing releases now have separate entry points and packages:

| Edition | Entry point | Presentation | Connection |
| --- | --- | --- | --- |
| [Motchi for Codex](codex/README.md) | `codex/skills/motchi-codex/SKILL.md` | Native animated dog and one conversation alongside Codex | Existing native Codex project/answer/control integration; optional two-tool MCP |
| [Smart Calendar](calendar/README.md) | `calendar/build.py` | Installed Android touchscreen app | Opt-in paired WLAN HTTPS to the Mac |

The Codex launch mode runs the shared voice/project engine in-process with no
calendar socket, LAN discovery, TLS certificate or pairing UI. Its private
voice/settings state is in `Mochi/codex`; existing calendar state stays in
`Mochi/android`. Project checklist files are intentionally shared by real project
folder. Neither product copies or replaces historical checklist contents.

Common source stays in `skills/completion-pet/scripts/` to preserve the existing
native implementation and pending edits. The historical `android_host.py` also
contains the shared conversation engine; its filename does not mean Codex starts
the calendar server. A Codex-specific service adapter selects local-only mode.
This is product/build/transport separation, not a duplicate fork of every engine.

The original combined launcher remains compatible for the installed system.
Launching a new Codex package never migrates or replaces an active legacy process
silently. The separate `desktop/` Electron multi-agent prototype remains preserved
but is not included in either Codex skill export. Windows is not advertised for
the native Mac skill.

Only the Codex skill is prepared for current Agensi review. The earlier portable
marketplace draft is retained as historical source, not the current listing.
