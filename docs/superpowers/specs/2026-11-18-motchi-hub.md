# Motchi Hub

Rename the customer-facing Motchi HUD to Motchi Hub, retaining existing technical IDs and storage so updates preserve state. Keep Agent HUD attribution. Replace the long start guide with a short visual walkthrough; move reference detail behind optional links.

Motchi coordinates work. Explicit recipient instructions override roles; otherwise each task goes to its configured role's agent. Missing/offline or ambiguous assignments ask for a choice and never silently execute on the coordinator. Existing approvals, drafts, question owners and uncertain sends survive. This applies to native discussion, Hub task entry and Motchi MCP/skill task delegation; external clients without a Motchi connection cannot be intercepted.

Agents contains account, coordinator/model and role setup together. First use offers Coordinator, Developer, Reviewer, Tester, Researcher, Planner and Writer presets. The first configured AI host is suggested as coordinator; choosing a coordinator does not assign execution roles or promise model entitlement. Existing assignments are migrated without overwrite. Standalone enquiries initially support the existing Codex provider; other connected hosts can coordinate through the Motchi skill/MCP. Preserve actual provider/model capabilities.

Motchi passively announces “Motchi is monitoring <task>”, “<task> sent to <agent> for <purpose>”, and “<task> is finished” on the corresponding observed transition. Queued delivery is distinct from execution; failure or an ordinary reply cannot prove completion. Persist deduplication and honor notification preferences. Speech follows existing speech settings; do not activate a paused microphone.

Complete focused regression/browser checks, build/test the renamed Windows installer on CI, publish source and replace the sharing deliverable with a new version. A Mac rollout requires fresh safe ownership checks; never restart active owned tasks or pending request connections. Phone work stays paused. No marketplace submission or new paid services.
