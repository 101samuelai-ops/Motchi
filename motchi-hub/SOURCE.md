# Motchi Hub source by capability

The [Hub source archive](README.md) keeps the original paths so it can be
built after extraction. The desktop app is assembled from the Motchi overlay
and the [pinned Agent HUD source](../plugins/progress-pet/hud-companion/upstream.lock.json).
The Mac voice and settings helper uses the shared completion-pet engine.

## Chat and drafts

- [Workbench](../plugins/progress-pet/hud-companion/upstream-overlay/Workbench.tsx) renders the chat, composer, questions, and Paper Plane drafts.
- [WorkbenchNavigation](../plugins/progress-pet/hud-companion/upstream-overlay/WorkbenchNavigation.tsx) renders chat history and navigation.
- [ChatController](../plugins/progress-pet/skills/completion-pet/scripts/chat_controller.py) coordinates enquiry generation and cancellation.
- [ChatStore](../plugins/progress-pet/skills/completion-pet/scripts/chat_runtime.py) persists conversations, generations, and local chat memory. [Workbench chat actions](../plugins/progress-pet/skills/completion-pet/scripts/chat_workbench.py) connect it to the desktop.

## Agent routing and Paper Planes

- [TaskComposer](../plugins/progress-pet/hud-companion/upstream-overlay/TaskComposer.tsx) prepares a task for a selected project and role.
- [Routing](../plugins/progress-pet/skills/completion-pet/scripts/hub_routing.py) resolves exact recipients, roles, and dispatch decisions.
- [Mailbox](../plugins/progress-pet/skills/completion-pet/scripts/agent_mailbox.py) handles leases, pickup, acknowledgements, and linked replies.
- [Native Workbench bridge](../plugins/progress-pet/hud-companion/upstream-overlay/motchi_workbench.rs) invokes the workbench and dispatches native actions.
- [Paper Plane formatting](../plugins/progress-pet/skills/completion-pet/scripts/paper_plane_format.py) formats structured handoffs. [FlightLayer](../plugins/progress-pet/hud-companion/upstream-overlay/FlightLayer.tsx) renders flight animation.

## Orchestra and review

- [Orchestra](../plugins/progress-pet/hud-companion/upstream-overlay/Orchestra.tsx) renders project teams and run stages.
- [Team selection](../plugins/progress-pet/skills/completion-pet/scripts/orchestra.py) chooses a configured team for a project task.
- [Workflows](../plugins/progress-pet/skills/completion-pet/scripts/hub_workflow.py) starts runs, records checkpoints, and advances stages.
- [MCP Connection](../plugins/progress-pet/skills/completion-pet/scripts/agent_mcp.py) serves agent tools, including workflow and scoped review access.

## Progress, skills, and settings

- [TaskProgressCard](../plugins/progress-pet/hud-companion/upstream-overlay/TaskProgressCard.tsx) renders a run's checklist and ETA.
- [SkillLibrary and ProjectChecklists](../plugins/progress-pet/hud-companion/upstream-overlay/WorkbenchGalleries.tsx) show bundled skills and recorded project checklists. In the Skill Library's GitHub tab, search public `SKILL.md` files with a GitHub CLI login (`gh auth login`). Results link to the file revision on GitHub.
- [AgentStore](../plugins/progress-pet/skills/completion-pet/scripts/agent_store.py) records run updates, projects, and queues. [Task lifecycle](../plugins/progress-pet/skills/completion-pet/scripts/task_lifecycle.py) applies task status changes.
- [Account integration](../plugins/progress-pet/hud-companion/upstream-overlay/motchi_accounts.rs) and [account state](../plugins/progress-pet/skills/completion-pet/scripts/account_connections.py) handle desktop clients and sign-in state.
- [NotchAgentMarks](../plugins/progress-pet/hud-companion/upstream-overlay/NotchAgentMarks.tsx) and [RefreshUsageButton](../plugins/progress-pet/hud-companion/upstream-overlay/RefreshUsageButton.tsx) show and refresh observed quota.

## Dock and Mac voice

- [MotchiDock](../plugins/progress-pet/hud-companion/upstream-overlay/MotchiDock.tsx) opens the conversation from the HUD.
- [Native Mac UI](../plugins/progress-pet/skills/completion-pet/scripts/CompletionPet.swift) manages the local conversation window.
- [MacMicrophone](../plugins/progress-pet/skills/completion-pet/scripts/MacMicrophone.swift) captures microphone input. [MacVoice](../plugins/progress-pet/skills/completion-pet/scripts/mac_voice.py) handles speech turns and playback.

## Build and verification

- [prepare](../plugins/progress-pet/hud-companion/prepare_upstream.py) applies the Motchi overlay and builds the Hub skill catalog.
- [build_workbench](../plugins/progress-pet/hud-companion/build_workbench.py) freezes the workbench and MCP runtime. The [runtime file list](../plugins/progress-pet/skills/completion-pet/scripts/workbench-runtime.json) also drives the portable export.
- [build_upstream](../plugins/progress-pet/hud-companion/build_upstream.py) builds the Mac app. The [Windows workflow](../.github/workflows/motchi-windows.yml) builds and tests the Windows package.
- [package](../plugins/progress-pet/distribution/package.py) writes the Hub source, MCP, and skill archives. [Hub tests](../plugins/progress-pet/hud-companion/tests/) exercise the desktop and runtime.
