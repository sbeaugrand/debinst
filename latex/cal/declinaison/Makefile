# ---------------------------------------------------------------------------- #
## \file Makefile
## \author Sebastien Beaugrand
## \sa http://beaugrand.chez.com/
## \copyright CeCILL 2.1 Free Software license
# ---------------------------------------------------------------------------- #
APP = declinaison
PKG = fr.sbeaugrand.declinaison
MIN_SDK = 26
TARGET_SDK = 35
BUILD_TOOLS_VERSION = 35.0.0
VERSION_CODE = 1
VERSION_NAME = 1.0

SDK ?= $(HOME)/Android/Sdk
BUILD_TOOLS ?= $(SDK)/build-tools/$(BUILD_TOOLS_VERSION)
ANDROID_JAR ?= $(SDK)/platforms/android-$(TARGET_SDK)/android.jar
CMDLINE_TOOLS_ZIP ?= commandlinetools-linux-11076708_latest.zip
KEYSTORE ?= $(HOME)/.android/debug.keystore
BDIR ?= build
# ABI du telephone : arm64-v8a, ou "arm64-v8a armeabi-v7a" pour les anciens
ABI ?= arm64-v8a

# OpenCV officiel (calibration), depuis Maven Central
OPENCV_VERSION = 4.10.0
OPENCV_SHA256 = eb2bdae229c761769d459bd42c991bdcecb4da04f7b54dcb2aa9e2cb1dc68ec0
OPENCV_URL = https://repo1.maven.org/maven2/org/opencv/opencv/$(OPENCV_VERSION)
OPENCV_AAR = lib/opencv-$(OPENCV_VERSION).aar

SRCS = $(shell find src -name '*.java')
RES = $(shell find res -type f)
ASSETS = $(shell find assets -type f)

.PHONY: all
all: $(BDIR)/$(APP).apk

.PHONY: help
help:
	@echo
	@echo "sudo apt install default-jdk-headless"
	@echo "make sdk"
	@echo "make test"
	@echo "make [ABI=\"arm64-v8a armeabi-v7a\"]"
	@echo "make install"
	@echo

# SDK minimal : build-tools + platform (sans Android Studio ni Gradle)
.PHONY: sdk
sdk: $(BUILD_TOOLS)/d8 $(ANDROID_JAR)
$(SDK)/cmdline-tools/latest/bin/sdkmanager:
	@mkdir -p $(SDK)/cmdline-tools
	cd $(SDK)/cmdline-tools &&\
	 wget -q https://dl.google.com/android/repository/$(CMDLINE_TOOLS_ZIP) &&\
	 unzip -q $(CMDLINE_TOOLS_ZIP) && $(RM) $(CMDLINE_TOOLS_ZIP) &&\
	 mv cmdline-tools latest
$(BUILD_TOOLS)/d8 $(ANDROID_JAR) &: $(SDK)/cmdline-tools/latest/bin/sdkmanager
	yes | $< --sdk_root=$(SDK) --licenses >/dev/null
	$< --sdk_root=$(SDK)\
	 "build-tools;$(BUILD_TOOLS_VERSION)" "platforms;android-$(TARGET_SDK)"
	@touch $(BUILD_TOOLS)/d8 $(ANDROID_JAR)

$(OPENCV_AAR):
	@mkdir -p $(dir $@)
	wget -q -O $@.tmp $(OPENCV_URL)/$(notdir $@)
	echo "$(OPENCV_SHA256)  $@.tmp" | sha256sum -c
	@mv $@.tmp $@

$(BDIR)/opencv.jar: $(OPENCV_AAR)
	@mkdir -p $(BDIR)
	unzip -p $< classes.jar >$@

$(BDIR)/jni.stamp: $(OPENCV_AAR) Makefile
	@$(RM) -r $(BDIR)/lib $(BDIR)/jni
	unzip -q $< $(ABI:%='jni/%/*') -d $(BDIR)
	@mv $(BDIR)/jni $(BDIR)/lib
	@touch $@

$(BDIR)/classes.stamp: $(SRCS) $(ANDROID_JAR) $(BDIR)/opencv.jar
	@$(RM) -r $(BDIR)/classes && mkdir -p $(BDIR)/classes
	javac --release 11 -Xlint:-options -encoding UTF-8\
	 -classpath $(ANDROID_JAR):$(BDIR)/opencv.jar -d $(BDIR)/classes $(SRCS)
	@touch $@

$(BDIR)/dex/classes.dex: $(BDIR)/classes.stamp
	@mkdir -p $(BDIR)/dex
	$(BUILD_TOOLS)/d8 --release --min-api $(MIN_SDK) --lib $(ANDROID_JAR)\
	 --output $(BDIR)/dex $(BDIR)/opencv.jar\
	 $$(find $(BDIR)/classes -name '*.class')

$(BDIR)/res.zip: $(RES)
	@mkdir -p $(BDIR)
	$(BUILD_TOOLS)/aapt2 compile --dir res -o $@

$(BDIR)/unsigned.apk: AndroidManifest.xml $(BDIR)/res.zip\
 $(ASSETS) $(BDIR)/dex/classes.dex $(BDIR)/jni.stamp
	$(BUILD_TOOLS)/aapt2 link -o $@ --manifest AndroidManifest.xml\
	 -I $(ANDROID_JAR) -A assets $(BDIR)/res.zip\
	 --min-sdk-version $(MIN_SDK) --target-sdk-version $(TARGET_SDK)\
	 --version-code $(VERSION_CODE) --version-name $(VERSION_NAME)
	cd $(BDIR)/dex && zip -q ../unsigned.apk classes*.dex
	cd $(BDIR) && zip -qr unsigned.apk lib

$(KEYSTORE):
	@mkdir -p $(dir $@)
	keytool -genkeypair -keystore $@ -storepass android\
	 -alias androiddebugkey -keypass android -keyalg RSA -validity 10000\
	 -dname "CN=Android Debug,O=Android,C=US"

$(BDIR)/$(APP).apk: $(BDIR)/unsigned.apk $(KEYSTORE)
	$(BUILD_TOOLS)/zipalign -f 4 $< $@
	$(BUILD_TOOLS)/apksigner sign --ks $(KEYSTORE) --ks-pass pass:android $@
	@ls -l $@

.PHONY: install
install: $(BDIR)/$(APP).apk
	adb install -r $<
	adb shell am start -n $(PKG)/.MainActivity

# Calcul seul, sur le PC
.PHONY: test
test:
	@mkdir -p $(BDIR)/test
	javac -encoding UTF-8 -d $(BDIR)/test test/Test.java\
	 $(addprefix src/fr/sbeaugrand/declinaison/,Soleil.java Solveur.java)
	java -cp $(BDIR)/test Test

.PHONY: clean
clean:
	@$(RM) -r $(BDIR) *~

.PHONY: distclean
distclean: clean
	@$(RM) -r lib
