"""Read-only project routing and bounded, source-backed discussion context."""
import hashlib
import json
import math
from pathlib import Path
import re
import time
import progress_scope

STOP = set('a an the is are was were be been to of on in for with and or my our your me it this that how what which project projects task tasks progress status done doing complete completed work working please can could tell about next remaining still has have do does i you'.split())

SUMMARY_STYLE = (
    "Answer the actual question. Do not turn every conversation into a progress report. "
    "When answerStyle is concise, use one or two clear sentences and put supporting detail in details; balanced may use the normal two or three sentences. "
    "When answerStyle is detailed, keep text short but add a fuller useful explanation in details. "
    "Use preferences.answerLanguage (en/zh) when explicit, otherwise match the question. Follow the friendly/calm/direct temperament without pretending feelings or certainty. "
    "Explicit project instructions and saved constraints take precedence over global style and inferred preferences. "
    "When initiative is asked, answer only the question and omit unsolicited nextStep suggestions. No initiative setting authorizes execution. "
    "planning.summary gives the agreed milestone, completion criterion and separate implemented/verified/accepted counts. A legacy checkmark records implementation only. "
    "planning.return lists changes since the last explicit check; a first visit has no historical baseline. Do not invent one. "
    "Use current milestone scope and recorded dependencies when discussing proposed work; effort and deadlines remain unknown unless explicitly evidenced. "
    "Return text as a natural, plain-language answer: normally 2-3 short sentences, at most 70 English words or 160 Chinese characters. "
    "For progress questions, lead with what works, the important remaining issue and its practical meaning. "
    "For an explicit checklist request, discuss unfinished tasks from overallChecklist, most important first, even during a running request. The UI labels the overall remaining list separately from current-request progress; do not recite completed tasks. "
    "Use each project's progress.scope: request means ONLY the running request's exact AI plan; project means the overall checklist after work stops. "
    "Never substitute overallChecklist counts for a missing current plan or equate a completed turn with a completed project. "
    "If progress.issue is set, explain that current progress is unknown until a plan is recorded. "
    "After work stops, summarize completed and remaining work and recommend the most useful next task using history and the supplied nextPriorities. "
    "Recommendations are suggestions, not recorded priority changes; explain the reason and do not execute them. "
    "For an explicit checklistRequest or recommendationRequest use overallChecklist even during active work; otherwise only for project-scope progress after work stops, return up to three priorities using exact unfinished checklist task IDs, ordered by usefulness, with a brief reason grounded in the available history or dependencies. "
    "Do not recommend checked tasks, invent IDs or return current-plan priorities for a running request. Match nextStep to your first recommendation when appropriate. "
    "For explanations, answer directly using useful examples; for ideas, discuss options and tradeoffs. "
    "For recommendations, make a clear recommendation and explain the practical reason, rather than repeating the activity log. "
    "Use the recent conversation to resolve follow-up words like it, that and next. Ask one focused clarification only when it would materially change the answer. "
    "When your preceding reply asked a question, interpret a short answer (including a spelled-out acronym) in that question's context before asking again. Do not confuse a product or feature choice with a choice of project folder. "
    "Use general knowledge for ordinary questions and distinguish it from verified project facts. Do not claim live web access. "
    "Motchi coordinates connected agents and answers enquiries across available projects. Clear literal tasks are routed by the controller using assigned roles or an explicit recipient. "
    "Only a real delivery receipt proves a task was sent. Never claim a connection, delegation or completed task from a role assignment or account login. "
    "Requests reaching this read-only model have not been dispatched; discuss or clarify them without inventing a send. "
    "Answer the actual question; greetings and ordinary chat need no project report. Match the user's language. "
    "For an overview, prioritize the few projects needing attention instead of listing every event. "
    "Put a short supporting explanation in details. In nextStep, suggest the single most useful concrete action and briefly explain why it helps; prioritize a recorded blocker or unresolved acceptance check over checklist order. "
    "In caveat, state uncertainty that could change the conclusion or next action, such as missing evidence, stale information or an unverified outcome. Keep it plain and specific. "
    "Use empty strings when these fields add nothing. Keep IDs, quotes, history counts and technical implementation out of text. "
    "Do not invent milestones, deadlines, percentages, blockers, successful tests or user acceptance. "
    "A checklist checkmark is recorded completion, not proof of readiness. A suggestion is not an instruction already sent. "
    "Resolve conflicting reports using chronology and scope: a later user-reported failure reopens the affected outcome despite an earlier AI success claim. "
    "Distinguish reported, tested and user-confirmed outcomes without turning the answer into a technical audit. "
    "For work claims, add evidence entries containing the exact supplied projectId, chat, messageId and a verbatim quote from retrieved history. "
    "Use only references supporting this assessment; never fabricate or rewrite quotes. Details may explain the evidence, but must not expose private reasoning. "
    "History coverage is displayed separately. Mention missing/stale data in caveat when it could change the conclusion. "
    "Selected task details may omit other tasks; keep full counts and never call a partial task list exhaustive. "
)

SPOKEN_STYLE = (
    "This is a spoken turn. Across text, nextStep and caveat together, use at most 45 English words or 100 Chinese characters. "
    "Use up to three short sentences: a direct answer in text, the most useful next action with its practical reason in nextStep when helpful, and material uncertainty in caveat when needed. "
    "Do not repeat information across these fields. Preserve a qualification that could change the user's decision even if other detail must be omitted. "
    "Answer stacked questions together and use plain conversational language without headings, lists or markdown. "
    "Keep optional supporting explanation in details, which is not spoken; use at most two evidence references. "
    "The conversation already accepts speech. Never ask the user to choose voice, typing or a button, or repeat input instructions. "
    "Greetings and ordinary explanations need no forced next step or caveat. Do not end with a question unless clarification is necessary. "
)


