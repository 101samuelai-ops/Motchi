# Separate agent replies and caller recovery

Implemented 2026-11-10 for the existing native Mac companion.

The user reports that caller matching repeatedly labels their own voice unclear
or mismatched, requests separate Codex replies and Motchi chat, and accepts the
voice sound while asking for less delay. Neither real caller filtering nor
end-to-end latency is accepted yet.

## Conversation destinations

**Chat with Motchi** retains the normal discussion and its own text draft. Its
Talk button never borrows a pending agent question. **Reply to Codex** (or agent)
contains exact-question options, a separate text input, Answer by voice, reply
receipts and agent activity. Replies, recognition drafts and receipts never enter
the Motchi discussion history. Snapshot refresh preserves typed replies and input
focus. Switching back to chat cancels targeted question recording; selecting an
option also cancels capture for that same question. Normal microphone wake
listening remains enabled.

An incoming request selects the reply tab only when the user is not editing or
in an active voice conversation. Otherwise the tab shows its pending count.
Permission controls retain their real supported route; asking why access is
needed opens Motchi discussion without granting access. Observed Codex controls
remain visibly answerable only in Codex.

## Caller filtering

Sub-second wake audio is no longer accepted as a hard speaker reference.
Enrollment requires at least 1.2 voiced seconds in the wake or a clear first
addressed question. Later utterances remain gated against that temporary local
reference. The first question after a short wake must be spoken by the intended
caller alone; this does not separate overlapping people or authenticate identity.
A fresh wake after repeated rejections can relearn without replaying the entrance.
A visible Learn my voice again action resets a bad reference. Model failure has
its own message rather than falsely identifying a different person.

Fifty-five caller/lifecycle checks pass. The real local model accepted a clear
first question after a short wake and its same-speaker follow-up (0.780), and
rejected other English/Chinese fixture voices (0.154 / -0.032). These are recorded
fixtures, not acceptance of the user's microphone environment.

## Speech delay

Processing reassurances previously shared the answer's speech-synthesis queue.
They now use only prepared audio for two fixed public phrases. An uncached or
obsolete reassurance never starts synthesis or a fallback ahead of the answer;
visible processing feedback continues. Both English and Chinese synthesis paths
warm in the background. No private answer/audio cache is introduced.

On this Mac, preparation took 19.34 seconds once; cached notices returned in
0.003–0.041 ms. Two short complete answers synthesized in 3.75–3.76 seconds after
warm-up. This excludes recognition, endpoint and answer-provider time. The model
still produces a complete WAV before playback. The accepted voice, expressive
style and saved 1.25× playback rate are preserved.

## Verification

The shipped UI passes choice/voice/text routing, separate drafts and receipts,
snapshot focus, safe permission discussion and compact layout checks. Existing
Settings/planning UI and 21 desktop-render checks pass. Conversation, Codex question,
caller, local capture, paired transport, cancellation and speech-content tests
pass, including three new reassurance-queue/expiry checks. Images are inspected.

The update uses the existing app identity and state; no calendar APK or marketplace
publication is included. VOICE-02 remains open for a real bilingual two-person
trial. VOICE-03 records accepted sound but still needs latency acceptance.

The exact signed update is installed and all 49 runtime resources match source.
Nine projects reconnected without a catalog issue. The initial restart received
fresh microphone audio, but the final UI reload is waiting in macOS microphone
authorization (confirmed by sampling the helper's permission run loop). Existing
app identity, pairing and microphone preference were preserved. A macOS prompt
check is requested; the final live caller test remains pending.

## User retest — 2026-11-11

The user confirms that English and Chinese questions/follow-ups now work and
that the microphone prompt was allowed. Live checks verify nine connected
projects, pcmReady capture and audio age of 23–101 ms without a capture issue.
The earlier microphone-authorization blocker is resolved. A real two-person
result has not yet been confirmed, so VOICE-02 remains open.

The last live speech status disclosed a basic-local fallback. A separate probe
of the installed expressive runtime generated both languages successfully: the
first request took 23.624 seconds including cold startup (2.985 seconds actual
synthesis), then 3.518 seconds warm. This does not explain the earlier fallback
or confirm a new live expressive reply. Sound is accepted; startup and end-to-end
speech delay remain under VOICE-03. No application restart was required.
