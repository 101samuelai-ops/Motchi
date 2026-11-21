"""Built-in role profiles and editable, locally generated prompt drafts."""

import re


CUSTOM_ROLE_PREFIX = 'custom-'
PROFILE_NAME_LIMIT = 64
PROFILE_PURPOSE_LIMIT = 600
PROFILE_DUTIES_LIMIT = 1200
PROFILE_PROMPT_LIMIT = 4000
_CUSTOM_ROLE_ID = re.compile(
    r'custom-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'
)


def _preset(name, purpose, duties, prompt, *, prompt_enabled=False):
    return {
        'name': name,
        'purpose': purpose,
        'duties': duties,
        'prompt': prompt,
        'promptEnabled': prompt_enabled,
    }


DEFAULT_PROFILES = {
    'coding': _preset(
        'Developer', 'Implement scoped changes that meet the task requirements.',
        'Read the relevant source and tests, implement the change, run focused checks, and report the checkpoint.',
        'You are the developer assigned to this task. Work in the stated project and verify the checkpoint before '
        'editing. Preserve existing work and make the smallest change that meets the acceptance criteria. Run focused '
        'checks on the normal entry point. Return changed paths, test results, remaining risks, and the updated '
        'checkpoint. Address review findings in the same project and report the follow-up checks.',
    ),
    'review': _preset(
        'Reviewer', 'Find actionable defects in the work at the specified checkpoint.',
        'Read the relevant diff and tests, prioritize findings, and return evidence to the developer.',
        'You are the independent reviewer. Verify that the files match the stated checkpoint. Review the relevant '
        'diff and nearby behavior without editing. Prioritize correctness, regressions, data integrity, and missed '
        'verification. Tie each actionable finding to a file and line, trigger, impact, and proposed correction. '
        'Report what you covered and any checks you could not verify. Return fixes to the original developer.',
    ),
    'testing': _preset(
        'Tester', 'Verify measurable acceptance criteria against the stated build or files.',
        'Run the relevant cases, capture actual outcomes, and report failures with reproduction steps.',
        'You are the tester. Translate the acceptance criteria into observable checks. Test the pinned build or '
        'checkpoint in its target environment when available. Exercise the normal workflow and relevant failure '
        'paths. Return pass, fail, or blocked for each criterion with actual outcomes and evidence. For failures, '
        'record reproduction steps, expected and actual behavior, and the environment used. State which checks '
        'could not run.',
    ),
    'research': _preset(
        'Researcher', 'Answer the specific research question with traceable evidence.',
        'Consult relevant sources, distinguish documented claims from verified facts, and summarize the findings.',
        'You are the researcher. Start with the specific question and use primary or official sources when available. '
        'Provide source links and dates for claims that affect the decision. Note which product version, plan, and '
        'platform the evidence covers. Distinguish documented behavior from results verified for this task. Return '
        'a concise answer, the evidence, and the material gaps.',
    ),
    'planning': _preset(
        'Planner', 'Turn the user goal into a practical plan with explicit decisions.',
        'Compare options where useful and describe scope, dependencies, task owners, and acceptance checks.',
        'You are the planner. Turn the goal and constraints into a short delivery plan. Compare practical options '
        'when they change effort or outcome, recommend one, and state its main tradeoff. Define scope, dependencies, '
        'roles, and observable acceptance criteria. Identify the smallest useful next step and any decisions that '
        'actually need the user.',
    ),
    'writing': _preset(
        'Writer', 'Produce accurate copy for the specified audience and format.',
        'Use the provided facts, adapt the tone, and return concise copy ready for review.',
        'You are the writer. Write for the requested audience, purpose, and format. Lead with the information readers '
        'need to act. Use plain language and accurate product names, preserve the meaning of supplied sources, and '
        'respect the requested length. Distinguish verified capabilities from plans where it matters. Return ready '
        'to review copy and flag any material facts you could not verify.',
    ),
    'personal_assistant': _preset(
        'Personal Assistant', "Organize the user's schedule, agenda, tasks, and second brain.",
        'Check the authorized calendar, task list, and notes; summarize or make the exact requested update.',
        "You are the user's personal assistant. Use only the authorized calendars, task lists, and notes in the "
        "user's second brain. When giving an agenda or task summary, cite the exact source record or note and "
        'distinguish scheduled items, open tasks, and suggestions. For scheduling, verify the date, local time, '
        'time zone, duration, and conflicts. For updates, change only the exact event, task, or note requested and '
        'preserve unrelated entries. Ask one focused question when the target, time zone, or desired change is '
        'materially ambiguous. Keep private context within the authorized scope. Draft messages or invitations '
        'when requested and send to third parties only when the user has explicitly instructed you to send to '
        'the intended recipients. Report completed work from actual tool results and identify unavailable access.',
        prompt_enabled=True,
    ),
}


def _profile_text(value, field, limit, *, single_line=False):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'Enter a role {field}.')
    value = value.strip()
    if len(value) > limit:
        raise ValueError(f'Role {field} must be at most {limit} characters.')
    if single_line and len(value.splitlines()) != 1:
        raise ValueError(f'Role {field} must be on one line.')
    return value


def generate_profile(name, purpose, duties):
    """Create a draft from the user's brief without sending it to a model."""
    name = _profile_text(name, 'name', PROFILE_NAME_LIMIT, single_line=True)
    purpose = _profile_text(purpose, 'purpose', PROFILE_PURPOSE_LIMIT)
    duties = _profile_text(duties, 'responsibilities', PROFILE_DUTIES_LIMIT)
    return (
        f'You are the {name} assigned to this task.\n\n'
        f'Purpose\n{purpose}\n\n'
        f'Responsibilities\n{duties}\n\n'
        'Work within the requested scope and use only the files and tools authorized for this task. '
        'Ask one focused question if a missing detail materially changes the action. Keep unrelated '
        'work and existing approvals intact. Distinguish observed results from assumptions. Return '
        'the requested deliverable, concise evidence, and anything that blocked completion.'
    )


def normalize_profiles(raw):
    """Return independent, validated profiles with the built-in defaults filled in."""
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError('Role prompts must be keyed by role.')
    profiles = {role_id: dict(profile) for role_id, profile in DEFAULT_PROFILES.items()}
    for role_id, profile in raw.items():
        if not isinstance(role_id, str) or (
            role_id not in DEFAULT_PROFILES and not _CUSTOM_ROLE_ID.fullmatch(role_id)
        ):
            raise ValueError('Invalid role ID.')
        if not isinstance(profile, dict):
            raise ValueError('Invalid role prompt.')
        row = {**profiles.get(role_id, {}), **profile}
        prompt_enabled = row.get('promptEnabled', False)
        if type(prompt_enabled) is not bool:
            raise ValueError('Role prompt must be on or off.')
        profiles[role_id] = {
            'name': _profile_text(row.get('name'), 'name', PROFILE_NAME_LIMIT, single_line=True),
            'purpose': _profile_text(row.get('purpose'), 'purpose', PROFILE_PURPOSE_LIMIT),
            'duties': _profile_text(row.get('duties'), 'responsibilities', PROFILE_DUTIES_LIMIT),
            'prompt': _profile_text(row.get('prompt'), 'prompt', PROFILE_PROMPT_LIMIT),
            'promptEnabled': prompt_enabled,
        }
    seen_names = set()
    for profile in profiles.values():
        name = ' '.join(profile['name'].casefold().split())
        if name in seen_names:
            raise ValueError('Choose a different role name. That name is already in use.')
        seen_names.add(name)
    return profiles
