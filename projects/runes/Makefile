# ---------------------------------------------------------------------------- #
## \file Makefile
## \author Sebastien Beaugrand
## \sa http://beaugrand.chez.com/
## \copyright CeCILL 2.1 Free Software license
# ---------------------------------------------------------------------------- #
define cnc2laser
 sed\
  -e 's/G00 Z5.000000/S0/'\
  -e 's/.*Penetrate.*/S1000/'\
  -e 's/M3/S0\nM3/'\
  $< >$@
endef

.PHONY: laser
laser: laser.ngc
laser.ngc: output.ngc
	@$(call cnc2laser)

# Les lettres n'ont pas la même largeur : inkscape recentre le texte sur la page
dagaz.svg:  letter = D
oxalan.svg: letter = O
raido.svg:  letter = R

runes = dagaz.svg oxalan.svg raido.svg

.PHONY: svg
svg: $(runes)
$(runes): rune.svg Makefile
	@sed 's,>[A-Z]</tspan>,>$(letter)</tspan>,' $< |\
	 inkscape --pipe --export-type=svg --export-filename=$@\
	  --actions='select-by-id:text2;object-align:hcenter vcenter page'

.PHONY: clean-svg
clean-svg:
	@$(RM) $(runes)

.PHONY: pdf
pdf: runes.pdf
runes.pdf: runes.tex build/readme.tex $(runes:%.svg=build/%.pdf)
	@lualatex -interaction=nonstopmode -halt-on-error -output-directory=build $< >/dev/null ||\
	 { cat build/runes.log; false; }
	@mv build/$@ $@

build/readme.tex: README.md | build
	@pandoc -f gfm-gfm_auto_identifiers -t latex --no-highlight $< |\
	 sed 's/=\\textgreater\({}\)\?/→/g' >$@

build/%.pdf: %.svg | build
	@inkscape $< --export-type=pdf --export-filename=$@

build:
	@mkdir -p $@
