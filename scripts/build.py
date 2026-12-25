#!/usr/bin/env python3
"""Rassemble les relevés de faust-gh-downloads.sh dans data/, puis écrit index.html.

  build.py           data/ reçoit les relevés de cet ordinateur, index.html est refait
  build.py --check   ne change rien ; échoue si index.html ne correspond pas à data/

data/ est la mémoire du projet : un relevé qui y est entré n'en sort plus, même si les fichiers de cet
ordinateur sont perdus. GitHub, lui, ne garde ni l'évolution des téléchargements, ni les visites de
plus de 14 jours.
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.path.expanduser('~/.local/share/')
SOURCES = [  # dossier de data/, relevés de cet ordinateur, nom affiché, dépôt montré à l'ouverture ('' : tous)
    ('plugins', HOME + 'faust-gh-downloads', 'Mes plugins', ''),
    ('faust', HOME + 'faust-gh-downloads-grame', 'Faust', 'grame-cncm/faust'),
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
    return lines


def merge_downloads(*paths):
    """date dépôt version publiée fichier total. Un dépôt relevé deux fois le même jour : le relevé le plus élevé."""
    best = {}
    for p in paths:
        readings = {}
        for r in rows(p, 6):
            readings.setdefault((r[0], r[1]), []).append(r)
        for k, v in readings.items():
            if k not in best or sum(int(r[5]) for r in v) >= sum(int(r[5]) for r in best[k]):
                best[k] = v
    return sorted(r for v in best.values() for r in v)


def merge_traffic(*paths):
    """date dépôt views|clones total uniques. Un jour se complète d'un relevé à l'autre : le total le plus élevé."""
    best = {}
    for p in paths:
        for r in rows(p, 5):
            k = tuple(r[:3])
            if k not in best or int(r[3]) >= int(best[k][3]):
                best[k] = r
    return sorted(best.values())


def write(path, text):
    with open(path + '.new', 'w', encoding='utf8') as f:
        f.write(text)
    os.replace(path + '.new', path)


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


def page():
    data = json.dumps([source(k, n, s) for k, _, n, s in SOURCES], ensure_ascii=False, separators=(',', ':'))
    with open(f'{ROOT}/web/page.html', encoding='utf8') as f:
        template = f.read()
    assert template.count('@@DATA@@') == 1
    return template.replace('@@DATA@@', data.replace('<', '\\u003c'))


if __name__ == '__main__':
    if '--check' in sys.argv:
        with open(f'{ROOT}/index.html', encoding='utf8') as f:
            sys.exit(0 if f.read() == page() else "index.html ne correspond pas à data/ et web/page.html : lancer make")
    for key, local, _, _ in SOURCES:
        d = f'{ROOT}/data/{key}/'
        os.makedirs(d, exist_ok=True)
        for name, merge in (('downloads.tsv', merge_downloads), ('traffic.tsv', merge_traffic)):
            write(d + name, ''.join('\t'.join(r) + '\n' for r in merge(d + name, f'{local}/{name}')))
    write(f'{ROOT}/index.html', page())
    for s in (source(k, n, st) for k, _, n, st in SOURCES):
        print(f"{s['name']} : {sum(f['n'][-1] or 0 for f in s['files'])} téléchargements, {len(s['readings'])} relevé(s), "
              f"dernier le {s['readings'][-1] if s['readings'] else '-'}")
