#include <windows.h>

#include <assert.h>
#include <stddef.h>

#include "gfxhook/config.h"

void gfx_config_load(struct gfx_config *cfg, const wchar_t *filename)
{
    assert(cfg != NULL);
    assert(filename != NULL);

    cfg->enable = GetPrivateProfileIntW(L"gfx", L"enable", 1, filename);
    cfg->windowed = GetPrivateProfileIntW(L"gfx", L"windowed", 0, filename);
    cfg->framed = GetPrivateProfileIntW(L"gfx", L"framed", 1, filename);
    cfg->monitor = GetPrivateProfileIntW(L"gfx", L"monitor", 0, filename);
    cfg->borderless = GetPrivateProfileIntW(L"gfx", L"borderless", 0, filename);
    cfg->pause_when_not_focused = GetPrivateProfileIntW(L"gfx", L"pauseWhenNotFocused", 0, filename);
    cfg->width = GetPrivateProfileIntW(L"gfx", L"width", 0, filename);
    cfg->height = GetPrivateProfileIntW(L"gfx", L"height", 0, filename);

    if (cfg->borderless) {
        /* Borderless implies windowed with no frame */
        cfg->windowed = true;
        cfg->framed = false;
    }
}
