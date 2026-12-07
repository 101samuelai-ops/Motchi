# Motchi Hub

**One desktop chat for your AI agents.** Check progress, add a follow-up to a
running task, and send work to the agent assigned to the role.

![Motchi conversation with a checklist and ETA, using sample data](product/product-media/progress.png)

- **Ask Motchi.** Use General Chat or a project chat for explanations, planning
  and follow-up questions. Attach images and supported files from the composer.
- **Manage project work.** View recorded progress, checklists, priorities,
  blockers and sourced estimates. Start a supported agent chat or add a follow-up
  through a connected task route.
- **Coordinate agents.** Assign roles in Orchestra, send a Paper Plane to a
  reachable chat and receive linked replies in Motchi. Supported coding
  workflows cover development, review, fixes and verification.
- **Work from the Mac bubble or a paired device.** The Mac offers typing and
  optional local voice with captions. Paired Android and iPhone/iPad clients
  support scoped status or conversation access and encrypted file uploads.

Calendar, mail and other external actions depend on the selected agent's
authorized tools. A launch or queued Paper Plane confirms a delivery step.
Motchi needs a linked result to report the outcome.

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
| Android / iPhone / iPad | Android test APK and iPhone/iPad Home Screen web client. Physical device acceptance and a deployed HTTPS relay are pending. |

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
