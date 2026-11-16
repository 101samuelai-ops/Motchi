# Portable desktop installation audit

What this repo does: Motchi builds a native Mac companion and an Agent HUD host.
They share a Python service, project state and exact agent-request routes. This
audit assumes one user on one Apple Silicon Mac; it covers installation and launch,
not phone service or customer-scale hosting.

## Must fix

1. **The built companion carries the creator's paths.**
   - What this is: `skills/completion-pet/scripts/completion_pet.py` writes the
     selected project, current Python executable, lock and log into bundled
     `launch.json`. `CompletionPet.swift` requires a project and launches that Python.
   - Problem: Copying the app to another Mac leaves paths to nonexistent files or
     dependencies. Removing the launch file instead produces `Missing --project`.
   - Fix: Store user-selected project/runtime settings outside the signed bundle;
     add first-run project selection and resolve a bundled interpreter relative to
     the app. Treat a missing/moved folder as setup needed, not a silent replacement.
   - If skipped: A buyer cannot reliably launch the creator's working app.

2. **HUD discovers a development installation by fixed paths.**
   - What this is: `hud-companion/upstream-overlay/motchi.rs` looks for
     `Mochi.app`, its launch file and HUD executable under the user's Mochi support
     directory. It uses that launch file for the destination lock and safe reuse.
   - Problem: Dragging the pair into Applications leaves discovery and installed
     executable checks pointing elsewhere. Packaging two apps alone does not fix it.
   - Fix: Resolve the paired helper from the signed parent bundle and use one
     external user-state location for socket/lock/config. Preserve existing runtime
     identities through an explicit migration that never steals a live request.
   - If skipped: HUD can open while companion settings remain disconnected.

3. **There is no provisioned customer runtime.**
   - What this is: Source preparation needs Swift; the HUD build needs Node/pnpm,
     Bun and Rust. Runtime services use Python, the supported Codex/provider client,
     and optional separately prepared local speech packages/models. The MCP edition
     separately installs `mcp==1.26.0`.
   - Problem: A customer with only the downloaded app cannot reproduce these
     developer dependencies. System Python and PATH are not stable product inputs.
   - Fix: Ship the tested Python interpreter and required desktop dependencies with
     the app; build Swift/HUD executables before distribution. Detect supported
     agent clients explicitly. Make speech an optional, consented model download
     with size/license/integrity information and a working text-only first launch.
   - If skipped: Launch or discussion fails before the customer can use the product.

4. **Development identity cannot serve as the production release.**
   - What this is: The native source builder creates a digest-based local bundle ID;
     the HUD builder uses ad-hoc signing. The release packager requires stable
     `io.motchi.companion`/`io.motchi.hud`, Developer ID and notarization.
   - Problem: Reusing development identity can lose trusted permissions across
     builds, and the pair does not satisfy production package checks.
   - Fix: Use the stable production identities, one publisher team and hardened
     runtime; sign nested executables correctly, notarize/staple, then test the exact
     downloadable artifact on a fresh account. Keep credentials and user data external.
   - If skipped: Gatekeeper, microphone access and upgrades remain unpredictable.

## Smallest proposed desktop package

Use one public **Motchi.app** entry point based on the existing HUD, containing the
paired native companion as a signed helper and the tested Python runtime/resources.
Keep the existing process boundary, socket protocol and ownership rules. A DMG with
one app is sufficient for initial manual installation; a privileged daemon or new
installer framework is unnecessary for this scope.

On first launch, create an owner-only support directory, choose an explicit project
folder and connect the existing supported client/provider. Store these choices in
user state, outside the signed bundle. Start the helper with resolved paths and
`replace` disabled. Reuse its existing live owner; show recoverable connection
errors. Default voice to off until the user opts in. Show unsupported clients and
missing limits truthfully. Phone setup is excluded from first-run acceptance.

This requires focused changes to the native option/default path loader, HUD helper
resolution and a production builder/runtime inventory. The current packager also
needs a reviewed nested-bundle mode and matching verification before it can export
this shape. That is proposed implementation, not a completed installer. Keep the
current paired release packager's guards intact until its replacement is verified.

Acceptance is a fresh-account run without repository/build-tool/global-Python
access, followed by one ordinary question/reply, project/checklist access, an exact
supported message, second launch, quit/crash/recovery, upgrade/interruption/rollback
and uninstall/reinstall with explicit state retention. Record final hashes and
measured behavior. Optional voice requires a separate human trial.

Verdict: externalize user configuration, bundle the tested runtime and resolve the
helper relative to one signed app before calling this a customer installation.

Not checked: final production dependency/license inventory, new Mac hardware,
notarization credentials, offline model provisioning, actual fresh-customer install,
Hermes/Claude/Codex account acceptance or update-feed implementation. No installer,
account, deployment or purchase was created by this audit.
