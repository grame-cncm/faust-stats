#!/usr/bin/env python3
"""Écrit index.html : web/page.html avec les relevés de data/ (GitHub, npm, Powered by Faust).

  build.py           refait index.html
  build.py --check   ne change rien ; échoue si index.html ne correspond pas à data/
"""
import datetime as dt, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES = [  # dossier de data/, nom affiché, dépôt montré à l'ouverture ('' : tous)
    ('plugins', 'Plugins', ''),
    ('faust', 'Faust', 'grame-cncm/faust'),
]
SKIP = re.compile(r'sha(256|512)|checksums|[.](asc|sig|md5)$')
SYSTEMS = [('mac', re.compile(r'mac|osx|darwin|\.dmg$|\.pkg$')), ('win', re.compile(r'win|\.exe$|\.msi$')),
           ('lin', re.compile(r'linux|ubuntu|debian|fedora|\.deb$|\.rpm$|\.appimage$'))]  # comme dans le script


def rows(path, columns):
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf8') as f:
        lines = [l.rstrip('\n').split('\t') for l in f if l.strip()]
    for l in lines:
        if len(l) != columns:
            sys.exit(f'{path} : ligne de {len(l)} colonnes au lieu de {columns} : {l}')
        if path.endswith(('downloads.tsv', 'traffic.tsv', 'stars.tsv', 'projects.tsv')) and not re.fullmatch(r'\d{4}-\d\d-\d\d', l[0]):
            sys.exit(f'{path} : ligne sans date : {l}')
    return lines


def system(name):
    n = name.lower()
    return next((k for k, r in SYSTEMS if r.search(n)), 'oth')


def source(key, name, start):
    d = f'{ROOT}/data/{key}/'
    downloads, traffic = rows(d + 'downloads.tsv', 6), rows(d + 'traffic.tsv', 5)
    readings = sorted({r[0] for r in downloads})
    at = {r: i for i, r in enumerate(readings)}
    files = {}
    for date, repo, tag, published, file, count in downloads:
        if SKIP.search(file.lower()):
            continue
        f = files.setdefault((repo, tag, file), dict(repo=repo, tag=tag, date=published, file=file, sys=system(file), n=[None] * len(readings)))
        f['n'][at[date]] = int(count)
    days = {}
    for date, repo, kind, count, uniques in traffic:
        if readings and date >= readings[-1]:
            continue  # le jour du relevé n'est pas fini
        i = 0 if kind == 'views' else 2
        days.setdefault((date, repo), [0, 0, 0, 0])[i:i + 2] = int(count), int(uniques)
    return dict(id=key, name=name, start=start, readings=readings,
                files=[files[k] for k in sorted(files)], traffic=[[*k, *v] for k, v in sorted(days.items())])


def npm():
    d = f'{ROOT}/data/npm/'
    counts = {}
    for day, name, n in rows(d + 'downloads.tsv', 3):
        counts.setdefault(name, {})[dt.date.fromisoformat(day)] = int(n)
    if not counts:
        return []
    first, last = min(min(c) for c in counts.values()), max(max(c) for c in counts.values())
    packages = []
    for name, created, version, date, versions in rows(d + 'packages.tsv', 5):
        c = counts.get(name, {last: 0})
        packages.append(dict(name=name, version=version, date=date, versions=int(versions), at=(min(c) - first).days,
                             n=[c.get(min(c) + dt.timedelta(days=i), 0) for i in range((last - min(c)).days + 1)]))
    return [dict(id='npm', name='npm', start='', first=str(first), count=(last - first).days + 1, packages=packages,
                 versions=[[p, v, date, int(n)] for p, v, date, n in rows(d + 'versions.tsv', 4)])]


def pbf():
    """Les projets de Powered by Faust sur GitHub : leurs étoiles à chaque relevé, leur activité au dernier."""
    d = f'{ROOT}/data/pbf/'
    stars, projects = rows(d + 'stars.tsv', 3), rows(d + 'projects.tsv', 9)
    if not projects:
        return []
    readings = sorted({r[0] for r in stars})
    at, n = {r: i for i, r in enumerate(readings)}, {}
    for date, repo, count in stars:
        n.setdefault(repo, [None] * len(readings))[at[date]] = int(count)
    out = [dict(a=a, name=name, cat=cat, repo=repo, state=state, pushed=pushed, release=release,
                w=[int(x) for x in weeks.split(',')] if weeks else [], s=n.get(repo, [None] * len(readings)))
           for _, a, name, cat, repo, state, pushed, release, weeks in projects]
    return [dict(id='pbf', name='Powered by Faust', start='', readings=readings, date=projects[0][0], projects=out)]


def page():
    data = json.dumps([source(*s) for s in SOURCES] + npm() + pbf(), ensure_ascii=False, separators=(',', ':'))
    with open(f'{ROOT}/web/page.html', encoding='utf8') as f:
        template = f.read()
    assert template.count('@@DATA@@') == 1
    return template.replace('@@DATA@@', data.replace('<', '\\u003c'))


if __name__ == '__main__':
    if '--check' in sys.argv:
        with open(f'{ROOT}/index.html', encoding='utf8') as f:
            sys.exit(0 if f.read() == page() else "index.html ne correspond pas à data/ et web/page.html : lancer make")
    with open(f'{ROOT}/index.html.new', 'w', encoding='utf8') as f:
        f.write(page())
    os.replace(f'{ROOT}/index.html.new', f'{ROOT}/index.html')
    for s in (source(*s) for s in SOURCES):
        print(f"{s['name']} : {sum(f['n'][-1] or 0 for f in s['files'])} téléchargements, {len(s['readings'])} relevé(s), "
              f"dernier le {s['readings'][-1] if s['readings'] else '-'}, visites jusqu'au {s['traffic'][-1][0] if s['traffic'] else '-'}")
    for s in npm():
        print(f"npm : {sum(sum(p['n']) for p in s['packages'])} téléchargements, {len(s['packages'])} paquets, "
              f"jusqu'au {dt.date.fromisoformat(s['first']) + dt.timedelta(days=s['count'] - 1)}")
    for s in pbf():
        P = s['projects']
        print(f"Powered by Faust : {len(P)} projets sur GitHub, {sum(1 for p in P if any(p['w']))} actifs sur 26 semaines, "
              f"{len(s['readings'])} relevé(s) des étoiles, dernier le {s['date']}")
