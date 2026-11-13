"""Local turn-taking policy shared by all Mac conversation entry points.

Silence is a candidate boundary, never proof that a person has finished.
The capture owner supplies only current-turn acoustic/text evidence.
"""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class TurnDecision:
    finish: bool
    reason: str


def decide(text, cue, probability, silence_ms, *, answering=False, patient=False, followup=False):
    text = text or ''
    state = cue.get('state', 'unavailable')
    minimum = 2000 if patient else 560
    if silence_ms < minimum: return TurnDecision(False, 'pause')
    if not text.strip(): return TurnDecision(False, 'no_words')
    if followup and silence_ms >= max(minimum,1200):return TurnDecision(True,'explicit_followup')
    if state in ('unfinished', 'filler', 'greeting'):
        return TurnDecision(False, 'unfinished')
    if answering and silence_ms >= max(minimum, 1200):
        return TurnDecision(True, 'answer')
    if state == 'acknowledgment': return TurnDecision(False, 'acknowledgment')
    meaningful = len(re.findall(r'\b[a-z]+\b', text, re.I)) >= 3 or len(re.findall(r'[\u3400-\u9fff]', text)) >= 5
    if state == 'unknown' and (not meaningful or silence_ms < 1200):
        return TurnDecision(False, 'short_fragment')
    if probability >= (.9 if silence_ms < 1200 else .65):
        return TurnDecision(True, 'acoustic_end')
    if state == 'request' and silence_ms >= 1200 and (probability >= .4 or silence_ms >= 2000):
        return TurnDecision(True, 'complete_request')
    if state == 'unknown' and meaningful and silence_ms >= 3000:
        return TurnDecision(True, 'complete_statement')
    return TurnDecision(False, 'thinking_pause')
