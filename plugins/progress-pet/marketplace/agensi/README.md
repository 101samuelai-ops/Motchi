> Superseded product naming (19 November 2026): the new agent-only Companion is
> `motchi-companion/`; the multi-agent desktop product is `motchi-hub/`.
> This older native-dependent edition is preserved for compatibility. Use the
> root README for current packaging and sale status.

# Motchi — Agensi skill source

**Current target: [Motchi Agent Companion](agents/README.md), source 0.3.0 / protocol 2.**
The native Mac dog now has shared MCP project/question/message/draft tools. The
smart-calendar edition remains separate. Use the new six-text-file export for
review; the Codex-only 0.2.0 and portable 0.1.1 material below is historical.

This is the dedicated marketplace folder in the private Motchi repository.
The uploadable skill is [skill/motchi-project-companion/SKILL.md](skill/motchi-project-companion/SKILL.md).
Source version **0.1.1**, companion protocol **1**.

The package carries Motchi's project-discussion and checklist workflow. The
animated dog, wake-name microphone, desktop Settings and background operation
in this historical release depended on the retired [Electron companion](https://github.com/101samuelai-ops/Motchi/blob/2bc78b3ec6b66d4a350b06f63b4b986cc20224f6/plugins/progress-pet/desktop/README.md). A text
skill alone cannot reproduce those desktop functions or add unsupported controls
to an agent. [Companion behavior](skill/motchi-project-companion/references/companion.md)
records the current feature boundary, including differences from native Mac Motchi.

## Folder contents

```text
agensi/
├── skill/motchi-project-companion/
│   ├── SKILL.md
│   ├── LICENSE.txt
│   └── references/
│       ├── tools.md
│       ├── companion.md
│       └── examples.md
├── package.py
├── tests/test_package.py
├── LISTING.md
├── COMPLIANCE.md
├── VALIDATION.md
├── SELLER_REVIEW.md
└── CHANGELOG.md
```

Only the five files under `skill/motchi-project-companion/` enter the ZIP. Seller
notes, tests, app installers, models, state, credentials and build dependencies
are excluded. Do not upload the repository or `desktop/` as a skill.

## Build the upload

From the repository root, run with Python 3.12:

```sh
python3 plugins/progress-pet/marketplace/agensi/package.py --output work/agensi/motchi-project-companion-0.1.1.zip
python3 -m unittest discover -s plugins/progress-pet/marketplace/agensi/tests -p 'test_*.py' -v
```

The packager emits the ZIP and a manifest with the source version, protocol,
member hashes and archive checksum. Repeated builds of the same files are
identical. The manifest and generated ZIP remain local artifacts, outside Git.
See [recorded validation](VALIDATION.md) for this version's results and limits.

## Agensi preparation and review

The text package follows the documented file/size/layout rules checked on
2026-11-09. This is not Agensi acceptance. Its required desktop companion and
custom authenticated host need the written clarification in [SELLER_REVIEW.md](SELLER_REVIEW.md).
The [compliance record](COMPLIANCE.md) distinguishes satisfied packaging rules
from unresolved eligibility, licensing and product checks.

After eligibility and release gates pass, use Agensi Creator Studio to upload
the generated ZIP and complete the fields in [LISTING.md](LISTING.md). Do not
advertise exact native-Mac feature parity, universal agent support or completed
human voice acceptance. Validate unique listing name, actual dependencies,
screenshots and price in the submission interface. A local package or GitHub
commit does not create a live Agensi listing.

This private GitHub copy is the creator's original source. Customers receive
protected text only through their authorized Agensi connection; they do not need
repository access. Do not ask buyers to clone this repository or export a paid
skill to disk. Companion downloads use a separate official signed distribution
channel once configured, with no outside checkout or unlock-code requirement.

## Updates

Edit the canonical skill and references here, bump `metadata.version`, update
CHANGELOG, validate and build a new ZIP. Review it through Creator Studio; Agensi
serves the newest approved version on the next authorized load. Its listing
version is managed separately from this source version. Updating GitHub alone
does not update buyers.

Companion changes use their own signed installer/update channel and must retain
protocol compatibility. Check the [current release guide](../../release/README.md)
before changing sales claims.
