// Renders the link preview images (public/og-<brand>.png) from the real logo components with headless Chromium.
import { build } from 'esbuild';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { createRequire } from 'node:module';
import path from 'node:path';

const chrome = process.env.CHROME_BIN || 'chromium';
const work = mkdtempSync(path.join(tmpdir(), 'og-'));
const entry = path.join(work, 'entry.jsx');
writeFileSync(
  entry,
  `import { renderToStaticMarkup } from 'react-dom/server';
import CertPrepperLogo from '${path.resolve('src/shared/ui/CertPrepperLogo.jsx')}';
import CertPrepperWord from '${path.resolve('src/shared/ui/CertPrepperWord.jsx')}';
import PrevisionzLogo from '${path.resolve('src/shared/ui/PrevisionzLogo.jsx')}';
export const generic = () => renderToStaticMarkup(<div className="is-arrived gl-stage" style={{ width: 300 }}><CertPrepperLogo className="is-arrived" /><CertPrepperWord className="gl-under is-arrived" /></div>);
export const previsionz = () => renderToStaticMarkup(<div className="is-arrived" style={{ width: 520 }}><PrevisionzLogo className="is-arrived" /></div>);`,
);
const bundle = path.join(work, 'entry.cjs');
await build({
  entryPoints: [entry],
  bundle: true,
  format: 'cjs',
  platform: 'node',
  outfile: bundle,
  jsx: 'automatic',
  loader: { '.js': 'jsx' },
  nodePaths: [path.resolve('node_modules')],
});
const logos = createRequire(import.meta.url)(bundle);
const css = ['shared/brand-logo.css', 'shared/brand-logo-generic.css']
  .map(file => readFileSync(path.join('src/styles', file), 'utf8'))
  .join('\n');

for (const [brand, label] of [
  ['generic', 'CertPrepper'],
  ['previsionz', 'CertPrepper'],
]) {
  const page = path.join(work, `${brand}.html`);
  writeFileSync(
    page,
    `<!doctype html><meta charset="utf-8"><style>${css}
    html,body{margin:0;width:1200px;height:630px;background:#05060a;color:#e8ecf5;font-family:Inter,system-ui,sans-serif}
    body{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:34px}
    .name{font-size:44px;font-weight:600;letter-spacing:.02em}.tag{font-size:26px;color:#8a94a8}</style>
    ${logos[brand]()}${brand === 'previsionz' ? '<div class="name">CertPrepper</div>' : ''}<div class="tag">Prepare for your certification exams</div>`,
  );
  execFileSync(
    chrome,
    [
      '--headless=new',
      '--no-sandbox',
      '--hide-scrollbars',
      '--window-size=1200,630',
      `--screenshot=public/og-${brand}.png`,
      `file://${page}`,
    ],
    { stdio: 'inherit' },
  );
}
