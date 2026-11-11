"""Exact ordinary-question voice replies. No permission or work decisions."""
import re


def normalized(text):
    text = re.sub(r'\s*[（(](?:recommended|推荐|建議|建议)[）)]\s*', '', str(text), flags=re.I)
    return re.sub(r'[\W_]+', '', text.casefold())


def option_answer(text, options):
    """Only unambiguous labels/ordinals send automatically; other text is a draft."""
    text = str(text).strip().strip(' .!?。！？')
    label = re.sub(r'^(?:i (?:choose|pick|prefer)|choose|pick|选|選|我选|我選)\s*', '', text, flags=re.I)
    matches = [o for o in options if normalized(o) == normalized(label)]
    if len(matches) == 1:
        return matches[0]
    numbers = {'first': 0, 'one': 0, '1': 0, '一': 0, 'second': 1, 'two': 1, '2': 1, '二': 1, '两': 1,
               'third': 2, 'three': 2, '3': 2, '三': 2, 'fourth': 3, 'four': 3, '4': 3, '四': 3,
               'fifth': 4, 'five': 4, '5': 4, '五': 4, 'sixth': 5, 'six': 5, '6': 5, '六': 5}
    ordinal = re.fullmatch(r'(?:(?:the|option|number)\s+)?(first|second|third|fourth|fifth|sixth|one|two|three|four|five|six|[1-6])(?:\s+(?:one|option))?|第?([一二两三四五六1-6])(?:个|個|项|項|种|種|个选项|個選項)?', label, re.I)
    if ordinal:
        index = numbers[(ordinal[1] or ordinal[2]).lower()]
        if index < len(options):
            return options[index]
    return None


def capture(bridge, target, allow_draft=False):
    if not isinstance(target, dict):
        raise ValueError('Choose the question you want to answer.')
    item = bridge.resolve(target.get('selection'))
    question = next((q for q in item.get('questions', []) if q.get('id') == target.get('questionId')
                     and (q.get('canReply') or allow_draft) and q.get('source') != 'checklist'), None)
    if not question:
        raise ValueError('This question is no longer answerable in Motchi. Refresh its card.')
    return {'selection': item['id'], 'questionId': question['id'], 'cwd': item['cwd'],
            'question': question['question'], 'options': list(question.get('options') or []),
            'source': question.get('source'), 'canReply': bool(question.get('canReply'))}


def reply(bridge, target, text, permitted, natural=False):
    permitted()
    if capture(bridge, target, allow_draft=not target.get('canReply', True)) != target:
        raise ValueError('The question changed while you were speaking. Please review it again.')
    answer = option_answer(text, target['options'])
    result = {'scope': 'question', 'selection': target['selection'], 'routedSelection': target['selection']}
    zh = bool(re.search(r'[\u3400-\u9fff]', text))
    if not target.get('canReply', True):
        return {**result, 'text': '已记下你的回答，但这个 Codex 问题尚未连接回复通道，还没有发送。' if zh else
                'I captured your reply here. This Codex question has no connected reply channel, so it has not been sent.',
                'questionReplyDraft': {'questionId': target['questionId'], 'selection': target['selection'],
                                       'question': target['question'], 'text': text, 'canReply': False}}
    if natural and answer is None:
        # Questions about the choice are discussion, never a silent selection.
        asking = bool(re.search(r'[?？]|^(?:why|what|how|which|could you explain|can you explain|tell me about)\b|为什么|怎么|如何|什么意思|解释|哪个好|有什么区别', text, re.I))
        ambiguous = (len(target['options']) > 1 and normalized(text) in ('yes','no','okay','ok','sure','maybe','是','好','好的','可以','不','都行','不知道')) or bool(re.search(r'\bor\b|还是|或者',text,re.I))
        if asking:
            permitted()
            discussion = bridge.ask_result({'selection':target['selection'],'autoFollow':False,
                'text': 'Explain this pending ordinary question and its choices. Do not choose or submit an answer.\nQuestion: '+target['question']+
                        '\nChoices: '+json_options(target['options'])+'\nUser asks: '+text,
                '_permitted':permitted, '_questionExplanation':True})
            permitted()
            if capture(bridge, target) != target:
                raise ValueError('The question changed while I was explaining it. Please review the current question.')
            return {**result,'text':discussion.get('text') or ('我还需要一点信息才能解释。' if zh else 'I need more context to explain that.'),
                    'questionClarification':True}
        if not ambiguous:
            # Send the user's full wording, including qualifications; never let
            # an answer model invent a choice or omit an extra condition.
            answer = text.strip()
    if answer is None:
        return {**result, 'text': 'Please review your spoken reply, then send it to this question.',
                'questionReplyDraft': {'questionId': target['questionId'], 'selection': target['selection'],
                                       'question': target['question'], 'text': text}}
    permitted()
    receipt = bridge.handle_action({'action': 'replyQuestion', 'selection': target['selection'],
                                    'questionId': target['questionId'], 'text': answer})
    # Preserve the real route's receipt: an answer in a multi-question request
    # may be saved locally until the other questions are answered.
    return {**result, **receipt, 'text': receipt.get('text') or ('已记下你的回答。' if zh else 'Your reply was recorded.'),
            'questionReply': {'questionId': target['questionId'], 'answer': answer}}


def json_options(options):
    import json
    return json.dumps(options, ensure_ascii=False)
