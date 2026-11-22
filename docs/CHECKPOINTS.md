# Project checkpoints

| Project | File location | Last confirmed checkpoint | Next action |
| --- | --- | --- | --- |
| Motchi Hub | [Motchi checkout root](../) | 2026-11-22. The 0.23.1 developer preview is based on `c82c9ca`. Notch-side marks, Free-plan downtime, and Paper Plane routing passed focused tests. Both signed Mac apps restarted at 0.23.1 and the ownership lease recovered. | Verify the notch tooltip in the installed Hub against a visible Claude Desktop Free-limit banner with Accessibility access. |

The prior Paper Plane checkpoint records 378 passing Hub Python tests, including the expired Claude Desktop mailbox case. Compound requests that add work to the current task and ask Claude Desktop to review it still need implementation and regression coverage.

The November 21 Codex and Claude Desktop round trip is confirmed by both receipts in the isolated acceptance test project. On November 22, that chat's mailbox lease had expired and Claude Desktop showed a Free message limit until 20:50 local time. A fresh round trip is pending. The real Motchi resume check also needs a mailbox scoped to this checkout and read access to `AGENTS.md` and this ledger. The configured file connector denied both reads.