def spoken_text(answer):
    """Speak the visible assessment and its qualifications, never the evidence log."""
    parts, seen = [], set()
    for key in ('text', 'nextStep', 'caveat', 'freshnessNotice'):
        value = ' '.join(str(answer.get(key) or '').split())
        normalized = value.casefold().rstrip('.。')
        if not value or normalized in seen:
            continue
        seen.add(normalized)
        if not re.search(r'[.!?。！？…][\"\'”’）)]*$', value):
            value += '。' if re.search(r'[\u3400-\u9fff]', value) else '.'
        parts.append(value)
    return ' '.join(parts)


def concise_spoken_answer(answer):
    """Bound the complete generated utterance without trimming qualifications."""
    text = spoken_text(answer)
    chinese = len(re.findall(r'[\u3400-\u9fff]', text))
    words = len(re.findall(r'[^\s\u3400-\u9fff]+', re.sub(r'[。！？，；：、]', ' ', text)))
    # Count mixed-language answers against the same shared allowance. Reject
    # excess output as a whole; clipping could remove the qualifying sentence.
    return len(text) <= 550 and words * 100 + chinese * 45 <= 4500


def discussion_only(text):
    return bool(re.search(r"\b(?:don't|do not|never|what if|suppose|imagine|for example|example of|how (?:do|can|would|should))\b|不要|先不|别再|如果|假如|例如|比如|怎么|如何",text,re.I))


def conversation_intent(text):
    if re.fullmatch(r'\s*(?:do (?:it|that)|go ahead|proceed|就做这个|继续吧)[.!。！\s]*',text,re.I):
        return 'clarify'
    if work_request(text):
        if re.search(r'\bdefer|postpone\b|推迟|暂缓',text,re.I): return 'defer'
        if re.search(r'prioriti[sz]e|priority|优先',text,re.I): return 'priority'
        return 'commitmentDraft'
    if re.search(r'\b(?:maybe|brainstorm|what if|could we|consider|idea)\b|也许|头脑风暴|如果|考虑',text,re.I):
        return 'brainstorm'
    return 'status' if question_kind(text)=='status' else 'discussion'


def return_requested(text):
    return bool(re.search(r'where (?:we|did we) (?:left|leave) off|since (?:my |the )?last (?:visit|check)|catch me up|上次.{0,8}(?:以后|之后|进展)|上次做到哪',text,re.I))


def return_report(project, question):
    plan = project.get('planning', {}); report = plan.get('return', {}); scope = plan.get('summary', {})
    chinese = bool(re.search(r'[\u3400-\u9fff]',question))
    count = report.get('completedCount',len(report.get('completed', []))); remaining = report.get('current', [])
    text = ('这是第一次查看，尚无上次访问的比较基准。' if chinese else 'This is your first recorded check, so there is no earlier visit to compare.') if report.get('firstVisit') else (f'自上次查看以来，有 {count} 项工作完成。' if chinese else f'{count} tasks are now complete since your last check.')
    if remaining:
        text += (' 当前优先事项：' if chinese else ' Next priority: ') + remaining[0]['title'] + ('。' if chinese else '.')
    decision = report.get('nextDecision')
    detail = [('里程碑：' if chinese else 'Milestone: ')+scope.get('name','Overall project')]
    for key,label in [('completed','已完成' if chinese else 'Completed'),('postponed','已推迟' if chinese else 'Postponed')]:
        detail += [label+': '+t['title'] for t in report.get(key, [])]
    if decision: detail.append(('待决定：' if chinese else 'Decision: ')+decision['value'])
    return {'text':text, 'details':'\n'.join(detail), 'nextStep':decision['value'] if decision else '',
            'caveat':('历史记录不完整。' if chinese else 'Some earlier change history is unavailable.') if report.get('historyLimited') else '',
            'answerSource':'recordedReturn', 'evidence':[], 'returnSummary':report}


def new_chat_request(text):
    """An explicit creation request, never an incidental mention of a new chat."""
    clean = re.sub(r'^(?:(?:can you|could you|would you|please)\s+)+', '', str(text).strip(), flags=re.I).rstrip('?？')
    match = re.fullmatch(r"(?:(?:no|okay|ok)[,，! ]+)?(?:please\s+)?(?:open|start|create|use)\s+(?:a\s+)?(?:new|another|separate)\s+(?:(codex|claude|hermes|antigravity)\s+)?(?:chat|conversation)(?:\s+(?:for|to|and)\s+|\s*[:：]\s*)?(.*)", clean, re.I)
    if match:
        return {'client':(match[1] or '').lower(), 'text':match[2].strip(' .!')}
    match = re.fullmatch(r'(?:不[，,]?\s*)?(?:请|帮我)?(?:打开|新建|创建|开)(?:一个|个)?新(?:聊天|对话)(?:[，,：:]\s*(.*))?', clean)
    return {'client':'','text':(match[1] or '').strip()} if match else None


def new_project_request(text):
    """Literal user creation, never quoted instructions or a how-to question."""
    clean = str(text).strip().rstrip('?？!！。').strip()
    prefix = r'(?:(?:can you|could you|would you|please)\s+)*'
    match = re.fullmatch(prefix+r'(?:create|start|make)\s+(?:a\s+)?new\s+project(?:\s+(?:called|named|name|with the name)\s+(.+))?', clean, re.I)
    if not match:
        match = re.fullmatch(r'(?:请|帮我|请帮我)?(?:创建|新建|建立)(?:一个|个)?新?项目(?:[，,\s]*(?:叫|叫做|名为|名称是)\s*(.+))?', clean)
    return {'name':(match[1] or '').strip().strip('"“”')} if match else None


def general_scope_request(text):
    clean = str(text).strip()
    return bool(re.fullmatch(
        r'(?:(?:this is|it is|it\'s|this should be)\s+)?(?:a\s+)?general (?:task|chat|conversation)(?:[,.，].*)?|'
        r'(?:keep|make) (?:this|it) (?:a )?general (?:chat|conversation)|'
        r'(?:this|it) (?:is not|isn\'t|does not belong to) (?:an? |the |any )?(?:existing|current) project.*|'
        r'(?:这是|这个是|这只是)?(?:一个)?(?:普通|通用|一般)(?:聊天|对话|任务)(?:[，,。].*)?|'
        r'(?:回到|切换到)(?:普通|通用|一般)(?:聊天|对话)', clean, re.I))


