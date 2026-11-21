"""Local wake-name routing. Unaddressed speech never reaches the answer provider.

Ambient wake detection stays on the Mac. The selected provider may refine
addressed speech. This controller asks read-only questions, never work or approvals.
"""
import re
import secrets
import subprocess
import tempfile
import threading
import time
from pathlib import Path


def addressed(text):
    # User-selected name-only activation: greeting is optional and the name
    # can occur within a sentence. Keep the question on either side of it.
    # Close name pronunciations are accepted; everyday unrelated words stay excluded.
    english = r"(?<![a-z])(?:motchi|mochi|mochie|motchie|moki)(?![a-z])"
    chinese = r"(?:莫奇|莫琪|摩奇|莫琦|魔奇|摸奇)"
    match = re.search(english+'|'+chinese, text, re.I)
    if not match:return None
    prefix, suffix = text[:match.start()], text[match.end():]
    before = text[:match.start()].strip(' ,.!?，。！？:：')
    greeting = re.fullmatch(r'(?:hey|hi|hello|okay|ok|你好|您好|嘿|嗨|喂)',before,re.I)
    if before and not greeting and not prefix.rstrip().endswith((',', '，', '?', '？')) and not suffix.lstrip().startswith((',', '，')):
        # A name used as the project subject must survive routing: “How is
        # Motchi doing?” activates, but still asks about that exact project.
        return text.strip()
    if greeting:before=''
    after = text[match.end():].lstrip(' ,.!?，。！？:：')
    return (before+(' ' if before and after else '')+after).strip()


def ends_conversation(text):
    """Whole-utterance goodbyes; never a quote, task completion or permission."""
    text = str(text or '').strip().casefold().replace('’', "'")
    command = addressed(text)
    text = (text if command is None else command).strip(' ,.!?，。！？:：;；')
    # A trailing name without punctuation is also a direct goodbye.
    text = re.sub(r'\s+(?:motchi|mochi|mochie|motchie|moki)$', '', text).strip(' ,.!?')
    return bool(re.fullmatch(
        r"(?:(?:ok|okay|thanks|thank you)[, ]+)?(?:that's all|that is all|that's enough|"
        r"we're done|we are done|i'm done|i am done|goodbye|bye(?: bye)?|you can go now|"
        r"(?:let[’\']?s |we can )?(?:stop|leave it|wrap up)(?: here| now)?|talk (?:to you )?later|see you(?: later)?|end (?:the |this )?conversation)(?: for (?:now|today))?(?:[, ]+(?:thanks|thank you))?"
        r"|(?:(?:好的|好了|好|那)[，, ]*){0,2}(?:就这样(?:吧)?|就這樣(?:吧)?|先这样(?:吧)?|先這樣(?:吧)?|"
        r"先聊到这(?:里)?(?:吧)?|今天先到这(?:里)?|回头再聊|先休息吧|没事了|沒事了|不用了|结束对话|結束對話|今天到这里|今天到這裡|再见|再見|拜拜)(?:[，, ]*谢谢)?",
        text))


def project_matches(text, projects):
    text = text.casefold().replace('’', "'")
    matches = []
    for project in projects:
        for alias in [project['name']] + project.get('aliases', []):
            alias = alias.casefold().strip()
            if not alias or (len(alias) < 3 and not re.search(r'[\u3400-\u9fff]', alias) and text.strip() != alias):
                continue
            pattern = re.escape(alias)
            if re.fullmatch(r"[\w .'-]+", alias, re.ASCII):
                pattern = r'(?<!\w)' + pattern + r'(?!\w)'
            if re.search(pattern, text):
                matches.append(project)
                break
    return matches


def unfinished(text):
    """Conservative extra hold for explicit unfinished clauses, not a turn model.

    Run only after the acoustic completion model. Manual Finish bypasses this
    guard; punctuation added by ASR cannot turn a dangling clause into a fact.
    """
    return turn_text(text)['state'] in ('unfinished', 'filler')


def conversational_followup(text):
    """Short follow-up questions only; acknowledgments still need a question."""
    return bool(re.fullmatch(
        r'\s*(?:why|why not|how so|tell me more|go on|continue|more details?|what else|'
        r'为什么|为什么呢|為什麼|怎么说|怎麼說|详细说说|詳細說說|继续|繼續|还有呢|還有呢)[.!?。！？\s]*',
        str(text or ''), re.I))


