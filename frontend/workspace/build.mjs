import { build } from 'esbuild';
import { copyFile, mkdir } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';

const root = new URL('./', import.meta.url);
const assets = new URL('../../kge_v5/workspace_ui/assets/', root);
await mkdir(assets, { recursive: true });
await build({
  absWorkingDir: fileURLToPath(root),
  entryPoints: { app: 'src/app.tsx', 'layout-worker': 'src/layout-worker.ts' },
  outdir: fileURLToPath(assets),
  bundle: true,
  minify: true,
  format: 'esm',
  target: 'es2022',
  legalComments: 'eof',
  define: { 'process.env.NODE_ENV': '"production"' },
});
await Promise.all(['index.html', 'app.css'].map(name => copyFile(new URL(`src/${name}`, root), new URL(name, assets))));
