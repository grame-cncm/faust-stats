#!/usr/bin/env bash
# faust-gh-downloads.sh — telechargements des plugins Faust publies dans les releases GitHub,
# avec un releve par jour pour en voir l'evolution (GitHub ne donne qu'un total depuis le debut).
#
#   faust-gh-downloads.sh [MODE] [DAYS] [DEPOT...]
#
#   MODE
#     table   (defaut) une ligne par depot : telechargements par systeme, total, "+" = ajoutes
#             depuis le releve d'il y a DAYS jours (a defaut le plus ancien) ; vues, visiteurs
#             et clones des 14 derniers jours
#     files   le detail : une ligne par fichier et par version
#     days    l'evolution : une ligne par releve (telechargements, "+") et par jour (vues, clones)
#   DAYS      anciennete du releve de comparaison (table, files)      defaut 7
#   DEPOT     n'afficher que ces depots ("faust-violin" ou "sletz/faust-violin"). Le releve,
#             lui, porte toujours sur tous.
#
# Chaque lancement fait un releve ; il n'en reste qu'un par jour, le dernier. Pour une courbe
# reguliere, le lancer au moins une fois tous les 14 jours : au-dela GitHub efface les vues et
# les clones. Ceux du jour meme arrivent en retard : le releve suivant les corrige. Un clone
# peut venir d'un robot ou d'une compilation autant que d'une personne.
#
# Environnement
#   FAUST_GH_DL_OWNERS    comptes ou organisations, separes par des espaces. Defaut : le compte de gh
#   FAUST_GH_DL_MATCH     expression reguliere des noms de depots              defaut : ^faust-
#   FAUST_GH_DL_SKIP      fichiers qui ne comptent pas (sommes de controle, signatures)
#                         defaut : sha(256|512)|checksums|[.](asc|sig|md5)$
#   FAUST_GH_DL_DIR       les releves : downloads.tsv (date depot version publiee fichier total)
#                         et traffic.tsv (date depot views|clones total uniques)
#                         defaut : ~/.local/share/faust-gh-downloads
#   FAUST_GH_DL_PUBLIC=1  sans les depots prives (des releves a publier)
#   FAUST_GH_DL_TRAFFIC=0 sans les vues ni les clones (il faut les droits d'ecriture sur le depot)
#   FAUST_GH_DL_OFFLINE=1 afficher les releves deja faits, sans interroger GitHub
#
# Limites : un telechargement n'est pas une personne (robots et verifications comptent) ; les
# archives gardees avec les compilations (artifacts) ne sont pas comptees par GitHub.
# Il faut gh, deja connecte (gh auth login).

set -uo pipefail
export LC_ALL=C

TAB=$(printf '\t')
MATCH=${FAUST_GH_DL_MATCH-^faust-}
SKIP=${FAUST_GH_DL_SKIP-sha(256|512)|checksums|[.](asc|sig|md5)\$}
DIR=${FAUST_GH_DL_DIR:-$HOME/.local/share/faust-gh-downloads}
TRAFFIC=${FAUST_GH_DL_TRAFFIC:-1}
OFFLINE=${FAUST_GH_DL_OFFLINE:-0}
PRIVACY=null; [ "${FAUST_GH_DL_PUBLIC:-0}" = 0 ] || PRIVACY=PUBLIC
DL=$DIR/downloads.tsv
TR=$DIR/traffic.tsv

die() { printf 'faust-gh-downloads: %s\n' "$*" >&2; exit 1; }
say() { printf '# %s\n' "$*" >&2; }

MODE=table
case "${1:-}" in
    -h|--help|help) awk 'NR > 1 && !/^#/ { exit } NR > 1 { sub(/^# ?/, ""); print }' "$0"; exit 0 ;;
    table|files|days) MODE=$1; shift ;;
esac
DAYS=7
case "${1:-}" in ''|*[!0-9]*) ;; *) DAYS=$1; shift ;; esac
ONLY=
for r in "$@"; do
    case "$r" in -*) die "option inconnue : $r (voir --help)" ;; esac
    ONLY="$ONLY $r"
