#!/usr/bin/env python3
"""Activité des projets de la page Powered by Faust qui sont sur GitHub, dans data/pbf/.

  pbf-activity.py            lit la page sur GitHub (faustwebsite, branche master)
  PBF_PAGE=chemin|url ...    lit une autre copie de la page

  stars.tsv      jour, dépôt, étoiles : un relevé de plus à chaque fois (un second le même jour remplace le premier)
  projects.tsv   jour, ancre, projet, catégorie, dépôt, état, dernier push, dernière release, commits par semaine
                 (26 nombres, de la plus ancienne semaine à celle du relevé) : réécrit à chaque relevé

L'état est ok, archived (archivé sur GitHub), renamed (le lien de la page mène à un autre nom) ou missing (le dépôt
ne répond plus). Il faut gh, connecté : le jeton d'un workflow suffit, ce sont des données publiques.
Rien n'est écrit si une réponse manque.
"""
import datetime as dt, json, os, re, subprocess, sys, time, unicodedata, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = f'{ROOT}/data/pbf/'
PAGE = 'https://raw.githubusercontent.com/grame-cncm/faustwebsite/master/mkdocs/docs/community/powered-by-faust.md'
FIRST, LAST = '## Hardware and embedded', '## Archive'  # les catégories vont de l'une à l'autre
WEEKS, BATCH = 26, 10
REPO = re.compile(r'https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)')
NOT_OWNERS = {'orgs', 'sponsors', 'topics', 'features', 'marketplace', 'settings', 'apps'}


def slug(text, seen):
    """L'ancre que mkdocs donne au titre (python-markdown, toc), avec _1, _2... pour un titre déjà vu."""
    text = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'<[^>]+>', '', text)
    text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode()
    s = re.sub(r'[-\s]+', '-', re.sub(r'[^\w\s-]', '', text).strip().lower())
    out, n = s, 0
    while out in seen:
        n += 1
        out = f'{s}_{n}'
    seen.add(out)
    return out


COMMON = {'faust', 'the', 'and', 'for', 'with', 'dsp', 'plugin', 'plugins', 'board', 'boards', 'platform', 'based'}


def repo_of(name, heading, text):
    """Le dépôt du projet : celui du titre, sinon le lien « source », sinon un lien du paragraphe vers un dépôt qui
    porte un mot du nom du projet (un paragraphe cite aussi les outils dont le projet se sert). Les liens vers
    grame-cncm/faust montrent un fichier de Faust, pas le projet : ils ne comptent pas."""
    def ok(m):
        return m and m.group(1).lower() not in NOT_OWNERS and (m.group(1).lower(), m.group(2).lower()) != ('grame-cncm', 'faust')
    def named(m):
        words = {w for w in re.findall(r'[a-z0-9]{3,}', name.lower()) if w not in COMMON}
        where = re.sub(r'[^a-z0-9]', '', (m.group(1) + m.group(2)).lower())
        return m.group(1).lower() != 'grame-cncm' and any(w in where for w in words)
    source = re.search(r'\[source\]\((https://github\.com/[^)]+)\)', text)
    for m in [REPO.search(heading), REPO.search(source.group(1)) if source else None]:
        if ok(m):
            return f'{m.group(1)}/{re.sub(r"[.]git$", "", m.group(2))}'
    for m in REPO.finditer(text):
        if ok(m) and named(m):
            return f'{m.group(1)}/{re.sub(r"[.]git$", "", m.group(2))}'
    return None


def entries(md):
    """[ancre, projet, catégorie, dépôt ou None] pour chaque ### et #### des catégories, sauf les titres de groupe."""
    seen, out, category, inside = set(), [], None, False
    blocks = re.split(r'\n(?=#{1,6} )', md)
    for i, b in enumerate(blocks):
        head, _, text = b.partition('\n')
        m = re.match(r'(#{1,6}) (.*)', head)
        if not m:
            continue
        level, title = len(m.group(1)), m.group(2).strip()
        anchor = slug(title, seen)
        if level == 2:
            inside = inside or head.startswith(FIRST)
            if head.startswith(LAST):
                inside = False
            category = title
            continue
        if not inside or level not in (3, 4):
            continue
        name = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', title)
        group = level == 3 and i + 1 < len(blocks) and blocks[i + 1].startswith('#### ') and not REPO.search(head)
        if not group:
            out.append([anchor, name, category, repo_of(name, head, text)])
    return out


def read(name):
    if not os.path.exists(DIR + name):
        return []
    with open(DIR + name, encoding='utf8') as f:
        return [l.rstrip('\n').split('\t') for l in f if l.strip()]


def write(name, rows):
    with open(DIR + name + '.new', 'w', encoding='utf8') as f:
        f.writelines('\t'.join(map(str, r)) + '\n' for r in rows)
    os.replace(DIR + name + '.new', DIR + name)


