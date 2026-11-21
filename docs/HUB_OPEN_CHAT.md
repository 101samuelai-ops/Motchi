# Motchi Hub: general conversation

Open Motchi and speak or type. You do not have to select a project first.

| Say | What happens |
| --- | --- |
| “What projects do we have?” | Lists the locally indexed projects. |
| “Explain Alpha’s progress.” | Reads available Alpha history and progress. |
| “This is a general task, not a current project.” | Leaves the project-choice question and returns to general chat. |
| “Create a new project called Travel notes.” | Creates a local folder and registers it in Hub. |
| “Write a packing checklist.” | Uses the writing role. A new general task gets a fresh connected agent chat; immediately after project creation it uses that project. |
| “Open a new chat.” | Asks for its first task. Does not resend an old draft. |
| “Also add a regression test.” | Uses the recent exact task destination when available; rechecks its connection and turn. |

Hub-created projects live in the application's data folder under `Projects`.
“General tasks” is the default workspace for tasks that do not name an existing
project. Creating a Hub project does not register a project in every external
agent's sidebar. It creates no Git repository or paid service.

New tasks follow the assigned role or an explicit agent. Missing roles and
unavailable connections are reported; the coordinator is not a fallback worker.
Automatic sending can be disabled. In that mode a new chat waits for “send task”
or “cancel”; normal enquiries still work. Existing question and approval replies
keep their original owners. Uncertain deliveries are never automatically replayed.

Open conversation reads cached project discovery and local registered-project
metadata. This avoids waiting for the full legacy snapshot. Project answers still
retrieve bounded, available history and expose review freshness; this is not a
claim to index every file or remote agent chat.

## Free components considered

Checked the public GitHub repository metadata and README on 2026-11-19.

| Option | Decision |
| --- | --- |
| [Superpowers](https://github.com/obra/superpowers) (MIT) | Used the already installed systematic-debugging, testing and verification workflows. Reproduces the failure before changing code. No duplicate install. |
| [Karpathy Guidelines](https://github.com/forrestchang/andrej-karpathy-skills) | Used the installed workflow to keep this repair focused. It guides coding, not the runtime's chat intelligence. |
| Existing local SQLite project store | Selected for this fix: already records projects, roles and receipts. No extra server, model or subscription. |
| [Sherpa-ONNX](https://github.com/k2-fsa/sherpa-onnx) (Apache-2.0 code) | Preferred next speech experiment: local streaming Chinese/English recognition and desktop support. Not installed or selected as the active speech engine. Specific model license, hardware latency and real microphone accuracy must be checked. |
| [Pipecat](https://github.com/pipecat-ai/pipecat) (BSD-2-Clause) | Useful voice pipeline framework; defer the larger integration while stabilizing the existing desktop loop. Paid integrations are optional, not included by being open source. |
| [LiveKit Agents](https://github.com/livekit/agents) (Apache-2.0 code) | Useful for WebRTC and remote sessions. Adds a server layer unnecessary for the current desktop-only scope. Its turn models have a separate license. |

No new paid API or hosted service is added by this repair. The configured answer
model is unchanged: its existing account allowance or API billing still applies.
Free source code does not make an existing paid model free. Fully offline answers
would require a separately tested local language model, not just a skill import.

Voice continues to use the existing local setup. This routing repair is not
human speech acceptance or a new streaming-recognition release. Phone work remains
paused; Companion and Calendar product scope is unchanged.