def turn_text(text):
    """Bounded bilingual text cues, combined with the acoustic turn model.

    This is deliberately inspectable grammar, not a learned intent classifier
    or speaker recognition. ASR's invented punctuation is never evidence that
    a clause is complete. Unknown statements still need acoustic confidence.
    """
    text = str(text or '').strip().rstrip(' ,.!?，。！？:：;；…').casefold().replace('’', "'")
    command = addressed(text)
    text = text if command is None else command
    if not text:
        return {'state': 'greeting' if command is not None else 'filler', 'reason': 'No question yet'}
    if ends_conversation(text):
        return {'state': 'request', 'reason': 'Explicit end of conversation'}
    if re.fullmatch(r"(?:u+h+|u+m+|e+r+m+|h+m+|ah|er|嗯+|呃+|额+|啊+|唔+)[\s,，.。…]*", text):
        return {'state': 'filler', 'reason': 'Thinking sound'}
    if re.fullmatch(r"(?:yes|yeah|yep|okay|ok|right|sure|thanks|thank you|got it|i see|uh huh|好的|好|对|對|是的|知道了|明白了|谢谢|謝謝)", text):
        return {'state': 'acknowledgment', 'reason': 'Acknowledgment, not a new question'}
    dangling = (
        r"\b(?:and|or|but|because|especially|including|whether|such as|for example|if|although|unless|whereas|"
        r"the|a|an|my|your|our|of|to|for|about|with|in|on|is|are|was|were|that means|which means)$",
        r"\b(?:can|could|would|should|will|do|does|did|have|has) (?:i|you|we|it|they)$",
        r"\b(?:how (?:can|could|would|should|will|do|does|did) (?:i|you|we|it|they) (?:scale|build|implement|add|use|change)|"
        r"(?:tell|show) me|(?:walk|talk) me through|let me (?:think|explain)|i (?:want|need) to)$",
        r"(?:尤其是|特别是|特別是|因为|因為|所以|但是|可是|如果|以及|然后|然後|比如|例如|还有|還有|包括|"
        r"的|关于|關於|是否|有没有|有沒有|我想问一下|我想問一下|我想知道|你能不能|能不能帮我|能不能幫我|怎么把|怎麼把)$",
    )
    if any(re.search(pattern, text) for pattern in dangling):
        return {'state': 'unfinished', 'reason': 'The clause still expects more words'}
    english = len(re.findall(r'\b[a-z]+\b', text)) >= 2 and re.search(
        r'\b(?:what|which|when|where|why|how|who)\b|\b(?:can|could|would|will) you\b|'
        r'\b(?:tell|show|explain|summarize|summarise|describe|compare)\b|\b(?:walk|talk) me through\b|\bi (?:need|want) (?:an? |the )?update\b', text)
    chinese = len(re.findall(r'[\u3400-\u9fff]', text)) >= 3 and re.search(
        r'什么|什麼|哪些|哪个|哪個|哪一|哪项|哪項|哪里|哪裡|哪儿|哪兒|多少|怎么|怎麼|如何|为什么|為什麼|'
        r'何时|何時|能否|是否|吗|嗎|请|請|告诉|告訴|介绍|介紹|解释|解釋|总结|總結|进度|進度', text)
    return {'state': 'request' if english or chinese else 'unknown',
            'reason': 'Complete question or request' if english or chinese else 'Use acoustic completion and a patient pause'}


def continues_question(text):
    """A short repair before an answer; never an open follow-up permission."""
    cue = turn_text(text)
    if cue['state'] in ('filler', 'acknowledgment', 'greeting'):
        return False
    text = str(text).strip()
    return bool(len(re.findall(r'\b[a-z]+\b', text, re.I)) >= 2 or
                len(re.findall(r'[\u3400-\u9fff]', text)) >= 2 or
                re.match(r'^(?:wait|actually|no|especially|because)\b', text, re.I))


def explicit_question(text):
    """Bounded text confirmation for a hesitant acoustic end prediction.

    ASR punctuation alone is insufficient. This is a heuristic for explicit
    questions/requests, not a language model or main-speaker identification.
    """
    return turn_text(text)['state'] == 'request'


