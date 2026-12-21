import { readFileSync, writeFileSync, statSync } from 'node:fs';
import { join } from 'node:path';

const scripts = new Set();
for (const file of ['index.html','forum.html','lab.html','visits.js']) {
  const page = readFileSync(join('out',file),'utf8');
  if (!page.trim()) throw Error('Empty export: ' + file);
  for (const [,path] of page.matchAll(/(?:src|href)="(\/_next\/[^"?#]+)/g)) {
    if (!statSync(join('out',path)).size) throw Error('Empty asset: ' + path);
    if (path.endsWith('.js')) scripts.add(path);
  }
}
if (!scripts.size) throw Error('No Next.js bundles in export');
const commit = process.env.RENDER_GIT_COMMIT;
if (commit) {
  if (!/^[0-9a-f]{40}$/i.test(commit)) throw Error('Invalid release revision');
  const js = [...scripts].map(path => readFileSync(join('out',path),'utf8')).join('\n');
  for (const name of ['NEXT_PUBLIC_BACKTEST_API','NEXT_PUBLIC_SUPABASE_URL','NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY']) {
    const value = process.env[name];
    if (!value || !js.includes(value)) throw Error('Missing public configuration: ' + name);
  }
  if (!readFileSync("out/index.html","utf8").includes('name="va-release" content="' + commit.slice(0,12) + '"')) throw Error("Dashboard revision mismatch");
  writeFileSync('out/release.json', JSON.stringify({revision:commit.slice(0,12)}) + '\n');
}
console.log('Verified dashboard, forum, indicator lab, analytics and linked Next.js assets.');
