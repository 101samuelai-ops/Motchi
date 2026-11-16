# Claude Free quota observer (experimental)

Claude Free's normal usage endpoint can omit all quota windows. Its ordinary message
responses can still include a real utilization fraction and reset timestamp. This
small Chrome extension reads account and usage metadata inside the signed-in
claude.ai tab, and observes those fields in ordinary response streams. It saves
only account/organization IDs, Free-plan status, allowance, reset and observation
times on the same Mac through Chrome Native Messaging. Login cookies and message
content stay in the browser. It never sends a prompt.

The browser is an independent quota source: a challenged desktop-cookie request
cannot block fresh browser evidence. When the page is visible, the observer makes
bounded same-origin account and usage GETs on load and about once per minute; focus
refresh is limited to once per 30 seconds. A single verified Free organization is
read automatically. Multiple memberships require a real usage/response URL to
select the organization. The HUD accepts the account evidence for three minutes.
Account changes, sign-out and unsupported plans invalidate its old scope. A failed
usage GET or a response with no numeric windows keeps allowance explicitly unknown.

## Enable

1. In Chrome, open `chrome://extensions`, enable Developer mode and Load unpacked
   this `claude-free-observer` directory. Copy its extension ID.
2. Run `python3 install_host.py --extension-id THE_ID` from this directory.
3. Reload claude.ai while signed in, then refresh Claude in Motchi HUD. Keep the
   tab open for browser account refresh. Update both the extension and native host
   when upgrading; version 0.2.0 adds a separate browser account record.

Version 0.3.0 also reports the provider's public region redirect at exactly
`https://claude.com/app-unavailable-in-region`. Chrome requests access to
`claude.com` for this additional content-script match; the script and message
receiver reject every other path. This page contributes only a `region-blocked`
status and the document's original navigation time. It reads no account, page text
or messages. It reports once when visible within 30 seconds of that navigation;
refocusing an old error tab cannot create a fresh observation. There is no
heartbeat or revalidation request, and its HUD status expires after three minutes.
Only a new document navigation can report a newer region restriction.
Newer authenticated browser account metadata supersedes the old restriction.
The separate `claude-browser-availability.json` record never overwrites account
identity or numeric quota observations, and a region warning does not sign out
the account. An independently established sign-out or transient failure retains
its original kind. A reported quota can remain visible alongside the website warning.

If Claude redirects here, website messages and a live quota test are blocked.
Check [Anthropic's supported locations](https://www.anthropic.com/supported-countries)
or contact Anthropic support. Signing in again or a paid upgrade is not a verified
fix for a region restriction. This observer has no website sending adapter. A Free
website account also does not establish Claude Code access; its
[quickstart](https://code.claude.com/docs/en/quickstart) lists the supported paid
subscriptions, Console credits and cloud providers.

If the Free usage endpoint returns no windows, the first numeric reading still
requires a normal response carrying explicit quota metadata. No fixed message count is invented. The
balance is **last observed**, with observation time and reset countdown. Activity
elsewhere may reduce it. Expiry clears the current allowance; it never assumes
100% replenishment. A fresh message supplies the next reading. Free-to-paid account
changes use the normal reader instead. Expired account verification cannot make
an old observation current. Claude desktop is not modified, and messages
sent only in the desktop app cannot update this browser observer.

Requires a current Free-plan account/bootstrap response in the browser. Handles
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
