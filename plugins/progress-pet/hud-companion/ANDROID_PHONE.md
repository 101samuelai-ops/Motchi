# Android phone connection

Motchi already has an Android client in `../android/` (Android 8 or later). It is
the same project/conversation client used by the calendar, with portrait and
landscape layouts. An additional phone pairs as its own device; it does not
replace or revoke the calendar.

## Recommended route

1. Install a signed Motchi Android APK on the phone.
2. Keep phone and Mac on the same Wi-Fi. Open the Motchi companion on the Mac.
3. In the **calendar/combined edition**, create a short-lived Motchi pairing code
   on the Mac. Enter its pairing payload in Android. The client pins the Mac's
   certificate and receives its own revocable device credential.
4. Verify the dashboard, one project question, saved comment and reconnect.
   Choose the phone microphone for addressed phone speech; there is still only
   one owner when using the Mac microphone.
5. Revoke just that phone from the Mac when it is no longer used.

The Codex-only edition deliberately has no network listener or calendar pairing.
Phone access must use the existing calendar/combined service, or a separately
reviewed adapter; opening the HUD does not expose the local settings socket.
The Mac must remain awake for live answers. Away-from-home access is not included.
No new APK or phone installation is performed by the settings update.

## What Agent HUD provides

Pinned Agent HUD Open includes a distinct opt-in **Local Network** service. It
uses HTTPS certificate pinning, a single-use invitation lasting five minutes,
a per-device bearer token, and snapshot/change/event endpoints. See its
`docs/local-network.md` at the pinned revision. A custom Android client could
consume that protocol to display its readings. This is separate from Motchi's
project/discussion API, and the credentials are not interchangeable.

The public repository does not supply the private iPhone/Watch/iCloud product
or an Android client. Reusing Motchi's existing Android app is the smaller step.
A later adapter can add HUD usage/statistics to that app without creating a
second microphone or bypassing exact-project work confirmation. Remote agent
approvals and universal control are not implied by successful pairing.
