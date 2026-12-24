"""BabelTele envelope adapter with protected literal digests and token accounting.

Compresses semantic payloads only; literal values (IDs, commands, paths,
revisions, hashes, JSON keys, approval IDs, numeric values) stay exact in
`literal_manifest` and are protected by SHA-256 digests.

Decode failures or digest mismatches fail closed or fall back to verified
canonical text — never asking a model to repair a literal.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import copy
import math
import re
from typing import Any, Callable, Mapping

from .contracts import CorrelationIds, canonical_digest

try:
    import paper_plane_format as _ppf
except ImportError:  # pragma: no cover - fallback when imported without scripts on sys.path
    from pathlib import Path
    import importlib.util

    _ppf_path = Path(__file__).resolve().parents[1] / "paper_plane_format.py"
    _spec = importlib.util.spec_from_file_location("paper_plane_format", _ppf_path)
    assert _spec is not None and _spec.loader is not None
    _ppf = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_ppf)


class EnvelopeIntegrityError(ValueError):
    """Raised when a literal or canonical digest check fails (always fail-closed)."""


class EnvelopeDecodeError(ValueError):
    """Raised when a BabelTele payload cannot be decoded losslessly."""


@dataclass(frozen=True)
class TokenComparison:
    tokenizer_name: str
    is_exact_tokenizer: bool
    canonical_tokens: int
    babeltele_tokens: int
    saved_tokens: int
    savings_ratio: float
    net_benefit: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class BabelTeleEnvelope:
    encoding: str
    correlation: CorrelationIds
    literal_manifest: dict[str, Any]
    literal_digest: str
    semantic_payload: str
    canonical_fallback: str
    canonical_digest: str

    def __post_init__(self) -> None:
        if self.encoding not in ("canonical", "babeltele"):
            raise ValueError(f"Unsupported encoding: {self.encoding!r}")
        if not isinstance(self.correlation, CorrelationIds):
            raise ValueError("correlation must be a CorrelationIds instance.")
        if not isinstance(self.literal_manifest, dict):
            raise ValueError("literal_manifest must be a dict.")
        if not isinstance(self.literal_digest, str) or len(self.literal_digest) != 64:
            raise ValueError("literal_digest must be a 64-char SHA-256 hex digest.")
        if not isinstance(self.canonical_digest, str) or len(self.canonical_digest) != 64:
            raise ValueError("canonical_digest must be a 64-char SHA-256 hex digest.")
        if not isinstance(self.semantic_payload, str) or not isinstance(self.canonical_fallback, str):
            raise ValueError("semantic_payload and canonical_fallback must be strings.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "encoding": self.encoding,
            "correlation": self.correlation.to_dict(),
            "literal_manifest": copy.deepcopy(self.literal_manifest),
            "literal_digest": self.literal_digest,
            "semantic_payload": self.semantic_payload,
            "canonical_fallback": self.canonical_fallback,
            "canonical_digest": self.canonical_digest,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> BabelTeleEnvelope:
        return cls(
            encoding=data["encoding"],
            correlation=CorrelationIds.from_dict(data["correlation"]),
            literal_manifest=copy.deepcopy(dict(data["literal_manifest"])),
            literal_digest=data["literal_digest"],
            semantic_payload=data["semantic_payload"],
            canonical_fallback=data["canonical_fallback"],
            canonical_digest=data["canonical_digest"],
        )


@dataclass(frozen=True)
class DecodedEnvelope:
    encoding: str
    correlation: CorrelationIds
    literal_manifest: dict[str, Any]
    semantic_text: str
    literal_digest: str
    canonical_digest: str
    used_fallback: bool = False
    fallback_reason: str | None = None


_WORD_PUNCT_RE = re.compile(r"\w+|[^\w\s]", re.UNICODE)


def _word_punct_tokens(text: str) -> int:
    return len(_WORD_PUNCT_RE.findall(text))


def _utf8_div4_tokens(text: str) -> int:
    encoded = text.encode("utf-8")
    return math.ceil(len(encoded) / 4) if encoded else 0


def _try_o200k_counter() -> tuple[str, bool, Callable[[str], int]] | None:
    try:
        import chat_tokens  # type: ignore[import-not-found]

        # Probe once to confirm tiktoken is actually importable.
        chat_tokens.count("ok")
        return ("o200k_base", True, chat_tokens.count)
    except Exception:
        return None


def default_tokenizers() -> list[tuple[str, bool, Callable[[str], int]]]:
    counters: list[tuple[str, bool, Callable[[str], int]]] = []
    exact = _try_o200k_counter()
    if exact is not None:
        counters.append(exact)
    counters.append(("word_punct_estimate", False, _word_punct_tokens))
    counters.append(("utf8_bytes_div4_estimate", False, _utf8_div4_tokens))
    return counters


def measure_babeltele_benefit(
    canonical_text: str,
    babeltele_text: str,
    *,
    tokenizers: Mapping[str, Callable[[str], int]] | None = None,
) -> list[TokenComparison]:
    """Measure token savings per tokenizer; never assume BabelTele always saves tokens."""
    if tokenizers is not None:
        entries = [(name, False, fn) for name, fn in tokenizers.items()]
    else:
        entries = default_tokenizers()

    results: list[TokenComparison] = []
    for name, is_exact, counter in entries:
        c_tok = int(counter(canonical_text))
        b_tok = int(counter(babeltele_text))
        saved = c_tok - b_tok
        ratio = (saved / c_tok) if c_tok > 0 else 0.0
        results.append(
            TokenComparison(
                tokenizer_name=name,
                is_exact_tokenizer=is_exact,
                canonical_tokens=c_tok,
                babeltele_tokens=b_tok,
                saved_tokens=saved,
                savings_ratio=round(ratio, 6),
                net_benefit=saved > 0,
            )
        )
    return results


def _compute_canonical_digest(
    correlation: CorrelationIds,
    literal_manifest: Mapping[str, Any],
    canonical_fallback: str,
) -> str:
    return canonical_digest([correlation.to_dict(), literal_manifest, canonical_fallback])


def encode_envelope(
    correlation: CorrelationIds,
    literal_manifest: Mapping[str, Any],
    semantic_text: str,
    *,
    prefer_babeltele: bool = True,
    require_net_savings: bool = False,
    tokenizer: Callable[[str], int] | None = None,
) -> BabelTeleEnvelope:
    """Build a digest-checked canonical or BabelTele envelope."""
    literals = copy.deepcopy(dict(literal_manifest))
    lit_digest = canonical_digest(literals)
    can_digest = _compute_canonical_digest(correlation, literals, semantic_text)

    if not prefer_babeltele:
        return BabelTeleEnvelope(
            encoding="canonical",
            correlation=correlation,
            literal_manifest=literals,
            literal_digest=lit_digest,
            semantic_payload=semantic_text,
            canonical_fallback=semantic_text,
            canonical_digest=can_digest,
        )

    encoded_text, did_encode = _ppf.babeltele(semantic_text)
    if not did_encode:
        return BabelTeleEnvelope(
            encoding="canonical",
            correlation=correlation,
            literal_manifest=literals,
            literal_digest=lit_digest,
            semantic_payload=semantic_text,
            canonical_fallback=semantic_text,
            canonical_digest=can_digest,
        )

    if require_net_savings:
        tok_map = {"selected": tokenizer} if tokenizer is not None else None
        comparisons = measure_babeltele_benefit(semantic_text, encoded_text, tokenizers=tok_map)
        if not comparisons[0].net_benefit:
            return BabelTeleEnvelope(
                encoding="canonical",
                correlation=correlation,
                literal_manifest=literals,
                literal_digest=lit_digest,
                semantic_payload=semantic_text,
                canonical_fallback=semantic_text,
                canonical_digest=can_digest,
            )

    return BabelTeleEnvelope(
        encoding="babeltele",
        correlation=correlation,
        literal_manifest=literals,
        literal_digest=lit_digest,
        semantic_payload=encoded_text,
        canonical_fallback=semantic_text,
        canonical_digest=can_digest,
    )


def decode_babeltele_text(text: str) -> str:
    """Decode `@[alias=Field,...]` BabelTele text back to canonical `Field: value` lines."""
    if not text.startswith("@["):
        raise EnvelopeDecodeError("Missing BabelTele legend header '@['.")
    header, sep, body = text.partition("\n")
    if not sep or not header.endswith("]"):
        raise EnvelopeDecodeError("Malformed BabelTele legend header.")
    legend_body = header[2:-1]
    if not legend_body:
        raise EnvelopeDecodeError("Empty BabelTele legend.")

    aliases: dict[str, str] = {}
    for pair in legend_body.split(","):
        alias, eq, field_name = pair.partition("=")
        if not eq or not alias or not field_name or alias in aliases:
            raise EnvelopeDecodeError(f"Malformed BabelTele legend entry: {pair!r}")
        aliases[alias] = field_name

    restored: list[str] = []
    for line in body.split("\n"):
        alias, eq, value = line.partition("=")
        if eq and alias in aliases:
            restored.append(f"{aliases[alias]}: {value}")
        else:
            restored.append(line)
    return "\n".join(restored)


def decode_envelope(
    envelope: BabelTeleEnvelope,
    *,
    fail_closed: bool = False,
) -> DecodedEnvelope:
    """Verify protected literal and canonical digests, then decode semantic payload."""
    actual_lit_digest = canonical_digest(envelope.literal_manifest)
    if actual_lit_digest != envelope.literal_digest:
        raise EnvelopeIntegrityError(
            "Protected literal_manifest digest mismatch; refusing to decode or repair literals."
        )

    actual_can_digest = _compute_canonical_digest(
        envelope.correlation,
        envelope.literal_manifest,
        envelope.canonical_fallback,
    )
    if actual_can_digest != envelope.canonical_digest:
        raise EnvelopeIntegrityError("Canonical envelope digest mismatch; failing closed.")

    literals_copy = copy.deepcopy(envelope.literal_manifest)

    if envelope.encoding == "canonical":
        return DecodedEnvelope(
            encoding="canonical",
            correlation=envelope.correlation,
            literal_manifest=literals_copy,
            semantic_text=envelope.semantic_payload,
            literal_digest=envelope.literal_digest,
            canonical_digest=envelope.canonical_digest,
        )

    try:
        decoded = decode_babeltele_text(envelope.semantic_payload)
        if decoded != envelope.canonical_fallback:
            raise EnvelopeDecodeError("Decoded BabelTele text diverged from canonical fallback.")
    except EnvelopeDecodeError as exc:
        if fail_closed:
            raise
        return DecodedEnvelope(
            encoding="babeltele",
            correlation=envelope.correlation,
            literal_manifest=literals_copy,
            semantic_text=envelope.canonical_fallback,
            literal_digest=envelope.literal_digest,
            canonical_digest=envelope.canonical_digest,
            used_fallback=True,
            fallback_reason=str(exc),
        )

    return DecodedEnvelope(
        encoding="babeltele",
        correlation=envelope.correlation,
        literal_manifest=literals_copy,
        semantic_text=decoded,
        literal_digest=envelope.literal_digest,
        canonical_digest=envelope.canonical_digest,
    )
