# Skill package verification — 2026-11-09

Historical portable 0.1.1 record. The current shared native-agent review target
is documented in [agents/README.md](agents/README.md).

Source version **0.1.1**, companion protocol **1**.

- Skill frontmatter/name/reference validation passes.
- Seven packaging tests pass: deterministic output, exclusion of unrelated
  secrets/executables/extra entrypoints, version derivation, missing references,
  symlinked reference directories, binary content, safe output placement and
  required-file checks. Some tests cover multiple related invariants.
- All 13 documented MCP tool names match the actual portable server schema.
- Relative documentation links resolve; all skill references enter the ZIP.
- The actual updated `SKILL.md` is accepted by the companion's instruction
  parser. No sign-in, purchase or live entitlement is involved in that check.
- The generated ZIP contains one `SKILL.md`, one license and three references:
  **5 files, 13,514 bytes**, below the documented 100-file/5-MB agent-upload limit.
- Archive SHA-256: `129ef3ac631e6637f2f57a22cae2df731866e2c053ca8f5dc1efdc9693126990`.

The existing Mac/Windows prototype tests are recorded separately in
[historical desktop verification](https://github.com/101samuelai-ops/Motchi/blob/2bc78b3ec6b66d4a350b06f63b4b986cc20224f6/plugins/progress-pet/desktop/VERIFICATION.md). This skill update does
not establish new human voice acceptance, full native Mac feature parity,
per-agent acceptance or actual Agensi delivery. Examples are illustrative.

Official rules were fetched on 2026-11-09; see [COMPLIANCE.md](COMPLIANCE.md).
Agensi review, required-companion eligibility and live protected-skill/reference
loading remain unconfirmed. No upload to Agensi was performed.
