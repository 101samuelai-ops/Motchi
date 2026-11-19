# 3 · Motchi Hub

**One Motchi for several connected agents.**

![Motchi Hub conversation — sample data](media/conversation.png)

Questions · replies · progress · roles · paper planes · available quotas.

![Agents and roles — sample data](../plugins/progress-pet/distribution/media/motchi-hub.png)

**Use:** install the preview, connect supported clients, assign roles in **Agents**,
then give Motchi a task. A login alone is not a message connection.

| System | Current delivery |
| --- | --- |
| Apple Silicon Mac | Developer source build; installed creator app tested |
| Windows x64 | Text preview; older installer passed native CI; rebuild for current source |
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

The shared desktop implementation stays in `plugins/progress-pet/` so existing
installations, hooks and build paths keep working. This is the Hub product entry
point; that legacy implementation is not the new agent-only Companion.