done

mkdir -p "$DIR" || die "impossible de creer $DIR"
W=$(mktemp -d "${TMPDIR:-/tmp}/faust-gh-dl.XXXXXX") || exit 1
trap 'rm -rf "$W"' EXIT
trap 'exit 130' INT TERM
TODAY=$(date +%F)

# --- Releve -----------------------------------------------------------------------------------

# Les noms des depots d'un compte ou d'une organisation, prives compris sauf avec FAUST_GH_DL_PUBLIC=1
list_repos() {  # OWNER
    gh api graphql --paginate -f owner="$1" -F privacy=$PRIVACY -f query='
      query($owner: String!, $privacy: RepositoryPrivacy, $endCursor: String) {
        repositoryOwner(login: $owner) {
          repositories(first: 100, after: $endCursor, ownerAffiliations: OWNER, privacy: $privacy) {
            pageInfo { hasNextPage endCursor }
            nodes { nameWithOwner }
          }
        }
      }' --jq '.data.repositoryOwner.repositories.nodes[].nameWithOwner'
}

slug() { printf '%s' "$1" | tr / _; }

# Les fichiers des releases publiees d'un depot : depot version date fichier telechargements
read_downloads() {  # OWNER/REPO
    gh api --paginate "repos/$1/releases?per_page=100" --jq '.[] | select(.draft | not) | . as $v | .assets[]
        | ["'"$1"'", $v.tag_name, $v.published_at[0:10], .name, .download_count] | @tsv' \
        > "$W/dl.$(slug "$1")" || printf '%s\n' "$1" >> "$W/failed"
}

# Vues et clones des 14 derniers jours : une ligne "T" pour le total, puis une par jour. Rien si GitHub les
# refuse : il repond alors par un message, que gh ecrit au meme endroit que les chiffres
read_traffic() {  # OWNER/REPO views|clones
    gh api "repos/$1/traffic/$2" --jq '"T\t\(.count)\t\(.uniques)", (.'"$2"'[] | "\(.timestamp[0:10])\t\(.count)\t\(.uniques)")' \
        2>/dev/null | awk -F'\t' -v OFS='\t' -v r="$1" -v k="$2" 'NF == 3 && $1 ~ /^(T|[0-9]+-[0-9]+-[0-9]+)$/ { print $1, r, k, $2, $3 }' > "$W/tr.$(slug "$1").$2"
}

# Remplace dans FICHIER les lignes de memes cles (les N premieres colonnes) que NOUVEAU
merge() {  # N FICHIER NOUVEAU
    [ -f "$2" ] || : > "$2"
    awk -F'\t' -v n="$1" '
        function key(  i, k) { k = $1; for (i = 2; i <= n; i++) k = k FS $i; return k }
        FILENAME == ARGV[1] { new[key()] = 1; print; next }
        !(key() in new)' "$3" "$2" | sort -t "$TAB" -k1,1 -k2,2 -k3,3 > "$W/merged" &&
        cp "$W/merged" "$2.new" && mv -f "$2.new" "$2"
}

