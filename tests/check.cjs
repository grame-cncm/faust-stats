// Les chiffres de la page contre ceux de faust-gh-downloads.sh, sur les vrais relevés puis sur un
// historique inventé (compteurs qui montent, un fichier remplacé, un fichier et un dépôt nouveaux).
// L'historique inventé est dans un dossier temporaire : data/ n'est pas touché.
const fs = require('fs'), os = require('os'), path = require('path'), assert = require('assert');
const { execFileSync } = require('child_process');
const ROOT = path.dirname(__dirname);
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'faust-stats-'));
const shift = (d, n) => new Date(Date.parse(d) + n * 864e5).toISOString().slice(0, 10);

function script(dir, mode, days) {  // les lignes du script, sans GitHub
  const out = execFileSync(path.join(ROOT, 'scripts/faust-gh-downloads.sh'), [mode, String(days)],
    { env: { ...process.env, FAUST_GH_DL_DIR: dir, FAUST_GH_DL_OFFLINE: '1', FAUST_GH_DL_OWNERS: 'x' }, encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] });
  return out.split('\n').filter(l => l && !/^(#|DEPOT|TOTAL)/.test(l)).map(l => l.split(/\s+/));
}
const number = s => s === '-' ? 0 : Number(s.replace('+', ''));

function page(html) {  // la partie calcul de la page, sans navigateur
  const js = html.match(/<script>([\s\S]*)<\/script>/)[1].split('// --- Bulle')[0];
  const data = html.match(/type="application\/json">([\s\S]*?)<\/script>/)[1];
  const location = { hash: '' };
  const api = new Function('document', 'location', js + ';return { DATA, read, compute, computeNpm, group, sum };')({ getElementById: () => ({ textContent: data }) }, location);
  return { ...api, at: (set, repo, days) => { location.hash = '#' + new URLSearchParams({ set, repo, days }); api.read(); return set === 'npm' ? api.computeNpm() : api.compute(); } };
}

function compare(html, dataDir, name) {
  const p = page(html); let checks = 0;
  for (const src of p.DATA.filter(s => s.files)) for (const days of [14, 30, 90]) {
    const rows = script(path.join(dataDir, src.id), 'table', days);
    assert.ok(rows.length, 'le script n’affiche aucun dépôt');
    assert.deepStrictEqual(rows.map(r => r[0]).sort(), [...new Set(src.files.map(f => f.repo))].sort());
    for (const [repo, versions, mac, win, lin, oth, total, plus] of rows) {
      const c = p.at(src.id, repo, days), g = p.group(c.files, f => f.repo)[0];
      const mine = [new Set(c.files.map(f => f.tag)).size, g.sys.mac, g.sys.win, g.sys.lin, g.sys.oth, g.total, c.plus || 0];
      assert.deepStrictEqual(mine, [versions, mac, win, lin, oth, total, plus].map(number), `${name}, ${repo}, ${days} jours`);
      checks++;
    }
    const files = script(path.join(dataDir, src.id), 'files', days);
    assert.strictEqual(p.sum(files.map(r => number(r[4]))), p.sum(p.at(src.id, '', days).files.map(f => f.total)), `${name}, fichiers de ${src.id}`);
  }
  console.log(`${name} : ${checks} comparaisons avec le script, toutes égales`);
}

function compareNpm(html) {  // chaque paquet et tous ensemble, sur chaque période, recomptés ligne à ligne
  const p = page(html), rows = fs.readFileSync(path.join(ROOT, 'data/npm/downloads.tsv'), 'utf8').trim().split('\n').map(l => l.split('\t'));
  const last = rows[rows.length - 1][0], names = [...new Set(rows.map(r => r[1]))]; let checks = 0;
  assert.deepStrictEqual(p.DATA.find(s => s.id === 'npm').packages.map(k => k.name).sort(), names.sort());
  for (const name of ['', ...names]) for (const days of [14, 30, 90, 365, 0]) {
    const c = p.at('npm', name, days), mine = rows.filter(r => !name || r[1] === name), count = L => p.sum(L.map(r => Number(r[2])));
    const inside = (from, to) => count(mine.filter(r => r[0] > shift(last, -from) && r[0] <= shift(last, -to)));
    assert.deepStrictEqual([c.total, c.period], [count(mine), days ? inside(days, 0) : count(mine)], `npm ${name}, ${days} jours`);
    if (c.before != null) assert.strictEqual(c.before, inside(2 * days, days), `npm ${name}, période d’avant`);
    assert.strictEqual(p.sum(c.daily.map(d => d.v)), c.period);
    checks++;
  }
  console.log(`npm : ${checks} comparaisons avec data/npm, toutes égales`);
}

try {
  compare(fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8'), path.join(ROOT, 'data'), 'vrais relevés');
  compareNpm(fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8'));

  const work = path.join(tmp, 'project');
  for (const d of ['scripts', 'web']) fs.cpSync(path.join(ROOT, d), path.join(work, d), { recursive: true });
  for (const id of ['plugins', 'faust']) {
    const all = fs.readFileSync(path.join(ROOT, 'data', id, 'downloads.tsv'), 'utf8').trim().split('\n').map(l => l.split('\t'));
    const last = all[all.length - 1][0], now = all.filter(r => r[0] === last), out = [];
    for (let w = 0; w < 12; w++) now.forEach((r, i) => {
      const date = shift(last, -9 * w), published = i === 0 ? shift(last, -20) : r[3];
      if (id === 'faust' && published > date) return;           // pas encore publié
      if (i === 0 && published > date) return;                  // le fichier nouveau
      let n = Math.floor(Number(r[5]) * (1 - w * .003 * (1 + i % 7)));
      if (i === 1 && w >= 5) n = Number(r[5]) * 3 + 50 - w;     // le fichier remplacé : son compteur est reparti de 0
      out.push([date, r[1], r[2], published, r[4], n]);
    });
    if (id === 'plugins') for (const [w, n] of [[1, 4], [0, 9]]) out.push([shift(last, -9 * w), 'x/faust-nouveau', 'v1', shift(last, -12), 'Nouveau-macOS.zip', n]);
    const dir = path.join(work, 'data', id); fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(path.join(dir, 'downloads.tsv'), out.map(r => r.join('\t')).sort().join('\n') + '\n');
    fs.copyFileSync(path.join(ROOT, 'data', id, 'traffic.tsv'), path.join(dir, 'traffic.tsv'));
  }
  execFileSync('python3', [path.join(work, 'scripts/build.py')]);
  compare(fs.readFileSync(path.join(work, 'index.html'), 'utf8'), path.join(work, 'data'), 'historique inventé');
  if (process.argv[2]) fs.copyFileSync(path.join(work, 'index.html'), process.argv[2]);  // pour regarder la page avec un historique
} finally { fs.rmSync(tmp, { recursive: true, force: true }); }
