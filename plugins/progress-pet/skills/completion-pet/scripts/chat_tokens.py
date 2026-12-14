"""Offline o200k BPE accounting. Custom-provider counts are a named estimate."""
import base64
from functools import lru_cache
import hashlib
from pathlib import Path
import re

METHOD='o200k_base BPE tokens (estimated for providers using a different tokenizer)'
PATTERN=r"[^\r\n\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}]*[\p{Ll}\p{Lm}\p{Lo}\p{M}]+(?i:'s|'t|'re|'ve|'m|'ll|'d)?|[^\r\n\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}]+[\p{Ll}\p{Lm}\p{Lo}\p{M}]*(?i:'s|'t|'re|'ve|'m|'ll|'d)?|\p{N}{1,3}| ?[^\s\p{L}\p{N}]+[\r\n/]*|\s*[\r\n]+|\s+(?!\S)|\s+"


class _FallbackEncoding:
    """Word/punctuation estimator when native tiktoken binary is unavailable on host Python ABI."""
    def encode_ordinary(self, text):
        if not text:
            return []
        return re.findall(r'\w+|[^\w\s]', text)


@lru_cache(maxsize=1)
def encoding():
    raw=Path(__file__).with_name('o200k_base.tiktoken').read_bytes().replace(b'\r\n',b'\n')
    if hashlib.sha256(raw).hexdigest()!='446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d':
        raise ValueError('Conversation tokenizer vocabulary is damaged.')
    try:
        try:from tiktoken import Encoding
        except ImportError:
            import sys
            if sys.platform!='darwin':raise
            dependencies=Path.home()/'Library/Application Support/Mochi/chat-python'
            if not dependencies.is_dir():raise
            sys.path.insert(0,str(dependencies))
            from tiktoken import Encoding
        ranks={base64.b64decode(word):int(rank) for word,rank in (line.split() for line in raw.splitlines())}
        return Encoding(name='motchi_o200k',pat_str=PATTERN,mergeable_ranks=ranks,special_tokens={})
    except ImportError:
        return _FallbackEncoding()


def count(text):
    return len(encoding().encode_ordinary(text))