def work_addition(text):
    return bool(re.search(r'^(?:also\b|and\b|please also\b|add\b|include\b)|\b(?:ongoing|current|this) (?:task|chat)|另外|还有|加到|正在', str(text), re.I))


def local_ui_request(text):
    """Literal local navigation only; questions, quotes and agent tasks stay discussion."""
    from hub_routing import command_text
    value=command_text(str(text)).strip().rstrip('。.!！').strip()
    prefix=r'(?:(?:please|can you|could you)\s+)*'
    chinese=r'(?:请|请你|帮我|请帮我|麻烦你|现在|先)*'
    hub=r'(?:motchi|mochi)\s*(?:hub|hud)|默契盒|莫奇盒|默契\s*(?:hub|hud)|莫奇\s*(?:hub|hud)'
    match=re.fullmatch(prefix+r'(?:open|show|launch)\s+(?:the\s+)?('+hub+r')(?:\s+(settings|agents|roles|display|workbench))?',value,re.I)
    if not match:
        match=re.fullmatch(chinese+r'(?:打开|开启|显示|调出)\s*('+hub+r')(?:的)?\s*(设置|代理|角色|外观|工作台)?(?:一下)?',value,re.I)
    if not match:return None
    return {'settings':'hud-general','设置':'hud-general','agents':'agents','roles':'agents',
            '代理':'agents','角色':'agents','display':'hud-display','外观':'hud-display',
            'workbench':'workbench','工作台':'workbench'}.get((match.group(2) or '').lower(),'hud-general')


def work_request(text):
    """Recognize the user's literal task, without executing or granting permissions.

    Deliberately conservative: ideas, quotes, negatives and how-to questions
    remain discussion. The editable proposal always needs explicit submission.
    """
    text = str(text).strip()
    if not text or len(text)>3000:return None
    # A proposal is inert, but speculative/quoted/rejected ideas should not
    # clutter the conversation with an apparent commitment either.
    if discussion_only(text):return None
    if new_chat_request(text):return text
    candidate=re.sub(r'"[^"\n]*"|“[^”\n]*”|「[^」\n]*」|‘[^’\n]*’', '', text)
    from hub_routing import command_text, explicit_agents
    candidate=command_text(candidate)
    # A literal recipient envelope is itself a request to delegate. Unknown
    # agents remain explicit, so routing cannot substitute the assigned coder.
    envelope=re.match(r'^\s*(?:(?:please\s+)?(?:ask|tell|have|let|use)\s+|'
        r'(?:请|请你|请帮我|帮我|麻烦你|帮忙)*\s*(?:让|叫|交给|派给|分配给|发给|发送给|传给|转给|委派给|给|把))',candidate,re.I)
    if envelope and explicit_agents(candidate):return text
    # Preserve the original text for routing; inspect only its literal imperative
    # after an explicit recipient prefix. An unknown recipient stays unavailable.
    candidate=re.sub(r'^\s*(?:(?:ask|tell|have)\s+[a-z0-9][a-z0-9_.-]{0,63}\s+to\s+|[a-z0-9][a-z0-9_.-]{0,63}\s*[,，:]\s*)','',candidate,flags=re.I)
    english = (r"(?:^|[.!?;]\s*|\balso\s+|\band\s+)"
        r"(?:(?:please|can you|could you|help me|I want you to|I'd like you to|let's|lets|we need to)\s+)*"
        r"(?:add|include|implement|fix|change|make|update|build|create|remove|replace|refactor|prioritize|defer|research|investigate|review|write|test|run|execute|delegate|assign)\s+\S")
    chinese = r"(?:^|[。！？；]|另外|还有|并且)\s*(?:请|帮我|麻烦你|我想让你|现在|先)*(?:添加|新增|增加|实现|修复|修改|更新|创建|删除|替换|调整|优先处理|推迟|运行|执行|测试|审查|评审|研究|调研|编写|撰写|设计|规划|跑(?:一下|一个|个)?测试|把.{1,60}(?:改成|改为|换成))\s*\S*"
    return text if re.search(english,candidate,re.I) or re.search(chinese,candidate) else None


def project_inventory(text):
    text = str(text).strip().rstrip('?.!。？！').strip()
    # Do not turn status/work requests into a catalogue query.
    if re.search(r'任务|进度|完成|修复|添加|删除|\b(?:tasks?|progress|finished|add|remove|fix)\b', text, re.I): return False
    return bool(re.fullmatch(
        r'(?:(?:我们|我|目前|现在|当前|手头|的|正在做|正在进行)\s*)*项目(?:还有|都|还|有)*(?:哪些|哪几个|什么)|'
        r'(?:我们|我|目前|现在|当前|手头|的)*(?:有|还|都)*(?:哪些|哪几个)项目|'
        r'(?:列出|看看|查看|显示)(?:我们|我的|我们的|所有|全部|目前|现在|的)*项目|'
        r'(?:what|which) projects (?:do (?:we|i) (?:currently )?have|are (?:we|you) (?:currently )?(?:tracking|working on))|'
        r'(?:list|show|name)(?: me)? (?:all |my |our |the |current )*projects', text, re.I))


def inventory_answer(projects, question):
    chinese = bool(re.search(r'[\u3400-\u9fff]', question))
    names = [str(p['name']) for p in projects]
    if names:
        text = (f'我目前能看到 {len(names)} 个本地项目：' if chinese else f'I can see {len(names)} local projects: ') + ('、' if chinese else ', ').join(names) + ('。' if chinese else '.')
    else:
        text = '我暂时没有发现本地项目。请先在 Codex 中打开一个项目。' if chinese else 'I have not found local projects yet. Open a project in Codex first.'
    return {'scope':'overview','text':text,'details':'','nextStep':'','caveat':'',
            'evidence':[],'sources':[],'answerSource':'localCatalog',
            'projects':[{'id':p['id'],'name':p['name']} for p in projects],
            'routeReason':'Listed the current local project catalog without requiring AI inference.'}


