#!/usr/bin/env python3
"""Téléchargements des paquets npm d'une organisation, jour par jour, dans data/npm/.

  npm-downloads.py [ORGANISATION]     défaut : grame

  downloads.tsv   jour, paquet, téléchargements (les jours à 0 sont absents)
  packages.tsv    paquet, création, dernière version, sa date, nombre de versions
  versions.tsv    paquet, version, publiée, téléchargements des 7 derniers jours

npm garde les jours passés : un relevé oublié se rattrape. Il ne détaille les versions que sur 7 jours.
Rien n'est écrit si une réponse manque.
"""
import datetime as dt, json, os, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data/npm/')
REGISTRY, API = 'https://registry.npmjs.org/', 'https://api.npmjs.org/'
AGAIN, SPAN = 30, 540  # jours relus à chaque fois, npm pouvant les corriger ; jours par demande (npm en accepte 18 mois)
PAUSE = .3              # secondes entre deux demandes de comptes


def get(url, pause=0):
    """La réponse JSON. npm limite la cadence : une demande à la fois pour ses comptes, et on attend quand il refuse."""
    for wait in (2, 20, 40, 60, None):
        time.sleep(pause)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'npm-downloads'}), timeout=30) as r:
                return json.load(r)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            code = getattr(e, 'code', 500)
            if wait is None or code in (400, 401, 403, 404):
                sys.exit(f'npm-downloads: {url} : {e}')
            if code == 429 and wait > 2:
                print(f'# npm demande de ralentir : {wait} s d\'attente', file=sys.stderr)
            time.sleep(wait)


def days(name, first, last):
    """{jour: téléchargements} de first à last ; npm raccourcit sans le dire une demande trop longue."""
    out = {}
    while first <= last:
        end = min(last, first + dt.timedelta(days=SPAN - 1))
        r = get(f'{API}downloads/range/{first}:{end}/{name}', PAUSE)
        if len(r['downloads']) != (end - first).days + 1:
            sys.exit(f"npm-downloads: {name} : {len(r['downloads'])} jours reçus du {first} au {end}")
        out.update((d['day'], d['downloads']) for d in r['downloads'])
        first = end + dt.timedelta(days=1)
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


def package(name, info, known):
    today, created = dt.datetime.now(dt.timezone.utc).date(), dt.date.fromisoformat(info['time']['created'][:10])
    first = max(created, dt.date.fromisoformat(known) - dt.timedelta(days=AGAIN)) if known else created
    week = get(f"{API}versions/{name.replace('/', '%2F')}/last-week", PAUSE)['downloads']
    latest, dates = info['dist-tags']['latest'], info['time']
    return (days(name, first, today), [name, created, latest, dates[latest][:10], len(info['versions'])],
            sorted([name, v, dates.get(v, '')[:10], n] for v, n in week.items() if n))


def main(org):
    names = sorted(get(f'{REGISTRY}-/org/{org}/package'))
    old = {(d, p): int(n) for d, p, n in read('downloads.tsv')}
    last = {p: max(d for d, q in old if q == p) for p in {p for _, p in old}}
    with ThreadPoolExecutor(5) as pool:
        infos = list(pool.map(lambda n: get(REGISTRY + n.replace('/', '%2F')), names))
    got = [package(n, i, last.get(n)) for n, i in zip(names, infos)]
    for name, (daily, _, _) in zip(names, got):
        old.update({(d, name): n for d, n in daily.items() if n})
    os.makedirs(DIR, exist_ok=True)
    write('downloads.tsv', [(d, p, n) for (d, p), n in sorted(old.items())])
    write('packages.tsv', [g[1] for g in got])
    write('versions.tsv', [v for g in got for v in g[2]])
    end = dt.date.fromisoformat(max(d for d, _ in old))
    print(f'{"PAQUET":32}{"VERSION":10}{"7 JOURS":>10}{"30 JOURS":>10}{"TOTAL":>10}   jusqu\'au {end}')
    for name, _, version, _, _ in (g[1] for g in got):
        since = lambda n: sum(c for (d, p), c in old.items() if p == name and (not n or d > str(end - dt.timedelta(days=n))))
        print(f'{name:32}{version:10}{since(7):10}{since(30):10}{since(0):10}')


if __name__ == '__main__':
    main(*sys.argv[1:2] or ['grame'])
