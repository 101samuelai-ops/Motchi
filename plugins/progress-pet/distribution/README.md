![Motchi — your desktop companion](media/motchi.png)

![Motchi Hub — your agents in one place](media/motchi-hub.png)

# Motchi + Motchi Hub

**Give Motchi the task. Your team does the work.**

One place for agent questions, replies, project progress and available quotas.
Motchi coordinates the agents you connect and sends work to their assigned roles.

## 1. Install

Extract the ZIP. On Windows, run **windows/Motchi-Hub-Setup.exe**.
It is an unsigned preview. Mac currently requires a developer build;
Linux supports the portable MCP connection only.

Copy **motchi/** into your agent’s skills folder and connect the included MCP
runtime using [Install](INSTALL.md). Each person uses their own accounts.

## 2. Choose your team

Open **Agents**. Connect a client, choose Motchi’s coordinator/model and assign
Developer, Reviewer, Tester or another role. Suggested roles are a starting point;
review and save them. A coordinator does not automatically get every job.

![Agents — coordinator, model and roles together](media/team.png)

## 3. Give Motchi a task

Open **Motchi → Overview**, add your project folder and describe the task. Press
**Send task**. Motchi uses the assigned role; a named recipient overrides it.
If several chats match, choose one. Offline tasks stay unsent.

![Send a task through its assigned role](media/task.png)

## 4. Watch and reply

Motchi announces what it monitors, where work was sent and when recorded work
finishes. Reply to connected agent questions in **Questions**.

Use **Enquiries** to discuss progress while work continues. Use **Paper planes**
to edit and queue extra instructions without interrupting the active task.

![Monitoring, delivery and completion updates](media/updates.png)

Free accounts work where the connected client supports tools and has allowance.
Unknown quotas stay unknown. A website login alone cannot receive paper planes.

[Agent / free-plan checklist](AGENT-COMPATIBILITY.md) · [Platforms](PLATFORMS.md) · [Details](CAPABILITIES.md)

**To share:** send this clean ZIP. Open **START-HERE.html** for the illustrated guide.

Built on [Agent HUD](https://github.com/jazzenchen/agent-hud-open). Version 0.23.0
preview. Phone access and the video demo are deferred.
