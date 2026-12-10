#pragma once

#include <stdbool.h>

struct gfx_config {
    bool enable;
    bool windowed;
    bool framed;
    int borderless; /* 0 = off, 1 = game-sized window centered on monitor, 2 = fill monitor */
    int monitor;
    int width;  /* borderless=1: window width in pixels (0 = game's own size) */
    int height; /* borderless=1: window height in pixels (0 = game's own size) */
    bool pause_when_not_focused; /* 0 = keep running unfocused (default), 1 = pause everything */
};

void gfx_hook_init(const struct gfx_config *cfg);