def provider_notice(code, chinese):
    messages = {
        'authentication': ('我的 AI 连接缺少有效的登录凭据，暂时不能生成回答。请检查 Motchi 使用的 Codex 登录或 API 密钥配置。', 'My AI connection is missing valid credentials. Check the Codex sign-in or API key configuration used by Motchi.'),
        'rate_limit': ('我的 AI 服务暂时达到用量限制。请稍后再试；本地项目列表仍可查看。', 'My AI service has reached a usage limit. Try again later; the local project list is still available.'),
        'timeout': ('我的 AI 服务这次没有及时回答。请稍后再试；本地项目列表仍可查看。', 'My AI service did not answer in time. Try again shortly; the local project list is still available.'),
        'connection': ('我暂时连接不上 AI 服务。请检查网络后再试；本地项目列表仍可查看。', 'I cannot reach my AI service right now. Check the connection and try again; the local project list is still available.'),
        'configuration': ('我的 AI 模型配置暂时不可用。请检查 Codex 的模型设置。', 'My configured AI model is unavailable. Check the model settings in Codex.'),
        'unavailable': ('我的 AI 服务暂时无法回答。请稍后再试；本地项目列表仍可查看。', 'My AI service cannot answer right now. Try again shortly; the local project list is still available.'),
        'invalid_response': ('我收到的回答未通过核实，暂时不能可靠地答复你。请换个说法再试。', 'The answer I received could not be verified. Please rephrase and try again.')}
    return messages.get(code, messages['unavailable'])[0 if chinese else 1]


def checklist_requested(text):
    return bool(re.search(r'check\s?list|to[ -]?do list|清单|清單|待办|待辦',str(text),re.I))

def recommendation_requested(text):
    # ASR often inserts a comma into “我们还有，能做什么”. Ignore sentence
    # punctuation for intent only; preserve the original question and evidence.
    clean = re.sub(r'[,，、。?？!！]', ' ', str(text))
    return bool(re.search(r'\bwhat (?:else (?:can|could|should) we (?:do|work on)|(?:can|could|should) we (?:do|work on)(?: next| now)?)\b|\b(?:recommend|prioriti[sz]e|next steps?)\b|(?:还|還).*?(?:能|可以).*?(?:做什么|做什麼)|接下来.*?(?:做|建议)|下一步|优先|建議|建议', clean, re.I))


def priority_candidates(context, project_ids):
    overall = context.get('checklistRequest') or context.get('recommendationRequest')
    return {(p['id'], str(t['id'])): t for p in context['projects'] if p['id'] in project_ids
            and (overall or p.get('progress', p.get('checklist', {})).get('scope') == 'project')
            for t in progress_scope.unfinished((p.get('overallChecklist', {}) if overall else p['checklist']).get('tasks', []))}

def task_eta_requested(text):
    return bool(re.search(
        r'\b(?:eta|how long (?:is left|until (?:it|this|the task)\b)|'
        r'when will .{0,60}\b(?:finish|be (?:done|complete)))\b|'
        r'还[要需剩]多久|還[要需剩]多久|多久(?:能|会|會)?(?:完成|结束|結束)', text, re.I))


def question_kind(text):
    if return_requested(text):return 'status'
    if work_request(text):return 'work'
    if recommendation_requested(text):return 'recommendation'
    if re.search(r"what can you (?:do|help)|how can you help|your capabilities|你(?:能|可以)(?:做|帮)|你有什么功能",text,re.I):return 'capabilities'
    if re.match(r'\s*(?:what is an?\s|define\s|什么是)',text,re.I):return 'explanation'
    if task_eta_requested(text):return 'status'
    if re.search(r"\b(progress(?:ing)?|status|finished|remaining|blocker|checklist|what.{0,20}(?:done|left|attention|next)|how.{0,25}(?:doing|going))\b|进度|進度|进展|進展|完成了|剩余|还剩|还有什么|下一步|清单",text,re.I):return 'status'
    if re.search(r"\b(explain|what is|what are|how (?:does|do))\b|解释|是什么|什么是|原理",text,re.I):return 'explanation'
    return 'discussion'


def recorded_status_requested(text):
    """Only factual status requests bypass the reasoning provider."""
    return question_kind(text) == 'status' and not re.search(
        r'\b(why|explain|recommend|should|could|would|risk|compare|trade.?offs?|analyse|analyze|since|changed|yesterday|today|how (?:can|do|does|to))\b'
        r'|为什么|为何|怎么(?!样)|如何(?![?？。!！\s]*$)|分析|建议|风险|比较|能否|应该|昨天|今天|变化|这周', text, re.I)


