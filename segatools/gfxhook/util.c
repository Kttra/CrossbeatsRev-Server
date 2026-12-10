#include <windows.h>

#include "gfxhook/util.h"

#include "util/dprintf.h"

bool gfx_util_placing;
UINT gfx_util_bb_width;
UINT gfx_util_bb_height;

void gfx_util_ensure_win_visible(HWND hwnd)
{
    /*
     * Ensure window is maximized to avoid a Windows 10 issue where a
     * fullscreen swap chain is not created because the window is minimized
     * at the time of creation.
     */
    ShowWindow(hwnd, SW_RESTORE);
}

void gfx_util_borderless_fullscreen_windowed(HWND hwnd, UINT width, UINT height)
{
    BOOL ok;
    HRESULT hr;

    dprintf("Gfx: Resizing window to %ux%u\n", width, height);

    SetWindowLongPtrW(hwnd, GWL_STYLE, WS_POPUP);
    SetWindowLongPtrW(hwnd, GWL_EXSTYLE, WS_EX_TOPMOST);

    ok = SetWindowPos(
            hwnd,
            HWND_TOP,
            0,
            0,
            (int) width,
            (int) height,
            SWP_FRAMECHANGED | SWP_NOSENDCHANGING);

    if (!ok) {
        /* come on... */
        hr = HRESULT_FROM_WIN32(GetLastError());
        dprintf("Gfx: SetWindowPos failed: %x\n", (int) hr);

        return;
    }

    ok = ShowWindow(hwnd, SW_SHOWMAXIMIZED);

    if (!ok) {
        /* come on... */
        hr = HRESULT_FROM_WIN32(GetLastError());
        dprintf("Gfx: ShowWindow failed: %x\n", (int) hr);

        return;
    }
}

HRESULT gfx_util_frame_window(HWND hwnd)
{
    HRESULT hr;
    DWORD error;
    LONG style;
    RECT rect;
    BOOL ok;

    SetLastError(ERROR_SUCCESS);
    style = GetWindowLongW(hwnd, GWL_STYLE);
    error = GetLastError();

    if (error != ERROR_SUCCESS) {
        hr = HRESULT_FROM_WIN32(error);
        dprintf("Gfx: GetWindowLongPtrW(%p, GWL_STYLE) failed: %x\n",
                hwnd,
                (int) hr);

        return hr;
    }

    ok = GetClientRect(hwnd, &rect);

    if (!ok) {
        hr = HRESULT_FROM_WIN32(GetLastError());
        dprintf("Gfx: GetClientRect(%p) failed: %x\n", hwnd, (int) hr);

        return hr;
    }

    style |= WS_BORDER | WS_CAPTION | WS_MINIMIZEBOX | WS_SYSMENU;
    ok = AdjustWindowRect(&rect, style, FALSE);

    if (!ok) {
        /* come on... */
        hr = HRESULT_FROM_WIN32(GetLastError());
        dprintf("Gfx: AdjustWindowRect failed: %x\n", (int) hr);

        return hr;
    }

    /* This... always seems to set an error, even though it works? idk */
    SetWindowLongW(hwnd, GWL_STYLE, style);

    ok = SetWindowPos(
            hwnd,
            HWND_TOP,
            rect.left,
            rect.top,
            rect.right - rect.left,
            rect.bottom - rect.top,
            SWP_FRAMECHANGED | SWP_NOMOVE);

    if (!ok) {
        hr = HRESULT_FROM_WIN32(GetLastError());
        dprintf("Gfx: SetWindowPos(%p) failed: %x\n", hwnd, (int) hr);

        return hr;
    }

    return S_OK;
}

/*
 * Windows 11 draws a thin accent border (and rounds the corners) around
 * top-level windows. Turn both off. On older Windows this maybe just fails and is
 * ignored. dwmapi is loaded dynamically so no extra link dependency is needed.
 */
