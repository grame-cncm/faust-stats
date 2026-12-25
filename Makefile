# make update : nouveau relevé et page à jour ; make help pour le reste
RELEVE = scripts/faust-gh-downloads.sh
FAUST = FAUST_GH_DL_OWNERS=grame-cncm FAUST_GH_DL_MATCH='^faust' FAUST_GH_DL_DIR="$(HOME)/.local/share/faust-gh-downloads-grame"

.PHONY: page update open check install help

page:
	@python3 scripts/build.py

update:
	@$(RELEVE) > /dev/null & plugins=$$!; $(FAUST) $(RELEVE) > /dev/null; faust=$$?; wait $$plugins && exit $$faust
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
	  'make update   Interroge GitHub (plugins et Faust), ajoute le relevé du jour à data/, refait index.html' \
	  'make          Refait index.html avec les relevés déjà faits' \
	  'make open     Ouvre la page dans le navigateur' \
	  'make check    Compare la page aux relevés et au script' \
	  'make install  Installe faust-gh-downloads.sh dans /usr/local/bin (sudo)'