def recorded_report(context, question):
    language = context.get('preferences', {}).get('answerLanguage', 'auto')
    chinese = language == 'zh' or language != 'en' and bool(re.search(r'[\u3400-\u9fff]', question))
    summaries, next_steps, details = [], [], []
    for p in context['projects']:
        milestone = p.get('planning', {}).get('summary')
        if milestone:
            details.append(('里程碑：' if chinese else 'Milestone: ')+milestone['name']+
                           f" · {milestone['completed']}/{milestone['total']} · "+
                           ('完成标准：' if chinese else 'Completion criterion: ')+milestone['requiredStage'])
            details.append(('证据阶段：' if chinese else 'Evidence stages: ')+', '.join(f'{k}: {v}' for k,v in milestone['stages'].items()))
            if milestone['scopeHistory']: details.append(milestone['scopeHistory'][0]['reason'])
        c = p['overallChecklist'] if context.get('checklistRequest') else p['progress']
        tasks = (p['overallChecklist'] if context.get('checklistRequest') else p['checklist']).get('tasks', [])
        label = ('当前请求' if c.get('scope') == 'request' else '项目清单') if chinese else ('current request' if c.get('scope') == 'request' else 'project checklist')
        known = bool(c.get('total')) and not c.get('issue')
        if known:
            done, total = c['completed'], c['total']
            if context.get('checklistRequest'):
                text = f'项目总清单还有 {total-done} 项未完成，已按记录的优先级列出。' if chinese else f'{total-done} unfinished tasks in the overall project checklist, ordered by recorded priority.'
            else:
                text = f'{label}已完成 {done}/{total} 项。' if chinese else f'{done} of {total} {label} tasks checked.'
                if done == total: text += ' 这些是已记录的完成状态，不代表所有验收已通过。' if chinese else ' These are recorded completions; release acceptance may still be open.'
            remaining = progress_scope.unfinished(tasks)
            if remaining:
                titles = '、'.join(t['title'] for t in remaining[:2]) if chinese else '; '.join(t['title'] for t in remaining[:2])
                next_steps.append(('接下来：' if chinese else 'Next: ') + titles)
            finished = [t['title'] for t in tasks if t.get('done')][:3]
            if finished:
                details.append(('已完成：' if chinese else 'Recorded complete: ') + '; '.join(finished))
                if re.search(r'what.{0,24}(?:finished|done)|完成了什么|做完了什么', question, re.I):
                    text += (' 已完成：' if chinese else ' Recorded complete: ') + '; '.join(finished[:2])
        else:
            text = ('当前请求还没有可核实的完整计划，我暂时不能计算进度。' if chinese else 'I don’t have a verified complete plan for this request yet, so its progress is unknown.') if c.get('scope') == 'request' else ('还没有可用的项目清单，进度未知。' if chinese else 'There is no usable project checklist yet; progress is unknown.')
        attention = any(a.get('approvals') or a.get('questions') for a in p.get('activity', []))
        if attention: text += (' 这个项目有等待你处理的问题或权限请求。' if chinese else ' This project has a question or permission request waiting for you.')
        summaries.append(p['name'] + ('：' if chinese else ': ') + text)
    shown = 1 if context.get('voiceTurn') else 3
    text = '\n'.join(summaries[:shown])
    if len(summaries) > shown: text += (f' 其余 {len(summaries)-shown} 个项目见进度卡。' if chinese else f' See the cards for {len(summaries)-shown} more projects.')
    return {'text': text, 'nextStep': '\n'.join(next_steps[:shown]), 'details': '\n'.join(details[:12]),
            'caveat': '', 'evidence': [], 'answerSource': 'recorded-progress'}


def progress_cards(projects):
    """Visual facts from recorded state, never percentages written by the LLM."""
    cards = []
    seen = set()
    for project in projects:
        if not project.get('id') or project['id'] in seen: continue
        seen.add(project['id'])
        progress = project.get('progress', project.get('checklist', {}))
        total, completed = progress.get('total'), progress.get('completed')
        known = (not progress.get('issue') and type(total) is int and total > 0 and
                 type(completed) is int and 0 <= completed <= total)
        activity = project.get('activity', project.get('items', []))
        needs_input = any(i.get('questions') or i.get('approvals') or
                          i.get('state', i.get('status')) in ('waitingOnApproval', 'waitingOnInput') for i in activity)
        failed = any(i.get('state', i.get('status')) in ('error', 'failed') for i in activity)
        review = project.get('review', {})
        cards.append({'projectId': project['id'], 'name': project['name'],
                      'completed': completed if known else None, 'total': total if known else None,
                      'percent': int(completed / total * 100 + .5) if known else None,
                      'source': 'plan' if progress.get('source') == 'plan' else 'checklist',
                      'status': 'input' if needs_input else 'error' if failed else
                                'complete' if known and completed == total else 'active' if any(
                                    i.get('state', i.get('status')) == 'active' for i in activity) else 'idle',
                      'reviewPending': bool(review.get('syncing') or review.get('coverage', {}).get('pending')),
                      'recordedAt': time.time(),
                      **project.get('progressVisual', progress_scope.card_fields(progress))})
    return cards


def work_proposal(text, project=None, selection=None, model_intent=None):
    if conversation_intent(text) in ('clarify', 'brainstorm'):
        return None
    instruction=work_request(text)
    if instruction is None:return None
    item=next((i for i in project['items'] if i['id']==selection),None) if project else None
    return {'text':instruction,'projectId':project['id'] if project else None,
            'selection':item['id'] if item else None,'requiresSend':True,
            'canSend':bool(item and item.get('managedCodex'))}


def answer_schema():
    fields = {key: {'type': 'string'} for key in ('text', 'details', 'nextStep', 'caveat')}
    fields.update(scope={'type': 'string', 'enum': ['project', 'overview', 'general']},
                  intent={'type':'string','enum':['answer','brainstorm','recommend','draftWork','clarify','dismiss']},
                  projectId={'type': ['string', 'null']},
                  priorities={'type':'array','items':{'type':'object',
                      'properties':{key:{'type':'string'} for key in ('projectId','taskId','reason')},
                      'required':['projectId','taskId','reason'],'additionalProperties':False}},
                  evidence={'type': 'array', 'items': {'type': 'object',
                      'properties': {key: {'type': 'string'} for key in ('projectId', 'chat', 'messageId', 'quote')},
                      'required': ['projectId', 'chat', 'messageId', 'quote'], 'additionalProperties': False}})
    return {'type': 'object', 'properties': fields, 'required': list(fields), 'additionalProperties': False}


