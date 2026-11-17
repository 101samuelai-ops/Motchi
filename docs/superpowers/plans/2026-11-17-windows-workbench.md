# Motchi Windows workbench and message reliability

The user requested a usable Windows edition, visible paper-plane sends, free-account
messaging where supported, separate enquiries and editable instructions, followed by
GitHub publication and a new sharing folder. VPN-dependent live tests are excluded.

Implementation uses the pinned native HUD, its existing question/message owners and
the shared portable project store. The old Electron prototype is not the Windows
product. Phone work and microphone changes are out of scope. Existing pending
questions, drafts and uncertain receipts must survive; never automatically replay.

## Work and verification

- [x] Fix discussion deadlines in `discussion_session.py` and `dog_bridge.py`.
  Reproduce active answers crossing the old deadline, then test inactivity, a hard
  ceiling, foreign events, cancellation and fresh enquiries after a failure.
- [x] Add a shared text workbench in `hud-companion/upstream-overlay/`, exposed
  through the native product extension. Show exact questions, project progress,
  separate read-only enquiries, editable unsent instructions and visible plane
  states. Keep native question ownership and existing HUD message delivery.
- [x] Extend the portable MCP core with cooperative agent mailboxes, scoped to a
  registered project and exact agent/conversation/run. Explicit acknowledgement
  distinguishes received work from queued work; a same-ID retry never duplicates.
  This path needs no paid API, but the client's account must support MCP/tools.
- [x] Add native Windows CI, frozen shared-core sidecars and an installer. Exercise
  the packaged core, native host and rendered workbench on Windows. Report physical
  device acceptance separately and keep voice unavailable on Windows.
- [x] Test supported account routes with fresh isolated IDs. Skip VPN accounts;
  distinguish educational Copilot from ordinary Free and fixture proof from live
  inference. No unsupported browser account is presented as a connected agent.
- [x] Update the combined skill and guides, audit the diff, publish normal commits,
  and create a new forwardable folder with checked files and exact qualification.

## Failure cases to cover

Changed/disappeared questions; duplicate or uncertain sends; edits racing dispatch;
app restart during delivery; long but active model responses; stale recipient runs;
project scope violations; Unicode Windows paths; no installed inference client;
reduced motion and keyboard use. No checklist/release gate closes from build alone.

The DSH Better Sidebar reference is a host-specific MIT plugin. Motchi implements
the requested workflow in its own host and skill, without claiming to load DSH.

## Verification ledger

The timeout, mailbox and workbench regressions pass (215 shared Python tests), as
do frontend type-checking and browser checks for edited drafts, visible plane
animation, saved uncertain answers and separate enquiries. A read-only review
found and verified repairs for receipt uncertainty, repeated dog opening, safe
question rejection, newer drafts, mailbox reconciliation and visible MCP messages.

A live official-SDK Copilot educational peer read, acknowledged and replied to an
authorized isolated Codex message. Ordinary Free entitlement was not tested;
VPN-dependent accounts were excluded. A live independent Codex enquiry passed
after correcting inherited MCP override names. No installed Mac apps, live
question owners, microphone preference or phone pairing were changed.

Windows release CI [44095011659](https://github.com/101samuelai-ops/Motchi/actions/runs/44095011659)
passed at 85f61e2dda82c212a50f015fb24a12a772b10c6c. Normal installed WebView2,
repeated husky opening, persistent drafts, retained missing-provider errors,
original-owner MCP question/answer, edited plane send/return and the central reply
feed all pass. Native tests and the frozen 26-tool MCP, including Unicode paths,
also pass. This is native CI fixture acceptance, not physical Windows or a fresh
Windows account test. The installer remains an unsigned developer preview.
The final installer-containing sharing folder and ZIP pass all 219 file/hash,
archive/privacy/scope checks. The 26-tool exported MCP loads through generated
settings, including Unicode/space paths and project-scope rejection. Skill validation
and the offline guide's desktop/mobile render/link checks pass. Source was published
to GitHub main by a verified non-forced fast-forward. Exact installer and archive
hashes, download links and remaining preview limits are in the continuation report.
