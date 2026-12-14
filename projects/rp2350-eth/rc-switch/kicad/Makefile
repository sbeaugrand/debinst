# ---------------------------------------------------------------------------- #
## \file Makefile
## \author Sebastien Beaugrand
## \sa http://beaugrand.chez.com/
## \copyright CeCILL 2.1 Free Software license
# ---------------------------------------------------------------------------- #
RDIR = ../../../../cicd
CONFIG = $(RDIR)/makefiles/kibot.yaml
TEXINPUTS = $(RDIR)/kicad:

.PHONY: all
all:\
 build\
 build/clock-B_Cu.pdf\
 build/clock-F_SilkS.pdf\
 build/clockSchema.pdf\
 clockPcb.svg\
 clock.pdf

%Pcb.svg: build/%-pcb.svg
	$(call scale,2,$@,$<)

include $(RDIR)/makefiles/kibot.mk
