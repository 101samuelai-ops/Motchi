# Three Motchi products — 19 November 2026

The latest user definition supersedes the older combined “Motchi + HUD” offer.

| Level | Product root | Delivered behaviour | Dependency |
| --- | --- | --- | --- |
| 1 | `motchi-companion/` | Instructions used inside the current agent chat | Host can load skills and perform the requested work |
| 2 | `smart-digital-calendar/` | Existing Android device client; target is one chosen agent | Existing paired Mac service; universal clients and strict agent isolation unqualified |
| 3 | `motchi-hub/` | Shared desktop conversation, supported agent routes, roles and quota readers | Existing shared implementation in `plugins/progress-pet/`, supported clients and accounts |

The separation is in product entry points, contracts and exports. There is still
one shared desktop implementation, not three copied codebases. Its `completion-pet`
module is the Hub's native UI/voice engine, not the new agent-only Companion product.
Existing technical paths, hooks, app IDs, saved owners and cache names are retained.

## Exports

- Companion `package.py`: exactly one SKILL.md and licence; no runtime dependency.
- Hub `package.py --format agensi`: exactly one workflow SKILL.md and licence;
  explicitly needs an already connected Hub MCP server. No installer is included.
- Hub `package.py --format share`: existing scoped developer source/MCP/guide
  export. Calendar and agent-only Companion are excluded. No personal app bundle.
- Calendar: existing build entry point remains; no APK, pairing or phone rollout
  is performed as part of this separation.

The two current skill candidates each use version 1.0.0. Existing runtime version
0.23.0 is independent. Source snapshots include a commit/hash manifest; an old
0.23.0 installer is not evidence for new source with the same runtime version.

## Marketplace boundary

Official Agensi docs checked on 19 November 2026 say installed plugins are not
offered, executables fail upload checks, and external MCP workflow dependencies
must be declared under Needs access to. The agent-only Companion avoids that
runtime dependency. The Hub workflow is a review candidate, not an approved way
to sell a full desktop installer. No listing, price or marketplace approval exists.

The old roadmap completion count measures its historical criteria. It does not
certify these new products, supported platforms, customer setup or marketplace
eligibility. Existing checklists retain their identities and states.
