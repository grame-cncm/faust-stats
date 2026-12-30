# faust-stats

How many times Faust, the Faust plugins of [sletz](https://github.com/sletz) and the
[`@grame`](https://www.npmjs.com/org/grame) npm packages were downloaded, and how this changes over time; and which
projects of [Powered by Faust](https://faust.grame.fr/community/powered-by-faust/) are the most active.

**The page: <https://grame-cncm.github.io/faust-stats/>**

[![The page, with the downloads of each plugin](docs/page.png)](https://grame-cncm.github.io/faust-stats/)

It is a single file, `index.html`, with its numbers inside: in a clone, a double click opens it, without a server or a
connection.

## Updates

GitHub takes the readings on Mondays and Thursdays, commits them and publishes the page
([`update.yml`](.github/workflows/update.yml)). To update it at once: Actions tab, "Update", "Run workflow".

**Visits and clones need a token.** GitHub shows them only to people with write access to a repository, and deletes them
after 14 days. Without a token the automatic update reads all the downloads but leaves the visits where they are. There
are two ways to follow them:

- **Once and for all**, with two [fine-grained tokens](https://github.com/settings/personal-access-tokens/new), one per
  owner. Select the repositories to follow and the "Administration" permission, read-only, then store them in the
  secrets of this repository:

  | Secret | Owner of the token |
  | --- | --- |
  | `PLUGINS_TOKEN` | `sletz` |
  | `FAUST_TOKEN` | `grame-cncm` |

- **By hand, at least every 14 days**, on a computer where [`gh`](https://cli.github.com) is logged in:

  ```bash
  git pull && make update && git add data index.html && git commit -m "New reading" && git push
  ```

A second reading on the same day replaces the first one.

## Reading the page

| On the page | What it is |
| --- | --- |
| Downloads | Total since the beginning; in green, what was added in the period |
| New downloads per day | GitHub only gives a total: this is the difference between two readings, divided by the number of days. It appears with the second reading |
| Unique visitors, page views | The pages of the repository on GitHub, not the web site of the plugin |
| Clones, unique cloners | Copies of the repository made with `git`, and where they come from |
| npm | Every day since the package was created; the detail by version only covers the last 7 days |
| Active weeks | Powered by Faust: the weeks, out of the last 26, with at least one commit on the default branch |
| Stars gained | Powered by Faust: the difference between two readings; a project new on the page gains nothing on its first one |

- A download is not a person: robots, automated builds and checks count too, on GitHub as on npm.
- Most clones come from automated builds. On 13 December 2026, 166 cloners cloned Faust 8,786 times: look at the
  cloners.
- A visitor counts once per day and per repository, so adding days or repositories counts the same person several times.
- "Sources and others" holds the files whose name does not tell the system, mostly `faust-N.tar.gz`.
- Powered by Faust follows only the projects whose entry links a GitHub repository: the link of the heading, else the
  `source` link, else a repository of the paragraph whose name shares a word with the project. Some projects commit
  hundreds of times a day, hence the active weeks, which count regularity, next to the commits.

The set, the repository and the period are in the address of the page, which can be bookmarked.

## What is inside

| File | Role |
| --- | --- |
| `scripts/faust-gh-downloads.sh` | Reads GitHub; also prints the numbers in a terminal (`make install` installs it) |
| `scripts/npm-downloads.py` | Reads npm |
| `scripts/pbf-activity.py` | Reads the Powered by Faust page, then the stars and weekly commits of its GitHub projects |
| `scripts/build.py` | Writes `index.html` from `data/` |
| `web/page.html` | The page without its numbers: edit this one, not `index.html` |
| `data/` | All the readings, as text |
| `tests/check.cjs` | `make check`: compares the page with the readings and with the script, also on a made-up history |

It needs `bash`, `gh` and Python 3, and Node for `make check`.

A new `faust-*` repository appears with its first release, a new package as soon as it is published. Private
repositories are left out. To follow another set of repositories, add a line to `SOURCES` in `scripts/build.py` and a
reading to `update` in the `Makefile`.
