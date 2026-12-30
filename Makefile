# make update: take a new reading and rebuild the page; make help for the rest
RELEVE = scripts/faust-gh-downloads.sh
export FAUST_GH_DL_PUBLIC = 1
PLUGINS = FAUST_GH_DL_OWNERS=sletz FAUST_GH_DL_DIR=data/plugins
FAUST = FAUST_GH_DL_OWNERS=grame-cncm FAUST_GH_DL_MATCH='^faust' FAUST_GH_DL_DIR=data/faust

.PHONY: page update open check install help

page:
	@python3 scripts/build.py

# Reading the visits of a repository needs write access to it. Here gh has it; on GitHub the tokens PLUGINS_TOKEN and
# FAUST_TOKEN give it (.github/workflows/update.yml). Without them only the downloads are read. The activity of the
# Powered by Faust projects is public: any token reads it
update:
	@GH_TOKEN="$${PLUGINS_TOKEN:-$$GH_TOKEN}" $(PLUGINS) $(RELEVE) > /dev/null & a=$$!; \
	GH_TOKEN="$${FAUST_TOKEN:-$$GH_TOKEN}" $(FAUST) $(RELEVE) > /dev/null & b=$$!; \
	python3 scripts/pbf-activity.py > /dev/null & d=$$!; \
	python3 scripts/npm-downloads.py; c=$$?; wait $$a && wait $$b && wait $$d && exit $$c
	@python3 scripts/build.py

open: page
	@open index.html

check:
	@bash -n $(RELEVE)
	@python3 scripts/build.py --check
	@node tests/check.cjs

install:
	sudo install -m 755 $(RELEVE) /usr/local/bin/

help:
	@printf '%s\n' \
	  'make update   Read GitHub, npm and the Powered by Faust projects, add the reading of the day to data/, rebuild index.html' \
	  'make          Rebuild index.html from the readings already made' \
	  'make open     Open the page in the browser' \
	  'make check    Compare the page with the readings and with the script' \
	  'make install  Install faust-gh-downloads.sh in /usr/local/bin (sudo)'
