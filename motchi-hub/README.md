# Motchi Hub

**One desktop chat for your AI agents.** Check progress, add a follow-up to a
running task, and send work to the agent assigned to the role.

![Motchi conversation with a checklist and ETA, using sample data](product/product-media/progress.png)

- **Check progress and ETA.** See the reported checklist, remaining work and an
  estimate based on agent updates or clearly labelled fallback ranges.
- **Continue the same task.** Ask a separate enquiry or send an editable Paper
  Plane to a supported agent chat.
- **Coordinate agents.** Assign roles and set role prompts. Supported coding
  workflows can hand off development, review, fixes and verification.
- **Get answers in one chat.** Motchi can consult an authorized specialist
  through a Paper Plane and return the reply to the original conversation.
  It asks when the route is unclear and before creating a project folder.
- **Manage chat history.** Use `/compact` in the Hub or desktop text bubble
  to summarize older context while keeping the transcript. Delete a recent
  or project chat from its sidebar action after confirming the chat name.
- **Find skills.** In **Skills → GitHub**, search public skills with your GitHub
  CLI sign-in, copy a pinned download link, or save the skill folder to your
  local library. Open **Downloaded** to preview saved skills.
- **Talk to Motchi on Mac.** Optional local Qwen shows live captions. Replies
  stream as text and can be stopped or regenerated.

![Agents and roles — sample data](../plugins/progress-pet/distribution/media/motchi-hub.png)

**Use:** install the preview, connect supported clients, assign roles in **Agents**,
then give Motchi a task. A login alone is not a message connection.

Chat generally first. Try “Create a new project called Travel notes” or
“Open a new chat to research local speech tools.” [Conversation examples](../docs/HUB_OPEN_CHAT.md).

| System | Current delivery |
| --- | --- |
| Apple Silicon Mac | Developer source build with optional local voice |
| Windows x64 | Text preview with an unsigned installer when matching CI evidence is included |
| Linux | Portable MCP source; no qualified GUI |
| Android / iPhone | Paused; not included |

**Agensi:** the Hub app is not an uploadable skill. The separate workflow ZIP
requires an existing Motchi MCP connection and is a review candidate only.
Production installers and customer acceptance still block a full Hub sale.

[Install](../plugins/progress-pet/distribution/INSTALL.md) · [Agent/free-plan matrix](../plugins/progress-pet/distribution/AGENT-COMPATIBILITY.md) · [Sale status](MARKETPLACE.md)

```sh
python3 motchi-hub/package.py --format share --output /path/to/new-hub-folder
python3 motchi-hub/package.py --format agensi --output /path/to/new-hub-workflow.zip
```

Open `PRODUCT.html` in the share folder for the visual guide and `INSTALL.html`
for setup.

[Browse the code by capability](SOURCE.md). The Hub archive contains this
product's source and the shared runtime needed by the desktop build.
The build continues to use the existing paths under `plugins/progress-pet/`.
