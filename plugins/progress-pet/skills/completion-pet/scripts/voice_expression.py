"""Fixed delivery directions; user text is never interpreted as style code."""
import re


def delivery(text, tone='warm', expression='expressive'):
    if tone not in ('warm','calm','bright') or expression not in ('subtle','natural','expressive'):
        raise ValueError('Choose a supported voice tone and expression.')
    chinese = bool(re.search(r'[\u3400-\u9fff]',text))
    moods = {
        'warm': ('Warm, friendly and reassuring.', '温暖亲切，像朋友聊天。'),
        'calm': ('Calm, thoughtful conversation.', '平静耐心，自然交谈。'),
        'bright': ('Bright and lively, with a light smile.', '轻快活泼，带一点笑意。'),
    }
    ranges = {
        'subtle': ('Gentle pitch variation and light emphasis.', '轻微的语调起伏和重点强调。'),
        'natural': ('Natural intonation, easy rhythm and brief pauses.', '自然语调，轻松节奏，短暂停顿。'),
        'expressive': ('Conversational pitch and gentle emphasis; curious questions, settled statements.', '聊天般的抑扬顿挫，轻轻强调重点，问句好奇，陈述自然收尾。'),
    }
    index=int(chinese)
    boundary=(' Say only the provided words and numbers.' if not chinese else ' 只说原文，不增删字词或数字。')
    return {'language':'chinese' if chinese else 'english',
            'speaker':'vivian' if tone=='bright' else 'serena',
            'instruction':moods[tone][index]+' '+ranges[expression][index]+boundary,
            'tone':tone, 'expression':expression}


def speech_text(text):
    text=str(text).strip()
    if not text or len(text)>3000: raise ValueError('Reply is empty or too long for expressive speech.')
    # Pronunciation only. Keep contractions, figures, caveats and punctuation.
    return re.sub(r'\bmotchi\b','Mochi',text,flags=re.I)