static void gfx_util_strip_dwm_border(HWND hwnd)
{
    typedef HRESULT (WINAPI *dwm_set_attr_t)(HWND, DWORD, LPCVOID, DWORD);

    HMODULE dwm;
    dwm_set_attr_t set_attr;
    DWORD border_color = 0xFFFFFFFE; /* DWMWA_COLOR_NONE */
    DWORD corner_pref = 1;           /* DWMWCP_DONOTROUND */
    HRESULT hr1;
    HRESULT hr2;

    dwm = LoadLibraryW(L"dwmapi.dll");

    if (dwm == NULL) {
        return;
    }

    set_attr = (dwm_set_attr_t) (void *) GetProcAddress(dwm, "DwmSetWindowAttribute");

    if (set_attr != NULL) {
        hr1 = set_attr(hwnd, 34 /* DWMWA_BORDER_COLOR */,
                &border_color, sizeof(border_color));
        hr2 = set_attr(hwnd, 33 /* DWMWA_WINDOW_CORNER_PREFERENCE */,
                &corner_pref, sizeof(corner_pref));

        dprintf("Gfx: DWM border color hr=%lx, corner pref hr=%lx\n",
                (unsigned long) hr1, (unsigned long) hr2);
    }

    FreeLibrary(dwm);
}

HRESULT gfx_util_place_borderless(
        HWND hwnd,
        HMONITOR hmon,
        UINT bb_width,
        UINT bb_height,
        bool fill)
{
    MONITORINFO mi;
    RECT client;
    LONG_PTR exstyle;
    BOOL placed;
    int mon_w;
    int mon_h;
    int w;
    int h;
    int x;
    int y;

    ZeroMemory(&mi, sizeof(mi));
    mi.cbSize = sizeof(mi);

    if (hmon == NULL || !GetMonitorInfoW(hmon, &mi)) {
        dprintf("Gfx: GetMonitorInfoW failed, leaving window as is\n");

        return E_FAIL;
    }

    mon_w = mi.rcMonitor.right - mi.rcMonitor.left;
    mon_h = mi.rcMonitor.bottom - mi.rcMonitor.top;

    if (fill) {
        w = mon_w;
        h = mon_h;
    } else {
        w = (int) bb_width;
        h = (int) bb_height;

        if ((w <= 0 || h <= 0) && GetClientRect(hwnd, &client)) {
            w = client.right - client.left;
            h = client.bottom - client.top;
        }

        if (w <= 0 || h <= 0 || w > mon_w || h > mon_h) {
            w = mon_w;
            h = mon_h;
        }
    }

    x = mi.rcMonitor.left + (mon_w - w) / 2;
    y = mi.rcMonitor.top + (mon_h - h) / 2;

    dprintf("Gfx: Borderless window %dx%d at (%d,%d) on monitor %dx%d\n",
            w, h, x, y, mon_w, mon_h);

    /* Make sure the extended style no longer carries WS_EX_TOPMOST */
    exstyle = GetWindowLongPtrW(hwnd, GWL_EXSTYLE);
    dprintf("Gfx: Window exstyle before placement: %lx\n",
            (unsigned long) exstyle);
    SetWindowLongPtrW(hwnd, GWL_EXSTYLE, exstyle & ~(LONG_PTR) WS_EX_TOPMOST);

    SetWindowLongPtrW(hwnd, GWL_STYLE, WS_POPUP | WS_VISIBLE);

    gfx_util_placing = true;
    placed = SetWindowPos(
            hwnd,
            HWND_NOTOPMOST,
            x,
            y,
            w,
            h,
            SWP_FRAMECHANGED | SWP_SHOWWINDOW);
    gfx_util_placing = false;

    if (!placed) {
        HRESULT hr = HRESULT_FROM_WIN32(GetLastError());
        dprintf("Gfx: SetWindowPos(%p) failed: %x\n", hwnd, (int) hr);

        return hr;
    }

    gfx_util_strip_dwm_border(hwnd);

    return S_OK;
}
