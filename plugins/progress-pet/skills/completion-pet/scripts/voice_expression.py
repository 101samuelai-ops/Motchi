"""Fixed delivery directions; user text is never interpreted as style code."""
import re


def delivery(text, tone='warm', expression='expressive'):
    if tone not in ('warm','calm','bright') or expression not in ('subtle','natural','expressive'):
        raise ValueError('Choose a supported voice tone and expression.')
    chinese = bool(re.search(r'[\u3400-\u9fff]',text))
    moods = {
        'warm': ('Warm, friendly and reassuring, like a considerate companion.', '温暖亲切、轻松真诚，像朋友面对面交谈。'),
        'calm': ('Calm, thoughtful and composed, with an easy conversational rhythm.', '平静从容、耐心自然，有思考感，语气舒缓但不拖沓。'),
        'bright': ('Bright, lively and engaged, with a light smile in the voice.', '轻快活泼、投入有精神，声音带一点笑意，但不要过度兴奋。'),
    }
    ranges = {
        'subtle': ('Subtle pitch variation and light emphasis. Avoid a flat read-aloud delivery.', '轻微自然的语调起伏和重点强调，避免平板念稿。'),
        'natural': ('Natural pitch variation, gentle stress on key words, and short pauses between thoughts.', '自然的抑扬顿挫，轻轻强调重点词，意思转换处短暂停顿。'),
        'expressive': ('Clearly varied conversational intonation and expressive rhythm. Emphasize key points, let questions sound curious, and let statements settle naturally. Keep it warm and believable, not theatrical.',
                       '有明显而自然的抑扬顿挫和聊天节奏，重点词有轻重变化，问句带好奇感，陈述句自然收尾。生动温暖但不夸张，不要播音腔。'),
    }
    index=int(chinese)
    boundary=(' Match the meaning of the words. Do not cheer bad news. Do not sing, laugh, add words, or omit words or numbers.' if not chinese else
              ' 语气符合原文意思，遇到问题或不确定性不要欢呼。不唱歌、不添加笑声、不增删字词或数字。')
    return {'language':'chinese' if chinese else 'english',
            'speaker':'vivian' if tone=='bright' else 'serena',
            'instruction':moods[tone][index]+' '+ranges[expression][index]+boundary,
            'tone':tone, 'expression':expression}


def speech_text(text):
    text=str(text).strip()
    if not text or len(text)>3000: raise ValueError('Reply is empty or too long for expressive speech.')
    # Pronunciation only. Keep contractions, figures, caveats and punctuation.
    return re.sub(r'\bmotchi\b','Mochi',text,flags=re.I)