def presentation(raw, context, project_ids, question=''):
    """Validate displayed references against the exact retrieved project snippets.

    This verifies reference integrity, not the model's interpretation. Invalid or
    oversized output falls back to known counts instead of displaying its claims.
    """
    validation_stage = 'format'
    try:
        answer = json.loads(raw)
        if not isinstance(answer, dict): raise ValueError()
        clean = {}
        text_limit = 900 if context.get('voiceTurn') else 16000
        for field, limit in (('text', text_limit), ('details', 4000), ('nextStep', 500), ('caveat', 700)):
            value = answer.get(field, '')
            if not isinstance(value, str) or len(value) > limit: raise ValueError()
            clean[field] = value.strip()
        if not clean['text']: raise ValueError()
        validation_stage = 'spoken_length'
        if context.get('voiceTurn') and not concise_spoken_answer(clean): raise ValueError()
        validation_stage = 'evidence'
        evidence = answer.get('evidence', [])
        if not isinstance(evidence, list) or len(evidence) > 8: raise ValueError()
        messages = {(p['id'], m.get('chat') or m.get('conversation') or '', m['id']): m
                    for p in context['projects'] if p['id'] in project_ids
                    for m in (p.get('history') or {}).get('messages', ())}
        for project in context['projects']:
            if project['id'] not in project_ids: continue
            memory = project.get('projectMemory', {})
            for row in [*memory.get('profile', {}).values(), *memory.get('decisions', []), *memory.get('ideas', [])]:
                source = row.get('evidence') or {}
                if source.get('chat'):
                    messages[(project['id'], source['chat'], 'memory:' + row['id'])] = {
                        'text': row['value'], 'role': 'user' if row.get('manualOverride') else 'memory', 'at': row['at']}
        clean['evidence'] = []
        for ref in evidence:
            if not isinstance(ref, dict): raise ValueError()
            key = tuple(ref.get(k) for k in ('projectId', 'chat', 'messageId'))
            quote = ref.get('quote')
            if (not all(isinstance(k, str) for k in key) or key not in messages or
                    not isinstance(quote, str) or not 4 <= len(quote) <= 1000 or quote not in messages[key]['text']):
                raise ValueError()
            clean['evidence'].append({**{k: ref[k] for k in ('projectId', 'chat', 'messageId')},
                                      'quote': quote, 'role': messages[key]['role'], 'at': messages[key]['at']})
        validation_stage = 'priorities'
        suggestions = answer.get('priorities', [])
        if not isinstance(suggestions, list) or len(suggestions)>9: raise ValueError()
        candidates = priority_candidates(context, project_ids)
        clean['priorities'] = []; seen = set(); counts = {}
        for suggestion in suggestions:
            if not isinstance(suggestion, dict): raise ValueError()
            key=(suggestion.get('projectId'), suggestion.get('taskId'))
            reason=suggestion.get('reason')
            if key not in candidates or key in seen or not isinstance(reason,str) or not 1<=len(reason.strip())<=300: raise ValueError()
            counts[key[0]]=counts.get(key[0],0)+1
            if counts[key[0]]>3: raise ValueError()
            seen.add(key)
            clean['priorities'].append({'projectId':key[0],'id':key[1],'title':candidates[key]['title'],
                                        'reason':reason.strip(),'suggested':True,'basis':'ai'})
        if answer.get('intent') == 'dismiss':
            # Only direct conversational endings can close the popup. This is not
            # an approval, a task-completion update or an execution instruction.
            blocked = re.search(r'["“”「」]|\b(?:translate|quote|means?|said|says|task|project|implement|finish|complete|never|if|suppose|why)\b|\b(?:don[’\x27]t|do not|not yet|how (?:do|can|to))\b|翻译|意思|项目|任务|实现|完成|不要|别|不想|如果|假如|怎么|如何', question, re.I)
            if len(question) <= 180 and not blocked and not evidence and not suggestions:
                clean['dismissed'] = True
        return clean
    except (ValueError, TypeError, KeyError):
        chinese = bool(re.search(r'[\u3400-\u9fff]', question))
        projects = [p for p in context['projects'] if p['id'] in project_ids]
        counts = []
        shown = 1 if context.get('voiceTurn') else 3
        for p in projects[:shown]:
            c = p.get('overallChecklist', {}) if context.get('checklistRequest') else p.get('progress', p['checklist'])
            if context.get('checklistRequest') and c.get('total'):
                remaining = c['total'] - c['completed']
                counts.append(p['name'] + (f'：项目总清单还有 {remaining} 项未完成，已列出待办事项。' if chinese else f': {remaining} unfinished tasks in the overall project checklist, listed below.'))
                continue
            counts.append(p['name'] + ('：' if chinese else ': ') + (
                (f"{'当前请求计划' if c.get('scope')=='request' else '项目清单'}已勾选 {c['completed']}/{c['total']} 项" if chinese else f"{c['completed']} of {c['total']} {c.get('scopeLabel', 'checklist').lower()} tasks checked")
                if c.get('total') else ('进度未知' if chinese else 'progress unknown')))
        text = ('；' if chinese else '; ').join(counts) if question_kind(question)=='status' or not question else ''
        failure = context.get('providerFailure', 'invalid_response')
        if text and len(projects) > shown: text += (f'；另有 {len(projects)-shown} 个项目' if chinese else f'; plus {len(projects)-shown} other projects')
        if not text: text = provider_notice(failure, chinese)
        caveat = ('实时总结暂不可用。这些是记录的清单数量，不能确认项目已可交付。' if chinese else
                  'The live summary is unavailable. Recorded checklist counts do not confirm readiness.') if projects and question_kind(question)=='status' else (
                  '回答服务暂不可用，或返回的内容未通过核实。' if chinese else 'The answer service is unavailable or its response could not be verified.')
        next_step = ('请再问一次，以获取当前评估。' if chinese else 'Ask again for a current assessment.') if projects and question_kind(question)=='status' else (
                    '请再试着问一次。' if chinese else 'Try your question again.')
        return {'text': text, 'details': '', 'nextStep': next_step, 'evidence': [], 'summaryUnavailable': True, 'providerIssue': failure, 'validationIssue': validation_stage if failure == 'invalid_response' else None, 'caveat': caveat}

def terms(text):
    text = str(text).casefold().replace('’', "'")
    words = {w for w in re.findall(r'[a-z0-9][a-z0-9_-]{1,}', text) if w not in STOP}
    for run in re.findall(r'[\u3400-\u9fff]+', text):
        words.update(run[i:i+2] for i in range(len(run)-1))
    return words


def identity(cwd):
    return hashlib.sha256(str(Path(cwd).resolve()).encode()).hexdigest()[:24]


