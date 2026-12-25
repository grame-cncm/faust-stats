# faust-stats

Combien de fois mes plugins Faust et Faust lui-même ont été téléchargés sur GitHub, et comment cela évolue, sur une
page web.

![La page, avec les téléchargements de chaque plugin](docs/page.png)

La page est le fichier `index.html`. Il contient tout, chiffres compris : un double-clic l'ouvre, sans serveur ni
connexion. GitHub ne l'affiche pas, il faut cloner le dépôt.

```bash
make open
```

## Mettre à jour

```bash
make update
```

La commande interroge GitHub en une dizaine de secondes, ajoute le relevé du jour à `data/` et refait la page. Il reste à
enregistrer le résultat :

```bash
git add data index.html && git commit -m "Relevé" && git push
```

**La lancer au moins une fois tous les 14 jours.** GitHub efface les visites et les clones au-delà, et il ne donne qu'un
total de téléchargements depuis le début : leur évolution vient seulement des relevés. Un deuxième relevé le même jour
remplace le premier.

Il faut [`gh`](https://cli.github.com), déjà connecté, avec le droit d'écriture sur les dépôts pour lire leurs visites.
Le reste n'utilise que `bash` et Python 3, et `make check` demande Node.

## Lire la page

| Sur la page | Ce que c'est |
| --- | --- |
| Téléchargements | Total des fichiers publiés dans les releases, depuis le début ; en vert, ce qui s'est ajouté sur la période |
| Nouveaux téléchargements par jour | Ce qui sépare deux relevés, divisé par le nombre de jours. Visible à partir du deuxième relevé |
| Visiteurs, pages vues | Les pages du dépôt sur GitHub, pas le site du plugin |
| Clones, sources de clones | Copies du dépôt par `git`, et nombre d'origines distinctes |

- Un téléchargement n'est pas une personne : les robots et les vérifications comptent aussi.
- Un clone vient le plus souvent d'une compilation automatique. Le 13 décembre 2026, 166 sources ont cloné Faust 8 786
  fois : regarder les sources.
- Un visiteur compte une fois par jour et par dépôt. Additionner des jours ou des dépôts compte donc plusieurs fois la
  même personne.
- « Sources et autres » rassemble les fichiers dont le nom ne dit pas le système, surtout les `faust-N.tar.gz`.

L'ensemble, le dépôt et la période choisis sont dans l'adresse de la page, qui peut être mise en signet.

## Ce qu'il y a dedans

| Fichier | Rôle |
| --- | --- |
| `scripts/faust-gh-downloads.sh` | Fait les relevés, et les affiche aussi dans le terminal (`make install` l'installe) |
| `scripts/build.py` | Ajoute les relevés de l'ordinateur à `data/`, puis écrit `index.html` |
| `web/page.html` | La page sans ses chiffres : c'est elle qu'il faut modifier, pas `index.html` |
| `data/plugins/`, `data/faust/` | Tous les relevés, en texte : `downloads.tsv` et `traffic.tsv` |
| `tests/check.cjs` | Compare la page au script, sur les vrais relevés et sur un historique inventé |

Le script garde ses relevés dans `~/.local/share/faust-gh-downloads` et `~/.local/share/faust-gh-downloads-grame`.
`data/` les reçoit et n'en perd aucun, même si ces dossiers disparaissent.

Pour suivre un autre ensemble de dépôts, ajouter une ligne à `SOURCES` dans `scripts/build.py` et un relevé à `update`
dans le `Makefile`. Un nouveau dépôt `faust-*` est pris en compte tout seul dès sa première release.
