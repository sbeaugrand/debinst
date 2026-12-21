# ---------------------------------------------------------------------------- #
## \file Makefile
## \author Sebastien Beaugrand
## \sa http://beaugrand.chez.com/
## \copyright CeCILL 2.1 Free Software license
# ---------------------------------------------------------------------------- #
# /usr/share/icons/silk/16x16/tux.png : sudo apt-get install famfamfam-silk
# ---------------------------------------------------------------------------- #
# ftp : rclone config create chezcom ftp host chez.com user beaugrand pass ***
# ---------------------------------------------------------------------------- #
PROJECT = homepage
BROWSER = chromium
URL = chez.com
SRC = $(wildcard src/*)
HTML = $(addprefix html/,$(addsuffix .html,$(notdir $(SRC))))

.SUFFIXES:

.PHONY: all
all: htmls pdf images favicon.ico http

.PHONY: htmls
htmls: html $(HTML)

html:
	@mkdir $@

html/%.html: src/%
	src2html.sh $< $@

.PHONY: pdf
pdf:
	@grep 'pdf/' index.html |\
	 cut -d '"' -f 2 | xargs -I {} ls -l --color {} || true

images:
	@mkdir $@

images/tux.png: /usr/share/icons/silk/16x16/tux.png
	@cp -a $< $@

favicon.ico: images/tux.png
	@icotool -c -o $@ $<

include ../makefiles/http.mk

.PHONY: rsync
rsync: mount dorsync umount

.PHONY: mount
mount: htmls pdf
	@#----- curlftpfs method
	@#mkdir -p /tmp/$(URL)
	@#curlftpfs $(URL) /tmp/$(URL)
	@#----- avfs method
	@#mkdir ~/.avfs
	@#mountavfs
	@#grep $(URL) ~/.netrc | sed -e 's/.*password //' -e 's/ .*//' >~/.avfs/#ftp_ctl:`grep $(URL) ~/.netrc | sed -e 's/.*login //' -e 's/ .*//'`@$(URL)/password
	@#ln -s ~/.avfs/#ftp:`grep $(URL) ~/.netrc | sed -e 's/.*login //' -e 's/ .*//'`@$(URL) /tmp/$(URL)
	@#----- rclone method
	@mkdir /tmp/$(URL)
	@rclone mount `echo $(URL) | tr -d .`: /tmp/$(URL) --daemon
	@sleep 1

.PHONY: dorsync
dorsync:
	@mkdir -p /var/tmp/rsync
	@rsync -r -i --temp-dir=/var/tmp/rsync\
	 --copy-links --size-only --delete\
	 --exclude=php/adresses.txt\
	 --exclude=php/compteur.txt\
	 -f'-s_*~'\
	 -f'-s_*.swp'\
	 -f'-s_*-pr-*'\
	 -f'-s_build'\
	 -f'-s_build-*'\
	 -f'-s_*.ko'\
	 -f'-s_*.dtbo'\
	 -f'-s_*.aux'\
	 -f'-s_*.ps'\
	 -f'-s_*.ngc'\
	 -f'-s_*.nc'\
	 -f'-s_*.hex'\
	 -f'-s_kicad'\
	 -f'-s_.git'\
	 -f'-s_.vagrant'\
	 -f'-s_.claude'\
	 -f'-s_amd64'\
	 -f'-s_debinst/homepage/debinst'\
	 -f'-s_debinst/homepage/php'\
	 -f'-s_livret-*.pdf'\
	 -f'-s_portrait-*.pdf'\
	 -f'-s_*.a'\
	 -f'-s_*.7z'\
	 -f'-s___pycache__'\
	 -f'-s_*.egg-info'\
	 -f'-s_debinst/latex/projects'\
	 -f'-s_debinst/latex/makefiles'\
	 -f'-s_debinst/latex/*/*.pdf'\
	 -f'-s_debinst/latex/*/*/*.pdf'\
	 -f'-s_debinst/projects/makefiles'\
	 -f'-s_debinst/projects/*/*/*.pdf'\
	 -f'-s_debinst/homepage/tgz'\
	 -f'-s_debinst/homepage/images'\
	 -f'-s_debinst/latex/arbreGenealogique/*.pdf'\
	 -f'-s_aes.key'\
	 $(PWD)/ /tmp/$(URL)/

.PHONY: umount
umount:
	@#----- curlftpfs method
	@#fusermount -u /tmp/$(URL)
	@#----- avfs method
	@#umountavfs
	@#$(RM) /tmp/$(URL)
	@#----- rclone method
	@fusermount -u /tmp/$(URL)
	@rmdir /tmp/$(URL)

.PHONY: tgz
tgz:\
 tgz/cal.tgz\
 tgz/rdm.tgz\
 tgz/arbreGenealogique.tgz\
 tgz/baofeng.tgz\
 tgz/chebyshev.tgz\
 tgz/schmittTrigger.tgz\
 tgz/geiger.tgz\
 tgz/cornemuse.tgz\
 tgz/tock.tgz\
 tgz/knotsvg.tgz\

tgz/debinst-dist.tgz: ../../debinst-dist.tgz
	@mv $< $@

../../debinst-dist.tgz:
	@cd .. && make dist

tgz/%.tgz: ../latex/%.tgz
	@mv $< $@

../latex/%.tgz: ../latex/%
	@cd $< && make dist

.PHONY: clean
clean:
	@$(RM) *~

.PHONY: tar
tar:
	@cd .. && tar cvzf $(PROJECT).tgz \
	--exclude=*~ \
	--exclude=.*.swp \
	$(PROJECT)
