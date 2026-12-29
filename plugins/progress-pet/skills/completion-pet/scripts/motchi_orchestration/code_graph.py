"""Shared incremental local Code Graph for Motchi Hub multi-agent alignment.

Builds a lightweight file/symbol/import graph per project in SQLite, updating
only modified files (by mtime) and serving compact 1-2 hop subgraphs so Claude,
Codex, Hermes, and Antigravity share the exact same structural map without
redundant repo scans.
"""

from __future__ import annotations

import ast
import json
import os
import re
import sqlite3
from pathlib import Path
from typing import Any

SKIP_DIRS = {
    '.git', 'node_modules', 'dist', 'build', 'out', 'target', '__pycache__',
    '.venv', 'venv', '.next', '.turbo', '.pytest_cache', '.mypy_cache',
}
LANG_BY_EXT = {
    '.py': 'python',
    '.ts': 'typescript',
    '.tsx': 'typescript',
    '.js': 'javascript',
    '.jsx': 'javascript',
    '.rs': 'rust',
}

_TS_IMPORT_RE = re.compile(
    r"""(?:import\s+[^'"]*?from\s+|export\s+[^'"]*?from\s+|require\()\s*['"]([^'"]+)['"]"""
)
_TS_SYMBOL_RE = re.compile(
    r"""^\s*(?:export\s+)?(?:async\s+)?(?:function|class|interface|type|const)\s+([A-Za-z_][A-Za-z0-9_]*)""",
    re.MULTILINE,
)
_RS_MOD_RE = re.compile(r"""^\s*(?:pub\s+)?(?:mod|use\s+crate::)\s*([A-Za-z_][A-Za-z0-9_]*)""", re.MULTILINE)
_RS_SYMBOL_RE = re.compile(r"""^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:fn|struct|enum|trait)\s+([A-Za-z_][A-Za-z0-9_]*)""", re.MULTILINE)


class CodeGraphStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS cg_files (
                    path TEXT PRIMARY KEY,
                    lang TEXT NOT NULL,
                    mtime REAL NOT NULL,
                    symbols_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS cg_edges (
                    src_path TEXT NOT NULL,
                    dst_path TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    label TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY (src_path, dst_path, kind)
                );
                CREATE INDEX IF NOT EXISTS idx_cg_edges_dst ON cg_edges(dst_path);
                """
            )

    def index_project(self, root_dir: str | Path, *, max_files: int = 800) -> dict[str, int]:
        root = Path(root_dir).resolve()
        if not root.is_dir():
            raise ValueError(f'Project directory does not exist: {root}')

        discovered: dict[str, tuple[str, float, Path]] = {}
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith('.'))
            for fname in sorted(filenames):
                ext = Path(fname).suffix.lower()
                lang = LANG_BY_EXT.get(ext)
                if not lang:
                    continue
                full = Path(dirpath) / fname
                rel = full.relative_to(root).as_posix()
                try:
                    mtime = full.stat().st_mtime
                except OSError:
                    continue
                discovered[rel] = (lang, mtime, full)
                if len(discovered) >= max_files:
                    break
            if len(discovered) >= max_files:
                break

        known_paths = set(discovered.keys())
        indexed = 0
        skipped = 0
        removed = 0

        with self._connect() as conn:
            existing = {
                row['path']: float(row['mtime'])
                for row in conn.execute('SELECT path, mtime FROM cg_files').fetchall()
            }
            stale = set(existing.keys()) - known_paths
            for sp in stale:
                conn.execute('DELETE FROM cg_files WHERE path=?', (sp,))
                conn.execute('DELETE FROM cg_edges WHERE src_path=? OR dst_path=?', (sp, sp))
                removed += 1

            for rel, (lang, mtime, full) in discovered.items():
                if existing.get(rel) == mtime:
                    skipped += 1
                    continue
                try:
                    text = full.read_text(encoding='utf-8', errors='ignore')
                except OSError:
                    continue
                symbols, raw_imports = _extract_symbols_and_imports(lang, text)
                resolved_edges = _resolve_imports(rel, lang, raw_imports, known_paths)
                conn.execute(
                    'INSERT OR REPLACE INTO cg_files(path, lang, mtime, symbols_json) VALUES(?,?,?,?)',
                    (rel, lang, mtime, json.dumps(symbols[:40], ensure_ascii=False)),
                )
                conn.execute('DELETE FROM cg_edges WHERE src_path=?', (rel,))
                for dst, label in resolved_edges:
                    conn.execute(
                        'INSERT OR REPLACE INTO cg_edges(src_path, dst_path, kind, label) VALUES(?,?,?,?)',
                        (rel, dst, 'imports', label),
                    )
                indexed += 1

            nodes_count = int(conn.execute('SELECT COUNT(*) FROM cg_files').fetchone()[0])
            edges_count = int(conn.execute('SELECT COUNT(*) FROM cg_edges').fetchone()[0])

        return {
            'indexed': indexed,
            'skipped': skipped,
            'removed': removed,
            'nodes': nodes_count,
            'edges': edges_count,
        }

    def snapshot(self, *, limit: int = 60) -> dict[str, Any]:
        with self._connect() as conn:
            files = conn.execute(
                'SELECT path, lang, symbols_json FROM cg_files ORDER BY path LIMIT ?',
                (max(1, min(int(limit), 300)),),
            ).fetchall()
            path_set = {r['path'] for r in files}
            edges = conn.execute('SELECT src_path, dst_path, kind, label FROM cg_edges').fetchall()
        nodes = [
            {
                'id': r['path'],
                'label': Path(r['path']).name,
                'lang': r['lang'],
                'symbols': json.loads(r['symbols_json'] or '[]')[:12],
            }
            for r in files
        ]
        filtered_edges = [
            {'from': e['src_path'], 'to': e['dst_path'], 'kind': e['kind'], 'label': e['label']}
            for e in edges
            if e['src_path'] in path_set and e['dst_path'] in path_set
        ]
        return {'nodes': nodes, 'edges': filtered_edges}

    def subgraph(self, query: str, *, hops: int = 2, max_nodes: int = 24) -> dict[str, Any]:
        q = (query or '').strip().lower()
        hops = max(1, min(int(hops), 3))
        max_nodes = max(4, min(int(max_nodes), 60))
        with self._connect() as conn:
            all_files = conn.execute('SELECT path, lang, symbols_json FROM cg_files').fetchall()
            all_edges = conn.execute('SELECT src_path, dst_path, kind, label FROM cg_edges').fetchall()

        file_map = {
            r['path']: {'id': r['path'], 'label': Path(r['path']).name, 'lang': r['lang'], 'symbols': json.loads(r['symbols_json'] or '[]')}
            for r in all_files
        }
        seeds = []
        for path, info in file_map.items():
            if not q or q in path.lower() or any(q in sym.lower() for sym in info['symbols']):
                seeds.append(path)
        seeds = seeds[:8]

        visited: set[str] = set(seeds)
        frontier: set[str] = set(seeds)
        for _ in range(hops):
            nxt: set[str] = set()
            for e in all_edges:
                if e['src_path'] in frontier and e['dst_path'] not in visited:
                    nxt.add(e['dst_path'])
                elif e['dst_path'] in frontier and e['src_path'] not in visited:
                    nxt.add(e['src_path'])
            for item in sorted(nxt):
                if len(visited) >= max_nodes:
                    break
                visited.add(item)
            frontier = nxt
            if not frontier or len(visited) >= max_nodes:
                break

        nodes = [file_map[p] for p in sorted(visited) if p in file_map]
        edges = [
            {'from': e['src_path'], 'to': e['dst_path'], 'kind': e['kind'], 'label': e['label']}
            for e in all_edges
            if e['src_path'] in visited and e['dst_path'] in visited
        ]
        brief_lines = [f"Shared Code Graph ({len(nodes)} files, {len(edges)} links):"]
        for n in nodes[:12]:
            syms = ', '.join(n['symbols'][:5])
            brief_lines.append(f"- {n['id']}" + (f" [{syms}]" if syms else ''))
        for e in edges[:16]:
            brief_lines.append(f"  {e['from']} -> {e['to']}")
        return {
            'query': query,
            'seeds': seeds,
            'nodes': nodes,
            'edges': edges,
            'promptBrief': '\n'.join(brief_lines),
        }


def _extract_symbols_and_imports(lang: str, text: str) -> tuple[list[str], list[str]]:
    symbols: list[str] = []
    imports: list[str] = []
    if lang == 'python':
        try:
            tree = ast.parse(text)
            for node in ast.iter_child_nodes(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    symbols.append(node.name)
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        imports.append(alias.name)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    prefix = '.' * node.level
                    imports.append(f'{prefix}{node.module}')
        except SyntaxError:
            pass
    elif lang in ('typescript', 'javascript'):
        symbols = list(dict.fromkeys(_TS_SYMBOL_RE.findall(text)))
        imports = list(dict.fromkeys(_TS_IMPORT_RE.findall(text)))
    elif lang == 'rust':
        symbols = list(dict.fromkeys(_RS_SYMBOL_RE.findall(text)))
        imports = list(dict.fromkeys(_RS_MOD_RE.findall(text)))
    return symbols, imports


def _resolve_imports(src_rel: str, lang: str, raw_imports: list[str], known_paths: set[str]) -> list[tuple[str, str]]:
    src_dir = Path(src_rel).parent
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    by_stem: dict[str, list[str]] = {}
    for p in known_paths:
        by_stem.setdefault(Path(p).stem, []).append(p)

    for imp in raw_imports:
        candidates: list[str] = []
        if imp.startswith('.'):
            base = (src_dir / imp.lstrip('.')).as_posix() if lang == 'python' else os.path.normpath((src_dir / imp).as_posix())
            for ext in ('', '.py', '.ts', '.tsx', '.js', '.jsx', '/index.ts', '/index.tsx', '/__init__.py'):
                candidates.append(f'{base}{ext}')
        else:
            mod_path = imp.replace('.', '/')
            for ext in ('.py', '.ts', '.tsx', '.js', '.rs', '/__init__.py'):
                candidates.append(f'{mod_path}{ext}')
            tail = imp.split('.')[-1].split('/')[-1]
            candidates.extend(by_stem.get(tail, []))

        for cand in candidates:
            norm = cand.lstrip('./')
            if norm in known_paths and norm != src_rel and norm not in seen:
                seen.add(norm)
                out.append((norm, imp))
                break
    return out
