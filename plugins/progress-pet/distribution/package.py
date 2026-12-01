#!/usr/bin/env python3
"""Export only Motchi/HUD, a vendor-neutral skill and the portable MCP core."""
import argparse
import base64
import hashlib
import html
import json
from pathlib import Path
import re
import stat
import subprocess
import zipfile

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parent
REPO = PLUGIN.parents[1]
HUB = REPO / 'motchi-hub'
SCRIPTS = PLUGIN / 'skills/completion-pet/scripts'
VERSION = json.loads((PLUGIN / 'plugin.json').read_text())['version']
SKILL_VERSION = '1.0.0'
SKILL_SOURCE = HUB / 'SKILL.md'
PRODUCT_DIR = HUB / 'product'
GUIDES = ('README.md', 'PLATFORMS.md', 'AGENT-COMPATIBILITY.md', 'CAPABILITIES.md', 'INSTALL.md')
DOC_ANCHORS = {name: re.sub(r'[^a-z0-9]+', '-', next(line.lstrip('#').strip() for line in (HERE / name).read_text().splitlines() if line.startswith('# ')).lower()).strip('-') for name in GUIDES}
SOURCE_PATHS = (
    'motchi-hub/README.md', 'motchi-hub/SOURCE.md', 'motchi-hub/MARKETPLACE.md',
    'motchi-hub/SKILL.md', 'motchi-hub/LICENSE.txt', 'motchi-hub/package.py',
    'motchi-hub/product.json', 'motchi-hub/media', 'motchi-hub/product', 'motchi-hub/skills',
    'tools/package_skill.py', 'docs/HUB_OPEN_CHAT.md',
    '.github/workflows/motchi-windows.yml',
    'plugins/progress-pet/.codex-plugin/plugin.json', 'plugins/progress-pet/.mcp.json',
    'plugins/progress-pet/plugin.json', 'plugins/progress-pet/README.md',
    'plugins/progress-pet/SKILL.md', 'plugins/progress-pet/DESKTOP_QUICKSTART.md',
    'plugins/progress-pet/desktop/service/store.py', 'plugins/progress-pet/distribution',
    'plugins/progress-pet/hooks', 'plugins/progress-pet/hud-companion', 'plugins/progress-pet/skills',
)
PHONE_PATHS = (
    'plugins/progress-pet/hud-companion/android',
    'plugins/progress-pet/hud-companion/relay',
    'plugins/progress-pet/hud-companion/ANDROID_PHONE.md',
    'plugins/progress-pet/hud-companion/PHONE_APP.md',
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError('Missing or linked package member: ' + path.name)
    return path.read_bytes()


def source_files():
    names = subprocess.check_output(
        ['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z', '--',
         *SOURCE_PATHS, *(f':(exclude){name}' for name in PHONE_PATHS)],
        cwd=REPO,
    ).decode('utf-8').split('\0')
    source = {}
    for name in sorted(set(names) - {''}):
        path = REPO / name
        if not path.exists() and not path.is_symlink():
            continue  # Tracked deletions are part of the working-tree snapshot.
        rel = Path(name)
        if (set(rel.parts) & {'node_modules', '__pycache__', '.venv', 'work', 'outputs', 'build', 'dist'}
                or rel.name in ('launch.json', 'auth.json', '.env')
                or name.endswith(('.private.json', '.sqlite3', '.db', '.apk', '.dmg', '.exe', '.pyc'))):
            raise ValueError('Unexpected member: ' + name)
        source['motchi-hub-source/' + name] = read(path)
    return source


def write_zip(path, files):
    with zipfile.ZipFile(path, 'x') as archive:
        for name, data in sorted(files.items()):
            if Path(name).is_absolute() or '..' in Path(name).parts:
                raise ValueError('Unsafe archive name')
            info = zipfile.ZipInfo(name, (2026, 11, 17, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(info, data)
    with zipfile.ZipFile(path) as archive:
        if archive.testzip() is not None or set(archive.namelist()) != set(files):
            raise ValueError('Archive validation failed')
        for name, data in files.items():
            if archive.read(name) != data:
                raise ValueError('Member changed during export')


def inline(text):
    text = html.escape(text)
    text = re.sub(r'`([^`]+)`', r'<code>\1</code>', text)
    text = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', text)
    def link(match):
        label, target = match.groups()
        if target in DOC_ANCHORS:
            target = 'START-HERE.html' if target=='README.md' else target.removesuffix('.md')+'.html'
        if not (target.startswith(('https://', '#')) or re.fullmatch(r'[A-Za-z0-9_./-]+', target)):
            return label
        return '<a href="' + target + '">' + label + '</a>'
    return re.sub(r'\[([^\]]+)\]\(([^)]+)\)', link, text)


def render_markdown(text):
    blocks, paragraph, code = [], [], None
    def flush():
        if paragraph:
            blocks.append('<p>' + inline(' '.join(paragraph)) + '</p>')
            paragraph.clear()
    rows = []
    def flush_table():
        if rows:
            blocks.append('<div class="table"><table><thead><tr>' + ''.join('<th>'+inline(x)+'</th>' for x in rows[0]) + '</tr></thead><tbody>' + ''.join('<tr>'+''.join('<td>'+inline(x)+'</td>' for x in row)+'</tr>' for row in rows[1:]) + '</tbody></table></div>')
            rows.clear()
    for line in text.splitlines():
        if line.startswith('```'):
            flush(); flush_table()
            if code is None: code = []
            else: blocks.append('<pre><code>'+html.escape('\n'.join(code))+'</code></pre>'); code = None
            continue
        if code is not None: code.append(line); continue
        if line.startswith('|'):
            flush()
            cells=[x.strip() for x in line.strip('|').split('|')]
            if not all(re.fullmatch(r'[-: ]+',x) for x in cells): rows.append(cells)
            continue
        flush_table()
        image=re.fullmatch(r'!\[(.*?)\]\((media/[^)]+)\)',line)
        if image:
            flush(); image_path=HERE/image[2]
            blocks.append('<figure><img alt="'+html.escape(image[1])+'" src="data:image/png;base64,'+base64.b64encode(read(image_path)).decode()+'"><figcaption>'+html.escape(image[1])+' · sample presentation</figcaption></figure>')
        elif line.startswith('#'):
            flush(); level=len(line)-len(line.lstrip('#')); title=line[level:].strip(); anchor=re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-'); blocks.append(f'<h{level} id="{anchor}">'+inline(title)+f'</h{level}>')
        elif line.startswith('- ') or re.match(r'^\d+\. ',line):
            flush(); blocks.append('<p class="step">'+inline(line)+'</p>')
        elif line.startswith('> '):
            flush(); blocks.append('<blockquote>'+inline(line[2:])+'</blockquote>')
        elif not line.strip(): flush()
        else: paragraph.append(line)
    flush(); flush_table()
    return ''.join(blocks)


def package(output, windows_installer=None, windows_evidence=None):
    output = output.resolve()
    outer_archive = output.parent / (output.name + '.zip')
    if output.exists() or outer_archive.exists() or any(output.is_relative_to(root) for root in (PLUGIN, HUB)):
        raise ValueError('Use a new output directory outside Hub and plugin source.')
    windows=None
    if bool(windows_installer)!=bool(windows_evidence):
        raise ValueError('Supply both the Windows installer and its verification record.')
    if windows_installer:
        windows=json.loads(read(windows_evidence))
        tool_count = windows.get('frozen', {}).get('mcpTools')
        native_checks = (
            'nativeWindow', 'productionMode', 'webview2', 'repeatHuskyClick',
            'savedDraft', 'enquiryFailureRetained', 'originalQuestionAnswered',
            'editedPaperPlaneRoundTrip', 'replyInCentralUpdates', 'rolesInAgents',
            'roleTaskDelivered', 'taskLifecycleAnnouncements',
        )
        if (windows.get('conclusion') != 'success'
                or not all(windows.get('native', {}).get(key) for key in native_checks)
                or type(tool_count) is not int or tool_count < 32):
            raise ValueError('Windows native installation and MCP evidence must pass before sharing.')
        if windows.get('installerSha256')!=digest(read(windows_installer)):
            raise ValueError('The installer does not match its verification record.')
        if windows.get('productVersion')!=VERSION or not re.fullmatch(r'[0-9a-f]{40}',windows.get('headSha','')):
            raise ValueError('Windows build version/commit is missing or mismatched.')
        subprocess.run(['git','merge-base','--is-ancestor',windows['headSha'],'HEAD'],cwd=REPO,check=True)
        runtime_paths = ('plugins/progress-pet', 'motchi-hub/SKILL.md', 'motchi-hub/skills')
        changed = subprocess.check_output(
            ['git', 'diff', '--name-only', '-z', windows['headSha'], '--', *runtime_paths], cwd=REPO,
        ).split(b'\0')
        untracked = subprocess.check_output(
            ['git', 'ls-files', '--others', '--exclude-standard', '-z', '--', *runtime_paths], cwd=REPO,
        ).split(b'\0')
        product_changes = []
        for entry in sorted(set(changed + untracked) - {b''}):
            name = entry.decode('utf-8')
            path = Path(name)
            if set(path.parts) & {'distribution', 'tests'}:
                continue
            if (name.startswith('motchi-hub/') or
                    path.suffix in ('.py', '.rs', '.ts', '.tsx', '.js', '.mjs', '.css', '.html',
                                    '.swift', '.json', '.toml', '.patch', '.tsv')):
                product_changes.append(name)
        if product_changes:
            raise ValueError('Rebuild Windows after runtime source changes: '+', '.join(product_changes))
    output.mkdir(parents=True)
    skill={'motchi-hub/SKILL.md':read(SKILL_SOURCE),
           'motchi-hub/agents/openai.yaml':read(HERE/'skill/agents/openai.yaml'),
           'motchi-hub/INSTALL.md':read(HERE/'INSTALL.md'),
           'motchi-hub/CAPABILITIES.md':read(HERE/'CAPABILITIES.md'),
           'motchi-hub/LICENSE.txt':read(HERE/'LICENSE.txt')}
    for name in ('AGENT-COMPATIBILITY.md','PLATFORMS.md'):
        skill['motchi-hub/'+name]=read(HERE/name)
    write_zip(output/'motchi-skill.zip',skill)
    runtime_names = json.loads(read(SCRIPTS / 'workbench-runtime.json'))
    runtime = {'motchi-mcp-runtime/runtime/' + name: read(SCRIPTS / name)
               for name in runtime_names}
    runtime['motchi-mcp-runtime/runtime/agent_state.py']=read(PLUGIN/'desktop/service/store.py')
    runtime['motchi-mcp-runtime/INSTALL.md']=read(HERE/'INSTALL.md')
    runtime['motchi-mcp-runtime/CAPABILITIES.md']=read(HERE/'CAPABILITIES.md')
    runtime['motchi-mcp-runtime/LICENSE.txt']=read(HERE/'LICENSE.txt')
    runtime['motchi-mcp-runtime/requirements.txt']=b'mcp==1.26.0\ntiktoken==0.12.0\n'
    runtime['motchi-mcp-runtime/configure_mcp.py']=read(HERE/'configure_mcp.py')
    for name in ('AGENT-COMPATIBILITY.md','PLATFORMS.md'):
        runtime['motchi-mcp-runtime/'+name]=read(HERE/name)
    write_zip(output/'motchi-mcp-runtime.zip',runtime)
    source = source_files()
    for name in ('INSTALL.md','CAPABILITIES.md','AGENT-COMPATIBILITY.md','PLATFORMS.md'):
        source['motchi-hub-source/'+name]=read(HERE/name)
    source['motchi-hub-source/README.md']=b'# Motchi Hub source\n\n[Browse the code by capability](motchi-hub/SOURCE.md) or start with [INSTALL.md](INSTALL.md).\nThe desktop build uses the pinned Agent HUD upstream revision.\nSee [PLATFORMS.md](PLATFORMS.md) and [AGENT-COMPATIBILITY.md](AGENT-COMPATIBILITY.md).\n'
    source['motchi-hub-source/LICENSE.txt']=read(HERE/'LICENSE.txt')
    product_files = {name:read(PRODUCT_DIR/name) for name in (
        'PRODUCT.html','product-media/conversation.png','product-media/paper-planes.png',
        'product-media/progress.png','product-media/agents.png')}
    write_zip(output/'motchi-hub-source.zip',source)
    # Unfold the same checked members for recipients; no nested ZIP juggling.
    for members in (skill, runtime, source):
        for name, data in members.items():
            target=output/name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    for name in ('LICENSE.txt', *GUIDES):
        (output/name).write_bytes(read(HERE/name))
    (output/'SKILL.md').write_bytes(read(SKILL_SOURCE))
    for name, data in product_files.items():
        path = output/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    (output/'media').mkdir()
    for name in ('motchi.png','motchi-hub.png','team.png','task.png','workbench.png','updates.png','windows-routing.png','paper-planes.png','conversation.png'):
        (output/'media'/name).write_bytes(read(HERE/'media'/name))
    if windows:
        (output/'windows').mkdir()
        (output/'windows/Motchi-Hub-Setup.exe').write_bytes(read(windows_installer))
        (output/'windows/verification.json').write_text(json.dumps(windows,indent=2)+'\n')
        screenshot=windows_evidence.parent/'windows-native-workbench.png'
        if screenshot.is_file(): (output/'windows/windows-native-workbench.png').write_bytes(read(screenshot))
    guide=(HERE/'README.md').read_text()
    (output/'START-HERE.md').write_text(guide)
    css='''body{margin:0;background:#eef1ee;color:#1d2926;font:16px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}main{max-width:1120px;margin:36px auto;padding:40px 56px;background:#fff;border-radius:26px}a{color:#216f60;text-underline-offset:3px}a:hover{color:#114638}.table{overflow:auto}td{min-width:125px}h1{font-size:38px;line-height:1.15;letter-spacing:-1.2px;margin-top:50px}h2{font-size:25px;margin-top:40px;color:#236b5c}h3{margin-top:28px}figure{margin:0 0 24px}img{width:100%;border-radius:18px}figcaption{color:#687770;font-size:12px;margin-top:8px}table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;vertical-align:top;border-bottom:1px solid #dce4de;padding:12px}th{background:#eef6f1}pre{background:#172d27;color:#e4f3ec;padding:22px;border-radius:12px;overflow:auto;font-size:13px}code{font-size:.9em}blockquote{border-left:4px solid #92c6ab;background:#f0f7f2;margin:20px 0;padding:18px 24px}.step{padding-left:12px}footer{margin:40px 0 0;border-top:1px solid #dce4de;padding-top:16px;color:#687770;font-size:12px}@media(max-width:700px){main{margin:0;padding:22px;border-radius:0}h1{font-size:30px}.table{overflow:auto}}@media print{body{background:white}main{margin:0;padding:12px}pre{white-space:pre-wrap}h2{break-after:avoid}figure{break-inside:avoid}}'''
    document='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Motchi Hub · Start here</title><style>'+css+'</style><main>'+render_markdown(guide)+'<footer>Motchi '+VERSION+' · Desktop developer preview · No personal account data included</footer></main></html>'
    (output/'START-HERE.html').write_text(
        document.replace('<main>','<main><p><a href="PRODUCT.html">Open the visual product guide</a></p>',1))
    for name in GUIDES[1:]:
        (output/Path(name).with_suffix('.html')).write_text(document[:document.index('<main>')]+'<main>'+render_markdown((HERE/name).read_text())+'</main></html>')
    manifest={'productVersion':VERSION,'skillVersion':SKILL_VERSION,'guideRevision':6,'protocol':2,'scope':'Motchi Hub only; excludes agent-only Companion and calendar','sourceBaseCommit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=REPO,text=True).strip(),'workingTreeSnapshot':bool(subprocess.check_output(['git','status','--porcelain','--',*SOURCE_PATHS],cwd=REPO,text=True).strip()),'customerInstaller':bool(windows),'windowsInstaller':windows,'signedProductionRelease':False,'portableMcpCore':['macOS','Windows','Linux'],'qualifiedIntegratedGui':['macOS development setup']+(['Windows x64 native CI'] if windows else []),'allComputerGuiRequirementComplete':False,'phoneIncluded':False,'calendarIncluded':False,'sourceFiles':len(source),'files':{p.relative_to(output).as_posix():digest(read(p)) for p in sorted(output.rglob('*')) if p.is_file()}}
    (output/'MANIFEST.json').write_text(json.dumps(manifest,indent=2)+'\n')
    (output/'SHA256SUMS.txt').write_text(''.join(digest(read(p))+'  '+p.relative_to(output).as_posix()+'\n' for p in sorted(output.rglob('*')) if p.is_file()))
    write_zip(outer_archive,{output.name+'/'+p.relative_to(output).as_posix():read(p) for p in output.rglob('*') if p.is_file()})
    print(json.dumps({'archive':str(outer_archive),'sha256':digest(read(outer_archive)),'bytes':outer_archive.stat().st_size,'sourceFiles':len(source)}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--windows-installer',type=Path);parser.add_argument('--windows-evidence',type=Path)
    args=parser.parse_args();package(args.output,args.windows_installer,args.windows_evidence)