def checklist_context(progress, question, budget=10000):
    """Keep full counts; bound answer context to relevant/recent task details.

    This never changes the actual checklist or its history-review coverage.
    Omitted details remain visible in the project UI and explicitly disclosed.
    """
    compact = {k:v for k,v in progress.items() if k!='tasks'}
    tasks = progress.get('tasks',[])
    query = terms(question)
    def rank(task):
        overlap = len(query & terms(str(task.get('title') or '')+' '+str(task.get('acceptance') or '')))
        evidence = task.get('evidence')
        at = evidence.get('at',task.get('addedAt',0)) if isinstance(evidence,dict) else task.get('addedAt',0)
        return (overlap, not task.get('done'), at if isinstance(at,(int,float)) else 0)
    selected=[];used=0
    for task in sorted(tasks,key=rank,reverse=True):
        row={k:task[k] for k in ('id','title','done','acceptance','manualOverride') if k in task}
        size=len(json.dumps(row,ensure_ascii=False))
        if size>budget-used:continue
        selected.append(row);used+=size
        if len(selected)>=64:break
    compact.update(tasks=selected,omittedTasks=len(tasks)-len(selected),
                   taskDetailScope='Selected relevant, unfinished and recent task details; totals include the complete checklist.')
    return compact


def grouped(items):
    groups = {}
    for item in items:
        cwd = str(Path(item['cwd']).resolve())
        p = groups.setdefault(cwd, {'id': identity(cwd), 'cwd': cwd, 'name': item.get('progress',{}).get('name') or Path(cwd).name, 'items': []})
        p['items'].append(item)
    for p in groups.values():
        if p['name'] == 'My project': p['name'] = Path(p['cwd']).name
        p['aliases'] = list(dict.fromkeys([p['name'], Path(p['cwd']).name, re.split(r'[—–:]',p['name'])[0].strip()] + [i['title'] for i in p['items']]))
        primary = next((i for i in p['items'] if progress_scope.running(i)),p['items'][0])
        p['selection'] = primary['id']
        p['overallProgress'] = primary.get('overallProgress',primary.get('progress',{}))
        p['progress'] = progress_scope.for_project(p['items'], p['overallProgress'])
        p['topic'] = ' '.join([t['title'] for t in p['overallProgress'].get('tasks',[])] + [n for i in p['items'] for n in i.get('activity',{}).get('notes',[])])
    return list(groups.values())


def named(text, projects):
    query = text.casefold().replace('’', "'")
    matches = []
    for p in projects:
        for alias in [p['name']] + p.get('aliases',[]):
            alias = alias.strip().casefold()
            if len(alias)<3 and not re.search(r'[\u3400-\u9fff]',alias):continue
            if alias in ('help','general','task','tasks','test','project','chat') and not re.search(
                    r'(?:project\s+|["“])'+re.escape(alias)+r'(?![a-z])',query):continue
            pattern = re.escape(alias)
            if re.search(r'[a-z0-9]',alias):pattern = r'(?<![a-z0-9])'+pattern+r"(?:['’]s)?(?![a-z0-9])"
            if re.search(pattern,query):matches.append(p);break
    return matches


def recent_conversation(messages, limit=24, budget=16000):
    """Replay complete recent messages after provider rotation, with a firm bound."""
    kept, used = [], 0
    for message in reversed(messages[-limit:]):
        size = len(message.get('text', ''))
        if used + size > budget: break
        kept.append(message); used += size
    return list(reversed(kept))


def short_followup(text):
    text = str(text).strip()
    return (len(text) <= 120 and len(text.split()) <= 16 and not work_request(text)
            and not re.search(r'\b(?:(?:new|another) (?:topic|idea|question)|switch to|instead|forget that|cancel)\b|换个话题|新想法|取消|算了', text, re.I)
            and not re.match(r'^(?:hi|hello|hey)\b|^你好', text, re.I)
            and (not re.search(r'^(?:how|what|why|explain)\b|进度|项目', text, re.I)
                 or bool(re.search(r'\b(?:it|this|that|those|them|more|about)\b|这个|那个|详细|继续', text, re.I))
                 or bool(re.fullmatch(r'(?:why|can you explain|为什么)[?？.!。！\s]*', text, re.I))))


def resolve_project_choice(text, choices):
    clean = str(text).strip().rstrip('.!?。？！').strip()
    ordinal = re.fullmatch(r'(?:(?:the|number|option|project)\s+)?(first|second|third|fourth|one|two|three|four|[1-9]|第?[一二三四五六七八九])(?:\s+one|个|项)?', clean, re.I)
    if ordinal:
        word = ordinal[1].lower().lstrip('第')
        words = {'first':1,'one':1,'second':2,'two':2,'third':3,'three':3,'fourth':4,'four':4,
                 **{c:n for n,c in enumerate('一二三四五六七八九', 1)}}
        number = int(word) if word.isdigit() else words.get(word, 0)
        return choices[number-1] if 0 < number <= len(choices) else None
    exact = [p for p in choices if clean.casefold() in (p['id'].casefold(), p['name'].casefold())]
    matches = exact or named(clean, choices)
    return matches[0] if len(matches) == 1 else None