def graphql(query):
    """Les données, ou None quand GitHub n'a pas répondu à temps (502, 504) : la demande est alors coupée en deux."""
    r = subprocess.run(['gh', 'api', 'graphql', '-f', 'query=' + query], capture_output=True, text=True)
    if re.search(r'HTTP 50[234]|timeout|timed out', r.stderr + r.stdout, re.I) and '"data"' not in r.stdout:
        return None
    try:
        d = json.loads(r.stdout)
    except json.JSONDecodeError:
        sys.exit(f'pbf-activity: gh api graphql : {r.stderr.strip() or r.stdout[:200]}')
    bad = [e for e in d.get('errors', []) if e.get('type') != 'NOT_FOUND']
    if bad or 'data' not in d:
        sys.exit(f"pbf-activity: GitHub : {(bad or [{'message': r.stderr.strip()}])[0]['message']}")
    return d['data']


def activity(repos, now):
    """{dépôt: réponse de GitHub ou None}, 26 fenêtres de 7 jours qui finissent au moment du relevé."""
    edges = [now - dt.timedelta(weeks=WEEKS - k) for k in range(WEEKS + 1)]
    iso = lambda t: t.strftime('%Y-%m-%dT%H:%M:%SZ')
    hist = ' '.join(f'w{k}:history(since:"{iso(edges[k])}",until:"{iso(edges[k + 1])}"){{totalCount}}' for k in range(WEEKS))
    out, todo = {}, [repos[i:i + BATCH] for i in range(0, len(repos), BATCH)]
    while todo:
        chunk = todo.pop()
        q = 'query{' + ''.join(
            f'r{j}:repository(owner:{json.dumps(r.split("/")[0])},name:{json.dumps(r.split("/")[1])})'
            f'{{nameWithOwner stargazerCount pushedAt isArchived latestRelease{{publishedAt}}'
            f'defaultBranchRef{{target{{... on Commit{{{hist}}}}}}}}}' for j, r in enumerate(chunk)) + '}'
        for wait in (0, 5, 20):
            time.sleep(wait)
            d = graphql(q)
            if d is not None or len(chunk) > 1:
                break
        if d is None and len(chunk) > 1:
            todo += [chunk[:len(chunk) // 2], chunk[len(chunk) // 2:]]
            continue
        if d is None:
            sys.exit(f'pbf-activity: GitHub ne répond pas pour {chunk[0]}')
        out.update((r, d.get(f'r{j}')) for j, r in enumerate(chunk))
    return out


def main():
    source = os.environ.get('PBF_PAGE', PAGE)
    if re.match(r'https?://', source):
        with urllib.request.urlopen(urllib.request.Request(source, headers={'User-Agent': 'pbf-activity'}), timeout=30) as r:
            md = r.read().decode('utf8')
    else:
        with open(source, encoding='utf8') as f:
            md = f.read()
    found = entries(md)
    if len(found) < 100:
        sys.exit(f'pbf-activity: {len(found)} projets seulement dans {source} : la page a-t-elle changé de forme ?')
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    today = str(now.date())
    repos = sorted({e[3] for e in found if e[3]}, key=str.lower)
    got = activity(repos, now)
    projects, stars = [], {}
    for anchor, name, category, repo in found:
        if not repo:
            continue
        v = got[repo]
        if not v:
            projects.append([today, anchor, name, category, repo, 'missing', '-', '-', ''])
            continue
        weeks = [v['defaultBranchRef']['target'][f'w{k}']['totalCount'] if v['defaultBranchRef'] else 0 for k in range(WEEKS)]
        state = 'archived' if v['isArchived'] else 'renamed' if v['nameWithOwner'].lower() != repo.lower() else 'ok'
        release = (v['latestRelease'] or {}).get('publishedAt') or '-'
        projects.append([today, anchor, name, category, repo, state, v['pushedAt'][:10] if v['pushedAt'] else '-', release[:10], ','.join(map(str, weeks))])
        stars[repo] = v['stargazerCount']
    os.makedirs(DIR, exist_ok=True)
    old = [r for r in read('stars.tsv') if r[0] != today]
    write('stars.tsv', sorted(old + [[today, r, n] for r, n in stars.items()], key=lambda r: (r[0], r[1].lower())))
    write('projects.tsv', projects)
    live =sum(1 for p in projects if p[8] and sum(map(int, p[8].split(','))))
    print(f'Powered by Faust : {len(found)} projets, {len(projects)} sur GitHub ({len(repos)} dépôts), '
          f'{live} actifs sur {WEEKS} semaines, {sum(1 for p in projects if p[5] == "missing")} introuvables, '
          f'{sum(1 for p in projects if p[5] == "renamed")} renommés')
    for p in projects:
        if p[5] in ('missing', 'renamed'):
            print(f'  {p[5]:8} {p[2]} ({p[4]})' + (f' -> {got[p[4]]["nameWithOwner"]}' if p[5] == 'renamed' else ''))


if __name__ == '__main__':
    main()
