"""Project team templates and deterministic selection for incoming tasks."""
import json
import re

from agent_store import state

ROLES = ('planning', 'coding', 'review', 'testing')
TEAM_ADDRESS = re.compile(r'^\s*@team\s+([^:\n]+):\s*(.*)$', re.I | re.S)


class Orchestra:
    def __init__(self, store):
        self.store = store
        with store.connect() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS orchestra_teams(
                project TEXT, id TEXT, data TEXT, PRIMARY KEY(project, id))''')

    def list(self):
        with self.store.connect() as db:
            return [json.loads(row[0]) for row in db.execute(
                'SELECT data FROM orchestra_teams ORDER BY project, id')]

    def save(self, args):
        project = self.store.project(args['project'])['id']
        identity = state.text(args.get('id'), 'team id', 200)
        name = state.text(args.get('name'), 'team name', 100)
        purpose = state.text(args.get('purpose'), 'team purpose', 1000)
        if ':' in name or '\n' in name:
            raise ValueError('Team names must fit on one line and may not contain a colon.')
        keywords = args.get('keywords', [])
        if not isinstance(keywords, list) or len(keywords) > 20:
            raise ValueError('Enter up to 20 task keywords.')
        keywords = list(dict.fromkeys(state.text(word, 'keyword', 80).casefold() for word in keywords))
        assignments = args.get('roles')
        if not isinstance(assignments, dict) or set(assignments) != set(ROLES):
            raise ValueError('Assign a planner, developer, reviewer, and verifier.')
        if any(not isinstance(agent, str) or agent == 'motchi' or not self.store.agent_allowed(agent)
               for agent in assignments.values()):
            raise ValueError('Choose a valid agent for each team role.')
        if assignments['coding'] == assignments['review']:
            raise ValueError('Choose a reviewer different from the developer.')
        team = dict(id=identity, project=project, name=name, purpose=purpose,
                    keywords=keywords, roles=assignments, default=args.get('default') is True)
        with self.store.connect() as db:
            for row in db.execute('SELECT id,data FROM orchestra_teams WHERE project=? AND id<>?', (project, identity)):
                other = json.loads(row['data'])
                if other['name'].casefold() == name.casefold():
                    raise ValueError('A team with that name already exists in this project.')
                if team['default'] and other['default']:
                    other['default'] = False
                    db.execute('UPDATE orchestra_teams SET data=? WHERE project=? AND id=?',
                               (json.dumps(other), project, row['id']))
            db.execute('INSERT INTO orchestra_teams VALUES(?,?,?) ON CONFLICT(project,id) DO UPDATE SET data=excluded.data',
                       (project, identity, json.dumps(team, ensure_ascii=False)))
        return team

    def save_from_group(self, project_id, team_id, name, agents):
        """Sync a Project Group Chat team into Orchestra with its selected agents."""
        project = self.store.project(project_id)['id']
        valid = [str(a).strip().lower() for a in (agents or []) if isinstance(a, str) and a.strip() and a.strip().lower() != 'motchi' and self.store.agent_allowed(a.strip().lower())]
        if not valid:
            return None
        # Assign selected agents across the 4 Orchestra roles (always keep reviewer distinct from developer)
        planner = valid[0]
        coder = valid[0]
        fallback_reviewer = 'claude' if coder != 'claude' else 'codex'
        reviewer = valid[1] if len(valid) > 1 and valid[1] != coder else fallback_reviewer
        tester = valid[2] if len(valid) > 2 else reviewer
        team = dict(
            id=team_id,
            project=project,
            name=name,
            purpose=f'Synced from {name} project group chat',
            keywords=[name.casefold()],
            roles={'planning': planner, 'coding': coder, 'review': reviewer, 'testing': tester},
            agents=valid,
            default=False,
        )
        with self.store.connect() as db:
            db.execute('INSERT INTO orchestra_teams VALUES(?,?,?) ON CONFLICT(project,id) DO UPDATE SET data=excluded.data',
                       (project, team_id, json.dumps(team, ensure_ascii=False)))
        return team

    def delete(self, project_id, team_id):
        project = self.store.project(project_id)['id']
        with self.store.connect() as db:
            db.execute('DELETE FROM orchestra_teams WHERE project=? AND id=?', (project, team_id))
        return {'deleted': True, 'project': project, 'id': team_id}

    def select(self, project, text, explicit=False):
        teams = [team for team in self.list() if team['project'] == project]
        address = TEAM_ADDRESS.match(text)
        if address:
            matches = [team for team in teams if team['name'].casefold() == address[1].strip().casefold()]
            if not matches:
                raise ValueError('That Orchestra team is unavailable in this project.')
            return matches[0], state.text(address[2], 'task', 6000)
        if explicit:
            return None, text
        scores = []
        for team in teams:
            terms = set(team['keywords']) | {team['name'].casefold()}
            count = sum(bool(re.search(r'(?<!\w)' + re.escape(term) + r'(?!\w)', text.casefold()))
                        for term in terms)
            if count:
                scores.append((count, team))
        if scores:
            best = max(count for count, _ in scores)
            matches = [team for count, team in scores if count == best]
            if len(matches) == 1:
                return matches[0], text
            raise ValueError('Several Orchestra teams match. Address the task with @team Team name:.')
        return next((team for team in teams if team['default']), None), text