if [ "$OFFLINE" = 0 ]; then
    command -v gh >/dev/null 2>&1 || die "il faut gh (https://cli.github.com)"
    OWNERS=${FAUST_GH_DL_OWNERS:-}
    [ -n "$OWNERS" ] || OWNERS=$(gh api user --jq .login) || die "gh n'est pas connecte (gh auth login)"
    : > "$W/repos"
    for o in $OWNERS; do
        list_repos "$o" >> "$W/repos" || die "lecture de $o impossible, aucun releve ecrit"
    done
    n=0
    for r in $(awk -v m="$MATCH" '{ s = $0; sub(/^.*\//, "", s) } s ~ m' "$W/repos"); do
        read_downloads "$r" &
        n=$((n + 1)); [ $((n % 10)) = 0 ] && wait
    done
    wait
    [ ! -s "$W/failed" ] || die "lecture impossible : $(tr '\n' ' ' < "$W/failed"): aucun releve ecrit"
    cat "$W"/dl.* 2>/dev/null | awk -v d="$TODAY" '{ print d "\t" $0 }' > "$W/today"
    [ -s "$W/today" ] || die "aucune release avec des fichiers chez $OWNERS (depots $MATCH)"
    # La cle est date + depot : un depot releve deux fois dans la journee garde le dernier releve
    merge 2 "$DL" "$W/today" || die "ecriture de $DL impossible"

    if [ "$TRAFFIC" != 0 ]; then
        n=0
        for r in $(cut -f2 "$W/today" | sort -u); do
            read_traffic "$r" views &
            read_traffic "$r" clones &
            n=$((n + 1)); [ $((n % 6)) = 0 ] && wait
        done
        wait
        cat "$W"/tr.* | awk -F'\t' '$1 == "T"' > "$W/totals"
        cat "$W"/tr.* | awk -F'\t' '$1 != "T"' > "$W/perday"
        refused=
        for r in $(cut -f2 "$W/today" | sort -u); do
            { [ -s "$W/tr.$(slug "$r").views" ] && [ -s "$W/tr.$(slug "$r").clones" ]; } || refused="$refused $r"
        done
        [ -z "$refused" ] || say "vues et clones illisibles, il faut le droit d'ecriture :$refused"
        [ -s "$W/perday" ] && { merge 3 "$TR" "$W/perday" || die "ecriture de $TR impossible"; }
    fi
fi
[ -s "$DL" ] || die "aucun releve dans $DIR"
[ -f "$TR" ] || : > "$TR"
[ -f "$W/totals" ] || : > "$W/totals"

# --- Affichage --------------------------------------------------------------------------------

# Aligne des colonnes separees par des tabulations : L premieres a gauche, les autres a droite
align() {  # L
    awk -F'\t' -v left="$1" '
        { for (i = 1; i <= NF; i++) { c[NR, i] = $i; if (length($i) > w[i]) w[i] = length($i) } if (NF > nf) nf = NF }
        END { for (r = 1; r <= NR; r++) { s = ""
                for (i = 1; i <= nf; i++) s = s sprintf((i <= left ? "%-" : "%") w[i] "s", c[r, i]) (i < nf ? "  " : "")
                sub(/ +$/, "", s); print s } }'
}

