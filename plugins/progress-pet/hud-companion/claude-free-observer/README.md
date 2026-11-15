# Claude Free quota observer (experimental)

Claude Free's normal usage endpoint can omit all quota windows. Its ordinary message
responses can still include a real utilization fraction and reset timestamp. This
small Chrome extension observes only those fields on claude.ai and saves them on
the same Mac through Chrome Native Messaging. Motchi matches the organization to
its authenticated desktop account and uses the observation only for a Free plan
when the normal endpoint has no windows. It does not send test prompts. When needed, it refreshes same-origin account metadata
(at most once per 30 seconds of observed message activity) to avoid using a stale
plan identity. Login cookies stay with the browser.

## Enable

1. In Chrome, open `chrome://extensions`, enable Developer mode and Load unpacked
   this `claude-free-observer` directory. Copy its extension ID.
2. Run `python3 install_host.py --extension-id THE_ID` from this directory.
3. Reload claude.ai, signed into the same account as Claude desktop. After your
   next normal completed message, refresh Claude in Motchi HUD.

The first reading requires real usage. No fixed message count is invented. The
balance is **last observed**, with observation time and reset countdown. Activity
elsewhere may reduce it. Expiry clears the current allowance; it never assumes
100% replenishment. A fresh message supplies the next reading. Free-to-paid account
changes use the normal reader instead. Account or network verification failure
keeps the existing unavailable state. Claude desktop is not modified, and messages
sent only in the desktop app cannot update this browser observer.

Requires an observed Free-plan account/bootstrap response in the browser. Handles
legacy completion SSE, quota refusal JSON and uncompressed/gzip Connect
StreamTimeline protobuf frames; changed APIs remain unavailable. No prompt, reply,
credential, cookie or audio is saved or sent to a third-party service. The observer
has no task/approval capability. Remove the extension and native host registration
to disable it. Local observations live under Motchi's agent-hud support directory.

Protocol research: [Claude Usage Extension](https://github.com/lugia19/Claude-Usage-Extension)
and [claude-ext-common protocol observations](https://github.com/lugia19/claude-ext-common/tree/main/scripts/bard).
Those projects are GPL-3.0; their implementation is not bundled or copied. This
module independently decodes only documented field numbers for quota metadata.
The provider can change this private response format; this is not an official API.
