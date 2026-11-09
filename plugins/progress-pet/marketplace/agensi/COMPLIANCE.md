# Agensi rules and this package

Historical portable 0.1.1 record. The current shared native-agent review target
is documented in [agents/README.md](agents/README.md).

Checked against official documentation on **2026-11-09**. This record describes
the prepared source package; it is not a marketplace approval or a claim of
full product acceptance.

| Rule | Implementation / status |
| --- | --- |
| One ZIP; one `SKILL.md` means a single skill | Exactly one entrypoint and four supporting text files under one top folder |
| Frontmatter name and description | Present; conservative portable metadata retained. Optional sales fields are supplied separately in LISTING.md |
| Agent upload limit: 100 files, 5 MB, text only | Packager allowlists five UTF-8 files and checks the smaller limits |
| No bundled dependencies or executables | No scripts run on the buyer, no installers/models, no node_modules/venv, no app or MCP configuration in the ZIP |
| Skill may teach use of an external MCP server | Uses the separately running Motchi MCP; dependency is disclosed in Needs access to |
| Installed plugins cannot be sold yet | Companion-dependent product classification remains **unconfirmed**; text packaging alone does not settle eligibility |
| Accurate listing and original/licensed material | Describes actual portable tools and limits; does not claim native Mac parity, all-agent control or verified human speech accuracy. Creator must confirm rights before submission |
| No outside checkout, upsell or external unlock codes | None in the skill or listing; intended purchase stays on Agensi |
| No separate refund restrictions | Agensi's guarantee applies; license adds no separate refund terms |
| Paid instructions are protected and not exported | Paid loads stay in the authorized invocation; project outputs persist, skill text and tokens do not pass to another agent |
| One active Agensi client per account | No silent reconnect; companion as authenticated custom host still needs live validation and licensing confirmation |
| Updates use Agensi's approval flow | Rebuild and upload reviewed ZIP; current live version remains until update approval; no automatic GitHub-to-Agensi publication |

The user wants the animated dog and wake-name voice to remain essential. Keep
those requirements explicit; do not relabel the paid product as a text-only
equivalent to avoid the required-companion review. The companion is external
software, and installed behavior cannot be delivered by `SKILL.md` alone.

## Before publishing

- Written acceptance of the required companion/custom host arrangement is still pending.
- Actual OAuth/owned-skill load and reference-file delivery through Agensi are unverified.
- Human microphone trials, Windows 11 installation, per-agent demonstrations and production signing/downloads remain in the desktop release gates.
- Price, unique listing name, creator identity/rights and customer-facing media still need to be finalized.

No seller-review message or marketplace submission is made by this folder's
scripts. GitHub upload is source versioning, not a listing or claim of approval.

## Official sources

- [What you can sell](https://www.agensi.io/docs/what-you-can-sell)
- [Package your skill](https://www.agensi.io/docs/packaging)
- [Protect your work and listing rules](https://www.agensi.io/docs/protect-your-work)
- [MCP connection and one-client policy](https://www.agensi.io/docs/mcp-server)
- [Update approval and buyer delivery](https://www.agensi.io/docs/updates)
- [Submit on the website](https://www.agensi.io/docs/submit-on-the-website)
- [Review and approval](https://www.agensi.io/docs/review-and-approval)