# Les lignes des depots demandes (tous par defaut) : la colonne 2 est "compte/depot"
wanted() {
    awk -F'\t' -v only="$ONLY" 'BEGIN { n = split(only, a, " "); for (i = 1; i <= n; i++) w[a[i]] = 1 }
        { s = $2; sub(/^.*\//, "", s) } !n || ($2 in w) || (s in w)' "$1"
}
wanted "$DL" | awk -F'\t' -v skip="$SKIP" 'skip == "" || tolower($5) !~ skip' > "$W/dl"
wanted "$TR" > "$W/tr"
[ -s "$W/dl" ] || die "aucun fichier releve pour$ONLY"

LAST=$(cut -f1 "$DL" | tail -1)
# Le releve de comparaison : le dernier qui a au moins DAYS jours, sinon le plus ancien
LIMIT=$(date -j -v-"$DAYS"d -f %F "$LAST" +%F 2>/dev/null || date -d "$LAST - $DAYS days" +%F) || exit 1
BASE=$(cut -f1 "$DL" | sort -u | awk -v l="$LIMIT" -v last="$LAST" '$1 < last { if (first == "") first = $1; if ($1 <= l) b = $1 }
    END { print (b == "" ? first : b) }') || exit 1

# Ce que chaque releve ajoute au precedent, fichier par fichier. Un compteur qui baisse est celui
# d'un fichier remplace : il est reparti de 0. Un fichier inconnu du releve precedent compte en
# entier s'il a ete publie depuis, pour rien sinon (depot suivi depuis peu).
#   date depot version publiee fichier total ajout ("-" au premier releve)
awk -F'\t' -v OFS='\t' '
    $1 != d { before = d; d = $1 }
    { f = $2 FS $3 FS $5; c = $6
      if (before == "") a = "-"
      else if (f in prev) a = (c >= prev[f] ? c - prev[f] : c)
      else a = ($4 >= before ? c : 0)
      prev[f] = c; print $0, a }' "$W/dl" > "$W/inc" || exit 1

case "$MODE" in
table)
    # Un depot sans releve le dernier jour (compte retire de FAUST_GH_DL_OWNERS) n'est pas affiche
    awk -F'\t' -v OFS='\t' -v last="$LAST" -v base="$BASE" '
        function sys(n) { n = tolower(n)
            if (n ~ /mac|osx|darwin|\.dmg$|\.pkg$/) return 1
            if (n ~ /win|\.exe$|\.msi$/) return 2
            if (n ~ /linux|ubuntu|debian|fedora|\.deb$|\.rpm$|\.appimage$/) return 3
            return 4 }
        function show(x) { return (x == "" ? "-" : x) }
        FILENAME == ARGV[1] { if ($3 == "views") { v[$2] = $4; u[$2] = $5 } else k[$2] = $4; next }
        { if ($1 > base && base != "") add[$2] += $7 }
        $1 == last { s = sys($5); n[$2, s] += $6; t[$2] += $6; if (!(($2, $3) in seen)) { seen[$2, $3] = 1; ver[$2]++ } }
        END { for (r in t) print r, ver[r], show(n[r, 1]), show(n[r, 2]), show(n[r, 3]), show(n[r, 4]), t[r],
                (base == "" ? "-" : "+" (add[r] + 0)), show(v[r]), show(u[r]), show(k[r]) }' "$W/totals" "$W/inc" |
        sort -t "$TAB" -k7,7nr -k1,1 > "$W/rows" || exit 1
    { printf 'DEPOT\tVERSIONS\tMACOS\tWINDOWS\tLINUX\tAUTRES\tTOTAL\t+\tVUES\tVISITEURS\tCLONES\n'
      cat "$W/rows"
      awk -F'\t' -v OFS='\t' '{ for (i = 2; i <= NF; i++) { x = $i; sub(/^\+/, "", x); if (x != "-") { s[i] += x; ok[i] = 1 } } nf = NF }
        END { printf "TOTAL"; for (i = 2; i <= nf; i++) printf "\t%s", (ok[i] ? (i == 8 ? "+" : "") s[i] : "-"); print "" }' "$W/rows"
    } | align 1 || exit 1
    ;;
files)
    { printf 'DEPOT\tVERSION\tPUBLIEE\tFICHIER\tTOTAL\t+\n'
      awk -F'\t' -v OFS='\t' -v last="$LAST" -v base="$BASE" '
        { f = $2 FS $3 FS $5; if ($1 > base && base != "") add[f] += $7 }
        $1 == last { print $2, $3, $4, $5, $6, (base == "" ? "-" : "+" (add[f] + 0)) }' "$W/inc" |
        sort -t "$TAB" -k1,1 -k3,3r -k2,2r -k4,4
    } | align 4 || exit 1
    ;;
days)
    { printf 'DATE\tTOTAL\t+\tVUES\tCLONES\n'
      awk -F'\t' -v OFS='\t' '
        FILENAME == ARGV[1] { if ($3 == "views") v[$1] += $4; else k[$1] += $4; day[$1] = 1; next }
        { t[$1] += $6; day[$1] = 1; if ($7 == "-") a[$1] = "-"; else a[$1] += $7 }
        END { for (d in day) print d, ((d in t) ? t[d] : "-"), ((!(d in t) || a[d] == "-") ? "-" : "+" a[d]), ((d in v) ? v[d] : "-"), ((d in k) ? k[d] : "-") }' \
        "$W/tr" "$W/inc" | sort
    } | align 1 || exit 1
    ;;
esac

if [ "$MODE" != days ]; then
    if [ -n "$BASE" ]; then say "releve du $LAST ; \"+\" : depuis le releve du $BASE"
    else say "releve du $LAST, le premier : \"+\" apparaitra a partir d'un prochain jour"; fi
fi
[ "$MODE" = table ] && [ -s "$W/totals" ] && say "vues, visiteurs et clones : 14 derniers jours"
exit 0
