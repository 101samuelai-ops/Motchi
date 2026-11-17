# Motchi Hub Implementation Plan

> **For agentic workers:** Use the Superpowers implementation and verification workflows. Preserve the canonical repository and existing release evidence.

**Goal:** Make Motchi a role-directed coordinator with clear task announcements, one Agents setup page and a short visual sharing guide.

**Architecture:** Extend the shared workbench/store with a validated role policy, using existing exact-destination delivery and durable receipt mechanisms. Native Mac discussion consumes the same policy; native approval owners remain unchanged. UI setup and packaging consume this policy and preserve technical IDs.

**Tech Stack:** Python/SQLite MCP, Rust/Tauri, React/TypeScript, Swift/WebKit, static HTML/Markdown.

**Spec:** docs/superpowers/specs/2026-11-18-motchi-hub.md

## Global constraints

Keep source under plugins/progress-pet. Do not replay uncertain sends, overwrite legacy roles or enable microphone/phone/trust. Installed Mac 0.21.1 remains until a safe paired rollout is verified. Current source/base main is 59e1d04. Keep existing package intact. No canonical roadmap gates close from fixture tests alone.

## Review focus

- Explicit recipient overrides role, but merely mentioning an agent in task content must not reroute it.
- An offline/disabled role never falls back to the selected Codex chat or coordinator.
- First-run defaults preserve saved settings and distinguish coordinator from executor.
- Duplicate/replayed events do not announce twice; failed/stale/partial tasks do not announce finished.
- A branded upgrade finds old storage and application paths; guides match the actual installer/UI.

## Task 1: Shared routing and lifecycle

Files: new skills/completion-pet/scripts/hub_routing.py; agent_store.py, agent_mcp.py, workbench.py, agent_conversation.py, task_routing.py, dog_bridge.py; focused hud-companion/tests and native integration tests.

Interfaces for UI: workbench snapshot adds `routing` with `{coordinator:string, model:string, setupComplete:boolean, roles:Record<string,string>, notifyMonitoring:boolean, notifyTaskDone:boolean}`. Role keys are coding/review/testing/research/planning/writing; empty means unassigned. `configure_routing` takes those editable fields and validates a connected coordinator/assigned agent supplied by the original host. `route_task` accepts `{id, project, text, role?, agent?, target?}` plus trusted host sessions; resolves an exact native/mailbox target, creates an ordinary editable draft only if unambiguous, and returns `{status:'ready',draft,purpose,agent}` or `{status:'needs_choice'|'unavailable',reason,choices?}`. Sending remains the existing claimed `send` path. No fallthrough to independent enquiry execution. MCP delegation uses scoped cooperative mailboxes and exposes routing in context, preserving user authorization and idempotency.

- [ ] Write/run failing tests for precedence, disabled/offline roles, no coordinator fallback, explicit override, legacy role preservation and one-time observed lifecycle announcements.
- [ ] Implement the shared policy and wire Mac discussion, new-chat and MCP paths; carry task title/agent/purpose with delivery receipts.
- [ ] Verify the focused suites and review the behavior for exact-owner/uncertain-send regressions.

## Task 2: Unified Agents setup and Hub task entry

Files: Workbench.tsx, Motchi.tsx, AgentDetail.tsx, new AgentRoles.tsx, motchi_workbench.rs, motchi.rs, prepare_upstream.py, relevant shared settings/notice UI and browser fixtures.

Consumes Task 1 interfaces. Route task then send its returned exact draft only after the explicit Send task action; unresolved choice leaves text saved. Put coordinator/model + per-agent role controls in Agents; remove separate Roles navigation, retain redirects for old deep links. First-run card links to this setup and suggests connected-host coordinator without replacing existing preferences. Use source-specific integration readiness when enabling role edits. Keep task questions and enquiry conversations separate.

- [ ] Test first-run and legacy settings, per-agent role save, no separate Roles page, task routing/announcement and unavailable destinations.
- [ ] Integrate UI and original native host transport with the shared policy.
- [ ] Verify type checks and desktop browser flow; capture synthetic screenshots for the short guide.

## Task 3: Branding and visual sharing guide

Files: upstream.lock.json display product, product build scripts, UI strings, distribution README/INSTALL/package.py/media, combined/discoverable/distribution skills and user-facing current docs. Keep internal filenames/IDs/storage where needed for backward compatibility.

- [ ] Rename visible product/app to Motchi Hub with old-path fallback; bump product to 0.23.0 and skill to 1.2.0.
- [ ] Make START-HERE a short picture-led guide: Install, Connect/assign roles, Send task, Watch/reply. Keep long agent/platform/developer details as optional references, not concatenated into the start page.
- [ ] Update skill: coordinator delegates user-authorized execution by role, announces actual receipts and monitors exact task outcomes.
- [ ] Validate skill/references, offline guide layout and package scope.

## Task 4: Acceptance and delivery

- [ ] Review whole change and fix supported findings.
- [ ] Run native Windows CI with actual installed renamed app and routing/notification fixtures; inspect evidence.
- [ ] Inspect Mac runtime safety and build/rollout only if existing ownership allows it; preserve all pending work.
- [ ] Publish source without force, export a new complete sharing folder/ZIP using matching Windows evidence, and verify hashes/privacy/config.
- [ ] Update memory/handoff with precise installed/source/package status and remaining limitations.
