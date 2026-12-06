$(BUILD_DIR_ZIP)/cxb.zip:
	$(V)echo ... $@
	$(V)mkdir -p $(BUILD_DIR_ZIP)/cxb
	$(V)mkdir -p $(BUILD_DIR_ZIP)/cxb/DEVICE
	$(V)cp $(BUILD_DIR_32)/subprojects/capnhook/inject/inject.exe \
		$(BUILD_DIR_32)/cxbhook/cxbhook.dll \
		$(DIST_DIR)/cxb/segatools.ini \
		$(DIST_DIR)/cxb/launch.bat \
		$(BUILD_DIR_ZIP)/cxb
	$(V)cp pki/billing.pub \
		pki/ca.crt \
		$(BUILD_DIR_ZIP)/cxb/DEVICE
	$(V)strip $(BUILD_DIR_ZIP)/cxb/*.{exe,dll}
	$(V)cd $(BUILD_DIR_ZIP)/cxb ; zip -r ../cxb.zip *

$(BUILD_DIR_ZIP)/doc.zip: \
		$(DOC_DIR)/config \
		| $(zipdir)/
	$(V)echo ... $@
	$(V)zip -r $@ $^

$(BUILD_DIR_ZIP)/segatools.zip: \
		$(BUILD_DIR_ZIP)/cxb.zip \
		$(BUILD_DIR_ZIP)/doc.zip \
		CHANGELOG.md \
		README.md \

	$(V)echo ... $@
	$(V)zip -j $@ $^
