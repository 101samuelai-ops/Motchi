"""Unit tests for runtime skill resolution and prompt delivery."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[2] / 'skills' / 'completion-pet' / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import github_skills  # noqa: E402


class SkillDeliveryTest(unittest.TestCase):
    def test_resolves_downloaded_and_project_skills_and_strips_frontmatter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lib = root / 'downloaded-skills'
            entry = lib / 'demo-skill-1'
            (entry / 'package').mkdir(parents=True)
            (entry / 'source.json').write_text(json.dumps({'name': 'Demo Skill'}), encoding='utf-8')
            (entry / 'package' / 'SKILL.md').write_text(
                '---\nname: Demo Skill\ndescription: test\n---\nAlways answer in bullet points.\n',
                encoding='utf-8',
            )

            proj = root / 'my-project'
            local_dir = proj / '.agents' / 'skills' / 'local-helper'
            local_dir.mkdir(parents=True)
            (local_dir / 'SKILL.md').write_text('# Local Helper\nCheck tests first.', encoding='utf-8')

            resolved = github_skills.resolve_skills(
                ['demo skill', 'local-helper', 'missing-skill'],
                lib,
                project_path=proj,
            )
            self.assertEqual([item['name'] for item in resolved], ['Demo Skill', 'local-helper'])
            self.assertEqual(resolved[0]['body'], 'Always answer in bullet points.')
            self.assertEqual(resolved[1]['source'], 'local')

            block = github_skills.format_skills_prompt(resolved)
            self.assertIn('ATTACHED SKILLS', block)
            self.assertIn('[Skill: Demo Skill]', block)
            self.assertIn('Always answer in bullet points.', block)
            self.assertIn('[Skill: local-helper]', block)
            self.assertIn('Check tests first.', block)

    def test_respects_budget_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            proj = root / 'proj'
            d = proj / 'skills' / 'big-skill'
            d.mkdir(parents=True)
            (d / 'SKILL.md').write_text('A' * 5000, encoding='utf-8')

            resolved = github_skills.resolve_skills(['big-skill'], root / 'empty', project_path=proj, max_per_skill=300, max_total=500)
            self.assertEqual(len(resolved), 1)
            self.assertLessEqual(len(resolved[0]['body']), 320)
            self.assertIn('truncated', resolved[0]['body'])


if __name__ == '__main__':
    unittest.main()
