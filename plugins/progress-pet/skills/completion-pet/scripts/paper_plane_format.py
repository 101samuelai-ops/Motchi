"""Lossless BabelTele field encoding for agent-facing Paper Planes."""
from pathlib import Path

FIELDS = dict(line.split('\t') for line in
              Path(__file__).with_name('babeltele_fields.tsv').read_text(encoding='ascii').splitlines())
FORMAT = 'babeltele'
SENDER_GUIDANCE = (
    'For substantial agent handoffs and replies, write BabelTele: S[section], *(entity):key=value, '
    '?condition=>action, and !constraint. Preserve exact IDs, paths, literals, numbers, '
    'permissions, exceptions, uncertainty and all acceptance criteria. Keep exact quotations and code verbatim.'
)


def babeltele(text):
    """Encode explicit field labels while leaving the field values verbatim."""
    if text.startswith(('S[', '@[')) or any(mark in text for mark in ('```', '~~~', '\r')):
        return text, text.startswith(('S[', '@['))
    lines = text.split('\n')
    mapped = []
    aliases = {}
    for line in lines:
        field, separator, value = line.partition(': ')
        if separator and value and field in FIELDS:
            alias = FIELDS[field]
            aliases[alias] = field
            line = f'{alias}={value}'
        mapped.append(line)
    if not aliases:
        return text, False
    legend = ','.join(f'{alias}={field}' for alias, field in aliases.items())
    return f'@[{legend}]\n' + '\n'.join(mapped), True