def route(text, projects, selected=None, continuing=None, open_scope=False):
    # Addressing the companion does not itself name the Motchi software project.
    text=re.sub(r'^\s*(?:(?:hey|hi|hello|你好|您好|嘿|嗨)[\s,，!！]*(?:motchi|mochi|莫奇|摩奇|莫琪|莫起)|(?:motchi|mochi|莫奇|摩奇)[,，:：])\s*[,，!！:：]?\s*','',text,flags=re.I)
    if not text.strip(' .!?。？！'):
        return {'scope':'general','projects':[],'reason':'You greeted Motchi without naming a project question.'}
    if question_kind(text)=='capabilities':
        return {'scope':'general','projects':[],'reason':'You asked how Motchi can help, not for a status report.'}
    matches = named(text,projects)
    macro = bool(re.search(r'\b(all (?:my |our )?projects|across (?:my |our )?projects|big picture|macro)\b|所有项目|全部项目|各个项目|跨项目|全局',text,re.I))
    if macro or (len(matches)>1 and re.search(r'\band\b|和|与',text,re.I)):
        return {'scope':'overview','projects':matches if len(matches)>1 else projects,'reason':'You asked for a view across projects.'}
    # A bare answer to Motchi's question may itself be a product/project name.
    # Explicit project questions and switches still route normally below.
    if continuing and continuing.get('awaitingAnswer') and short_followup(text) and not re.search(r'^(?:how|what|why|explain)\b|\bprojects?\b|项目', text, re.I):
        scoped = [p for p in projects if p['id'] in continuing.get('projects', [])]
        scope = continuing.get('scope')
        if scope == 'general' or (scope == 'project' and len(scoped)==1) or (scope == 'overview' and scoped):
            return {'scope':scope,'projects':scoped,'reason':'Interpreted your reply in the preceding question’s context.'}
    if len(matches)>1:return {'scope':'choice','projects':matches,'reason':'The project name matches more than one project.'}
    if len(matches)==1:return {'scope':'project','projects':matches,'reason':'Matched the project named in your question.'}
    if continuing and short_followup(text):
        scoped = [p for p in projects if p['id'] in continuing.get('projects', [])]
        scope = continuing.get('scope')
        if scope == 'general' or (scope == 'project' and len(scoped) == 1) or (scope == 'overview' and scoped):
            return {'scope':scope,'projects':scoped,'reason':'Continued the preceding conversation in this chat.'}
    if work_request(text):
        current=next((p for p in projects if p['id']==selected),None)
        if open_scope and not current and not re.search(r'\b(?:this|that|current|existing) (?:project|repo|repository|codebase)\b|这个项目|当前项目|现有项目', text, re.I):
            return {'scope':'general','projects':[],'reason':'A new general task has no existing project destination.'}
        return {'scope':'project' if current else 'choice','projects':[current] if current else projects,
                'reason':'Prepare an editable work draft for the selected project; nothing is sent yet.'}
    # An open project's progress follow-up stays there. Topic overlap from an
    # ASR misspelling must not replace an explicit UI selection with a choice.
    if selected:
        current=next((p for p in projects if p['id']==selected),None)
        if current and (return_requested(text) or task_eta_requested(text) or re.search(r'\b(it|this|that|our|we|architecture|implementation|decision|tradeoffs?|remain(?:s|ing)?|left|progress(?:ing)?|status|finished|attention|next|blocker|task|checklist)\b|进度|剩|任务|完成|这个|下一步|我们|架构|设计方案|为什么选',text,re.I) or
                        re.fullmatch(r'\s*(?:why|tell me more|can you explain|为什么|详细说说|再解释一下)[?？.!。！\s]*',text,re.I)):
            return {'scope':'project','projects':[current],'reason':'Continued the selected project discussion.'}
    # General how/what explanations are not project requests just because their
    # vocabulary also occurs in several checklists. Named/contextual projects
    # have already been resolved above.
    if question_kind(text) == 'explanation':
        return {'scope':'general','projects':[],'reason':'General explanation without an explicit project reference.'}
    if recommendation_requested(text) and projects:
        return {'scope':'overview','projects':projects,'reason':'Next-work suggestions across the available projects; no project was selected.'}
    # Search task topics by distinctive terms; two meaningful terms and a clear
    # margin are required. Similar topics must produce a choice, not a guess.
    query = terms(text)
    documents = [(p,terms(p.get('topic',''))) for p in projects]
    scores=[]
    for p,words in documents:
        overlap=query & words
        score=sum(math.log(1+len(projects)/(1+sum(w in d for _,d in documents))) for w in overlap)
        if len(overlap)>=2:scores.append((score,p))
    scores.sort(key=lambda row:row[0],reverse=True)
    if scores:
        if len(scores)==1 or scores[0][0]>scores[1][0]*1.4:
            return {'scope':'project','projects':[scores[0][1]],'reason':'Matched distinctive checklist topics in your question.'}
        return {'scope':'choice','projects':[p for score,p in scores if score>=scores[0][0]/1.4],'reason':'Several projects cover this topic.'}
    if (projects and task_eta_requested(text)) or re.search(r'\b(progress(?:ing)?|status|attention|finished|remaining|projects|blockers?|checklist)\b|项目|进度|清单|完成|剩余',text,re.I):
        return {'scope':'overview','projects':projects,'reason':'Reviewed all projects because no single project was named.'}
    return {'scope':'general','projects':[],'reason':'General conversation; no project change requested.'}


def context_for(queue, project, question, budget=14000, chat=None):
    """Retrieve recent updates, relevant older evidence and initial requirements.

    Project identity is part of every SQL query. The total and selection counts
    disclose the boundary; retrieval never claims exhaustive history analysis.
    """
    cwd=str(Path(project['cwd']).resolve())
    where='project=?'+(' AND chat=?' if chat else '')
    params=(cwd,chat) if chat else (cwd,)
    with queue.lock:
        total=queue.db.execute('SELECT COUNT(*) FROM messages WHERE '+where,params).fetchone()[0]
        rows=queue.db.execute('SELECT seq,chat,id,role,text,at FROM messages WHERE '+where+' ORDER BY at DESC,seq DESC LIMIT 600',params).fetchall()
        initial=queue.db.execute("SELECT seq,chat,id,role,text,at FROM messages WHERE "+where+" AND role='user' ORDER BY at,seq LIMIT 3",params).fetchall()
    query=terms(question)
    relevant=sorted((r for r in rows if query & terms(r[4])),key=lambda r:(len(query & terms(r[4])),r[5],r[0]),reverse=True)[:8] if query else []
    candidates=rows[:3]+relevant+initial+rows[3:8]
    section_budget=max(250,min(2500,budget//max(1,min(len(candidates),14))))
    selected=[];seen=set();used=0
    for seq,chat,key,role,text,at in candidates:
        if key in seen or used>=budget:continue
        seen.add(key);snippet=text[:min(section_budget,budget-used)];used+=len(snippet)
        selected.append({'id':key,'chat':chat,'role':role,'text':snippet,'at':at,'truncated':len(snippet)<len(text),'seq':seq})
    selected.sort(key=lambda r:(r['at'],r['seq']))
    return {'messages':selected,'availableSections':total,'selectedSections':len(selected),
            'searchedRecentSections':len(rows),'complete':len(selected)==total and not any(r['truncated'] for r in selected),
            'scope':'Selected relevant and recent visible history; unavailable logs and omitted sections were not analyzed.'}
