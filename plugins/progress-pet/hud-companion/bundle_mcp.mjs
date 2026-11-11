// Bundle the pinned upstream relay with its existing Vite/Rolldown dependency.
// Compile that one generated file in a temporary build directory. New compiler
// processes need not discover configuration in macOS protected project folders.
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';
import { resolve, join } from 'node:path';
const [source, output] = process.argv.slice(2).map(p => resolve(p));
if (!source || !output) throw Error('Pass prepared source and output module.');
const require = createRequire(join(source, 'src/apps/desktop/package.json'));
const { rolldown } = await import(pathToFileURL(createRequire(require.resolve('vite')).resolve('rolldown')).href);
const bundle = await rolldown({ input: join(source, 'src/apps/mcp/src/index.ts'), platform: 'node', external: [/^node:/] });
try { await bundle.write({ file: output, format: 'esm' }); } finally { await bundle.close(); }
