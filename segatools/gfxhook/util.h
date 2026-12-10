#pragma once

#include <windows.h>
#include <stdbool.h>

/* True while gfx_util_place_borderless() is moving the window itself */
extern bool gfx_util_placing;

/* The game's real render (backbuffer) size, recorded when the D3D device is
   created or reset. 0 until known. */
extern UINT gfx_util_bb_width;
extern UINT gfx_util_bb_height;

void gfx_util_ensure_win_visible(HWND hwnd);
void gfx_util_borderless_fullscreen_windowed(HWND hwnd, UINT width, UINT height);
HRESULT gfx_util_frame_window(HWND hwnd);
HRESULT gfx_util_place_borderless(
        HWND hwnd,
        HMONITOR hmon,
        UINT bb_width,
        UINT bb_height,
        bool fill);