class VoiceCompanion:
    def __init__(self, transcribe, projects, ask, permitted, speak=None, clock=time.monotonic, transcribe_request=None, refine_addressed=None, discuss=None, reply_question=None):
        self.transcribe, self.projects, self.ask = transcribe, projects, ask
        self.permitted, self.speak, self.clock = permitted, speak, clock
        self.transcribe_request = transcribe_request
        self.refine_addressed = refine_addressed
        self.discuss = discuss
        self.reply_question = reply_question
        self.lock = threading.RLock()
        self.sessions = {}
        self.cancelled = {}
        self.revisions = {}

    def cancel(self, device, generation):
        with self.lock:
            self.cancelled[(device, generation)] = self.clock()
            if self.sessions.get(device, {}).get('generation') == generation:
                self.sessions.pop(device, None)
            self.cancelled = {k: v for k, v in self.cancelled.items() if self.clock() - v < 3600}

    def allowed(self, device, generation):
        with self.lock:
            if (device, generation) in self.cancelled or not self.permitted(device):
                raise ValueError('Wake listening was paused or device access was revoked.')

    def replace(self, device, generation, replacement):
        """A fresh wake may retain an unresolved project choice, never a lease."""
        with self.lock:
            previous = self.sessions.get(device, {})
            self.cancel(device, generation)
            if previous.get('generation') == generation and previous.get('question') and previous.get('choiceUntil', 0) > self.clock():
                self.sessions[device] = {k: previous[k] for k in ('question', 'choices', 'choiceUntil') if k in previous}
                self.sessions[device].update(generation=replacement, id=secrets.token_urlsafe(24), awaiting=False, until=0)

    def choice_pending(self, device, generation):
        with self.lock:
            session = self.sessions.get(device, {})
            return bool(session.get('generation') == generation and session.get('question') and
                        session.get('choiceUntil', 0) > self.clock())

    def run(self, device, request, audio, *, transcript=None, question_target=None):
        local_guard = request.get('_permitted') if callable(request.get('_permitted')) else None
        generation = request.get('generation')
        if not isinstance(generation, str) or not re.fullmatch(r'[a-zA-Z0-9-]{8,100}', generation):
            raise ValueError('A voice session generation is required.')
        self.allowed(device, generation)
        with self.lock:
            self.allowed(device, generation)
            previous = self.revisions.get(device, (generation, 0))
            revision = (previous[1] if previous[0] == generation else 0) + (request.get('preview') is not True)
            stamp = (generation, revision)
            self.revisions[device] = stamp
            old = self.sessions.get(device, {})
            continuing = bool(request.get('session') and request['session'] == old.get('id') and
                              generation == old.get('generation') and old.get('awaiting') is True and old.get('until', 0) > self.clock())
            same_session=bool(request.get('session') and request['session']==old.get('id') and generation==old.get('generation'))
            session = dict(old) if same_session else {'id': secrets.token_urlsafe(24), 'generation': generation}
            if generation==old.get('generation') and old.get('question') and old.get('choiceUntil',0)>self.clock():
                session['question']=old['question'];session['choices']=old.get('choices',[])
        def check_current():
            self.allowed(device, generation)
            if self.revisions.get(device) != stamp:
                raise ValueError('Voice request was superseded by the completed question.')
        def current():
            # Trusted capture can briefly withhold a speculative answer while
            # checking resumed speech. Never hold the session lock while waiting.
            if local_guard: local_guard()
            with self.lock:
                check_current()
        # Provider choice cannot turn ambient listening into cloud capture.
        # Only the server-validated follow-up lease, explicit Listen now, or a
        # locally recognized wake name authorizes cloud refinement.
        request = dict(request, _device=device, _addressed=continuing or request.get('activated') is True,
                       _permitted=current)
        # Only trusted in-process callers can reuse a checked endpoint transcript.
        # A JSON request field cannot bypass recognition.
        text = (transcript if transcript is not None else
                self.transcribe_request(audio,request) if self.transcribe_request else self.transcribe(audio)).strip()
        current()
        command = addressed(text)
        if command is None and not continuing and request.get('activated') is not True:
            return {'wake': False}
        if command is not None and not request['_addressed'] and self.refine_addressed:
            text = self.refine_addressed(audio, dict(request,_addressed=True), text).strip()
            current()
            command = addressed(text)
        command = text if command is None else command
        if request.get('preview') is not True and ends_conversation(command):
            current()
            self.cancel(device, generation)
            return {'wake': True, 'dismissed': True, 'sessionSeconds': 0,
                    'heard': command, 'text': '', 'stopPlayback': True}
        result = {'wake': True, 'session': session['id'], 'sessionSeconds': 30, 'heard': command, 'transcript': text}
        if request.get('preview') is True:
            result.update(partial=True, text=command or "I'm listening. Go ahead.")
            with self.lock:
                check_current()
                session['until'] = self.clock() + 20
                session['awaiting'] = True
                self.sessions[device] = session
            return result
        if command and question_target and self.reply_question:
            answer = self.reply_question(question_target, command, current)
            current()
            result.update(answer, question=command)
        elif command and self.discuss:
            # The discussion bridge owns the exact original question and offered
            # project IDs. Never concatenate a reply into another ambiguous query.
            answer=self.discuss({'text':command,
                                 'projectId':request.get('projectId'),'selection':request.get('selection'),
                                 '_voice': True, 'conversationScope':'open' if device=='motchi-local-desktop' else 'chat', 'operationId':request.get('operationId'),
                                 '_voiceTurnId':request.get('_voiceTurnId') if device=='motchi-local-desktop' else None,
                                 '_permitted':current})
            current()
            if answer.get('dismissed'):
                self.cancel(device, generation)
                return {'wake': True, 'dismissed': True, 'sessionSeconds': 0,
                        'heard': command, 'text': '', 'stopPlayback': True}
            result.update(answer,question=command)
            if answer.get('scope')=='choice':
                session.update(question=command,choices=answer.get('choices',[]),choiceUntil=self.clock()+60)
            else:
                for key in ('question','choices','choiceUntil'): session.pop(key,None)
        elif not command:
            result['text'] = ('我在。想了解哪个项目，或者有什么想聊的？' if re.search(r'[\u3400-\u9fff]',text)
                              else "I'm here. What would you like to ask about your projects?")
        else:
            # Captions, general discussion and exact replies never need the full
            # project/history snapshot. Only the legacy project-only route does.
            projects = [] if question_target else self.projects()
            selected = next((p for p in projects if p['id'] == request.get('projectId')), None)
            named = project_matches(command, projects)
            choices = session.get('choices', [])
            # A spoken project name can resolve the previous ambiguity while
            # retaining the original question, rather than asking it again.
            if len(named) == 1:
                selected = named[0]
            elif len(named) > 1:
                selected = None
            if not named and choices:
                selected = None
                ordinal = re.fullmatch(r'(?:(?:the|number)\s+)?(first|second|third|fourth|one|two|three|four|1|2|3|4)(?:\s+one)?[.!?]?', command.strip(), re.I)
                if ordinal:
                    index = {'first': 0, 'one': 0, '1': 0, 'second': 1, 'two': 1, '2': 1,
                             'third': 2, 'three': 2, '3': 2, 'fourth': 3, 'four': 3, '4': 3}[ordinal[1].lower()]
                    selected = next((p for p in projects if index < len(choices) and p['id'] == choices[index]), None)
            if selected:
                question = session.pop('question', None) or command
                session.pop('choices', None)
                selection = request.get('selection') if selected['id'] == request.get('projectId') else selected['selection']
                if not any(c['id'] == selection for c in selected['chats']):
                    raise ValueError('The selected chat changed. Refresh the project.')
                current()
                answer = self.ask(selected, selection, question)
                current()
                result.update(text=answer.get('text') or 'No answer was returned. Please try again.',
                              projectId=selected['id'], selection=selection, projectName=selected['name'], question=question)
            else:
                candidates = named or projects
                session.update(question=session.get('question') or command, choices=[p['id'] for p in candidates],choiceUntil=self.clock()+60)
                result.update(choices=[{'id': p['id'], 'name': p['name'], 'folderLabel': p.get('folderLabel', '')} for p in candidates],
                              text='Which project do you mean? ' + ', '.join(p['name'] for p in candidates[:4]) +
                              ('.' if candidates else 'Open a project in Codex on your Mac first.'))
        current()
        with self.lock:
            check_current()
            session['awaiting'] = not bool(command)
            session['until'] = self.clock() + (20 if session['awaiting'] else 0)
            result['sessionSeconds'] = 20 if session['awaiting'] else 0
            self.sessions[device] = session
        return result


def spoken_wav(text):
    """Offline macOS speech. The caller owns the short-lived output bytes."""
    text = str(text).strip()
    # Never read a clipped claim whose caveat may be beyond the cutoff.
    if not text or len(text) > 650:
        return None
    with tempfile.TemporaryDirectory(prefix='motchi-reply-') as directory:
        root = Path(directory)
        source, target = root / 'reply.aiff', root / 'reply.wav'
        # Passing stdin prevents text from becoming a command/option. Use a
        # locally installed Chinese voice when appropriate; never download it.
        # Use normal installed voices, never the first (possibly novelty)
        # voice returned by `say -v ?`. Avoid enumerating voices every reply.
        voice = 'Tingting' if re.search(r'[\u3400-\u9fff]', text) else 'Samantha'
        args = ['/usr/bin/say', '-v', voice, '-o', str(source)]
        subprocess.run(args, input=text.encode(), capture_output=True, check=True, timeout=40)
        subprocess.run(['/usr/bin/afconvert', '-f', 'WAVE', '-d', 'LEI16@22050', str(source), str(target)],
                       capture_output=True, check=True, timeout=15)
        data = target.read_bytes()
        return data if len(data) <= 4_000_000 else None
