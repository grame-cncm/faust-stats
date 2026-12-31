// Les chiffres de la page contre ceux de faust-gh-downloads.sh, sur les vrais relevés puis sur un
// historique inventé (compteurs qui montent, un fichier remplacé, un fichier et un dépôt nouveaux) ;
// ceux de Powered by Faust contre data/pbf, avec aussi un historique d'étoiles inventé.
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
  const api = new Function('document', 'location', js + ';return { DATA, read, compute, computeNpm, computePbf, group, sum };')({ getElementById: () => ({ textContent: data }) }, location);
  return { ...api, at: (set, repo, days) => { location.hash = '#' + new URLSearchParams({ set, repo, days }); api.read(); return set === 'npm' ? api.computeNpm() : set === 'pbf' ? api.computePbf() : api.compute(); } };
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

function comparePbf(html, dataDir, name) {  // chaque catégorie et chaque période, recomptées depuis data/pbf
  const p = page(html), tsv = f => fs.readFileSync(path.join(dataDir, 'pbf', f), 'utf8').trim().split('\n').map(l => l.split('\t'));
  const projects = tsv('projects.tsv'), stars = tsv('stars.tsv'), R = [...new Set(stars.map(r => r[0]))].sort(), last = R[R.length - 1];
  const count = (d, repo) => { const r = stars.find(s => s[0] === d && s[1] === repo); return r ? Number(r[2]) : null; };
  const cats = [...new Set(projects.map(r => r[3]))]; let checks = 0;
  assert.strictEqual(p.DATA.find(s => s.id === 'pbf').projects.length, projects.length);
  for (const cat of ['', ...cats]) for (const days of [14, 30, 90, 365, 0]) {
    const c = p.at('pbf', cat, days), mine = projects.filter(r => !cat || r[3] === cat);
    const older = R.slice(0, -1), limit = days ? shift(last, -days) : R[0], base = older.filter(d => d <= limit).pop() || older[0];
    assert.strictEqual(c.base || undefined, base, `${name}, relevé de base, ${cat || 'tout'}, ${days} jours`);
    mine.forEach((r, i) => {
      const w = r[8] ? r[8].split(',').map(Number) : [], q = c.projects[i], now = count(last, r[4]), then = base ? count(base, r[4]) : null;
      assert.deepStrictEqual([q.a, q.weeks, q.commits, q.stars ?? null, q.gained],
        [r[1], w.filter(n => n).length, p.sum(w), now, now != null && then != null ? now - then : null], `${name}, ${r[2]}, ${days} jours`);
      checks++;
    });
    const repos = [...new Set(mine.filter(r => r[5] !== 'missing').map(r => r[4].toLowerCase()))];
    const total = d => p.sum(repos.map(x => count(d, stars.find(s => s[1].toLowerCase() === x)?.[1]) || 0));
    assert.strictEqual(c.stars, total(last), `${name}, étoiles de ${cat || 'tout'}`);
    // un dépôt qui n'était pas encore relevé au relevé de base ne gagne rien : il vient d'entrer sur la page
    const both = d => p.sum(repos.map(x => stars.find(s => s[1].toLowerCase() === x)?.[1]).filter(r => r && count(base, r) != null && count(last, r) != null).map(r => count(d, r)));
    if (base) assert.strictEqual(c.gained, both(last) - both(base), `${name}, étoiles gagnées, ${cat || 'tout'}, ${days} jours`);
  }
  console.log(`${name}, Powered by Faust : ${checks} comparaisons avec data/pbf, toutes égales`);
}

try {
  compare(fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8'), path.join(ROOT, 'data'), 'vrais relevés');
  compareNpm(fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8'));
  if (fs.existsSync(path.join(ROOT, 'data/pbf/projects.tsv'))) comparePbf(fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8'), path.join(ROOT, 'data'), 'vrais relevés');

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
  if (fs.existsSync(path.join(ROOT, 'data/pbf/projects.tsv'))) {  // des étoiles qui montent, baissent, un dépôt qui apparaît
    const dir = path.join(work, 'data', 'pbf'); fs.mkdirSync(dir, { recursive: true });
    fs.copyFileSync(path.join(ROOT, 'data/pbf/projects.tsv'), path.join(dir, 'projects.tsv'));
    const all = fs.readFileSync(path.join(ROOT, 'data/pbf/stars.tsv'), 'utf8').trim().split('\n').map(l => l.split('\t'));
    const last = all[all.length - 1][0], now = all.filter(r => r[0] === last), out = [];
    for (let w = 0; w < 8; w++) now.forEach((r, i) => {
      if (i % 11 === 3 && w >= 2) return;                       // pas encore relevé
      out.push([shift(last, -10 * w), r[1], Math.max(0, Number(r[2]) - w * (i % 5) + (i % 13 === 0 ? w : 0))]);
    });
    fs.writeFileSync(path.join(dir, 'stars.tsv'), out.map(r => r.join('\t')).sort().join('\n') + '\n');
  }
  execFileSync('python3', [path.join(work, 'scripts/build.py')]);
  compare(fs.readFileSync(path.join(work, 'index.html'), 'utf8'), path.join(work, 'data'), 'historique inventé');
  if (fs.existsSync(path.join(ROOT, 'data/pbf/projects.tsv'))) comparePbf(fs.readFileSync(path.join(work, 'index.html'), 'utf8'), path.join(work, 'data'), 'historique inventé');
  if (process.argv[2]) fs.copyFileSync(path.join(work, 'index.html'), process.argv[2]);  // pour regarder la page avec un historique
} finally { fs.rmSync(tmp, { recursive: true, force: true }); }
