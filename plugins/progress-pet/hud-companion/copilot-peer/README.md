# Copilot Paper Plane preview

This optional source preview returns text replies from the existing GitHub Copilot
account through its official SDK. It sends the selected Paper Plane's text to
GitHub Copilot. It has no file or command tools and is not an execution destination
for Motchi workflows. It is not bundled with the installed Hub.

Use Node.js 24+, Python 3.11+, and an officially signed-in Copilot CLI account.
Run these commands in this directory with your GitHub login and an existing
Motchi project ID. The project ID is in Motchi's MCP `list_projects` output.

```sh
npm install
node peer.mjs check --account LOGIN
node peer.mjs open --account LOGIN --project PROJECT_ID
```

In the Hub Workbench, choose the `copilot-included:` mailbox in the project's
Paper Plane recipient list and send a short text question. The mailbox lease
lasts five minutes. The SDK refreshes its authenticated account and included
allowance before each reply.

```sh
node peer.mjs list --account LOGIN --project PROJECT_ID
node peer.mjs reply --account LOGIN --project PROJECT_ID --message MESSAGE_ID
```

The connector requires the matched login, a positive provider-reported
`premium_interactions` allowance, and confirmation that the pool cannot bill
or continue past that allowance. Unknown and exhausted readings both block sends.
Free and educational are separate plan readings. A live educational-account
exchange tested the protocol used here. Ordinary Free still needs a live test
with a qualifying account. A timeout holds the recorded claim for inspection.
An exact terminal SDK quota error stores a quota-stop record and surfaces a notice in Motchi. It does not forward
the task or retry the model call. A completed reply that could not reach its
sender appears as `reply-ready` in the list. Reconnect the sender and run
`node peer.mjs deliver --account LOGIN --project PROJECT_ID --message MESSAGE_ID`
to deliver the saved reply without another model call.
