import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / 'skills' / 'completion-pet' / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from motchi_orchestration.code_graph import CodeGraphStore
from agent_store import AgentStore
from workbench import Workbench


class CodeGraphTests(unittest.TestCase):
    def test_incremental_index_subgraph_and_workbench_rpc(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / 'sample_proj'
            (root / 'src').mkdir(parents=True)
            (root / 'src' / 'db.py').write_text('class Store:\n    pass\n', encoding='utf-8')
            (root / 'src' / 'service.py').write_text(
                'from .db import Store\n\ndef sync_rooms():\n    return Store()\n',
                encoding='utf-8',
            )
            (root / 'src' / 'ui.tsx').write_text(
                'import { SimpleBotIcon } from "./SimpleBotIcon";\nexport function ChatView() { return SimpleBotIcon; }\n',
                encoding='utf-8',
            )
            (root / 'src' / 'SimpleBotIcon.tsx').write_text(
                'export function SimpleBotIcon() { return null; }\n',
                encoding='utf-8',
            )

            cg = CodeGraphStore(Path(td) / 'cg.db')
            s1 = cg.index_project(root)
            self.assertEqual(s1['indexed'], 4)
            self.assertEqual(s1['nodes'], 4)
            self.assertGreaterEqual(s1['edges'], 2)

            # Second pass skips all unchanged files cleanly.
            s2 = cg.index_project(root)
            self.assertEqual(s2['indexed'], 0)
            self.assertEqual(s2['skipped'], 4)

            sub = cg.subgraph('sync_rooms', hops=1)
            node_ids = {n['id'] for n in sub['nodes']}
            self.assertIn('src/service.py', node_ids)
            self.assertIn('src/db.py', node_ids)
            self.assertIn('Shared Code Graph', sub['promptBrief'])

            # End-to-end Workbench RPC check.
            store = AgentStore(Path(td) / 'hub_state')
            wb = Workbench(store)
            proj = wb.call('register', {'path': str(root)})
            snap = wb.call('code_graph_snapshot', {'projectId': proj['id']})
            self.assertEqual(len(snap['nodes']), 4)
            qres = wb.call('code_graph_query', {'projectId': proj['id'], 'query': 'SimpleBotIcon'})
            qids = {n['id'] for n in qres['nodes']}
            self.assertIn('src/SimpleBotIcon.tsx', qids)
            self.assertIn('src/ui.tsx', qids)


if __name__ == '__main__':
    unittest.main()
