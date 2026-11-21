# Quota recovery policy

User decision, 19 November 2026: **transfer to an eligible assigned backup agent;
wait if none is available.** This is the agreed behavior for future implementation,
not an active automatic-recovery feature.

## Current behavior

Hub shows available quota evidence and routes new explicit tasks using roles or
an exact recipient. It does not schedule task resumption at reset or transfer
unfinished tasks automatically. A provider client may retry independently.
Paper-plane delivery and role assignments do not establish either capability.

The optional [Copilot Paper Plane preview](../plugins/progress-pet/hud-companion/copilot-peer/README.md)
checks the quota of the actual SDK session. It can retain a typed terminal
quota error for one text reply. This evidence is scoped to that Paper Plane. It
cannot establish that an unrelated Copilot CLI session or a Hub workflow
stopped. The shared prompt now describes the fallback policy and its limits.

## Required implementation

1. Confirm that the exact original task stopped because of quota. A warning,
   low balance, timeout, disconnect or unknown delivery is insufficient.
2. Save its task, original instructions, completed work, remaining work, workspace,
   outstanding decisions and receipt. Keep approvals with their original owner.
3. Select an explicitly assigned backup for the same role and project, with an
   actual execution connection and fresh evidence of usable allowance. Unknown
   quota, web login alone, ambiguous chats and paid overage are not eligibility.
4. Transfer once, with a durable receipt and a Motchi notification. The original
   worker must not resume in parallel. Preserve prior work; do not replay the
   original whole task or an uncertain send.
5. If no eligible backup exists, keep the checkpoint waiting. Recheck a known reset
   and actual connection/allowance before resuming. A clock reaching a guessed
   reset is not proof of replenished quota. Expose waiting/cancel controls and the
   reason through Motchi.

Acceptance must exercise confirmed quota failures, changing backup availability,
restart recovery, unknown quota/reset, explicit recipients, disabled roles,
pending questions/approvals, duplicate events and uncertain sends. Do not label
the feature automatic until both checkpoint ownership and installed end-to-end
delivery are verified.
