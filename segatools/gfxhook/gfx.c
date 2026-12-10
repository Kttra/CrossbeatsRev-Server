#include <windows.h>

#define DIRECTINPUT_VERSION 0x0800
#include <dinput.h>
#include <tlhelp32.h>

#include <assert.h>
#include <stdlib.h>
#include <string.h>

#include "gfxhook/gfx.h"
#include "gfxhook/util.h"

#include "hook/com-proxy.h"
#include "hook/table.h"

#include "util/dprintf.h"

/* Hook functions */

static BOOL WINAPI hook_ShowWindow(HWND hWnd, int nCmdShow);
static HWND WINAPI hook_CreateWindowExA(
    DWORD dwExStyle,
    LPCSTR lpClassName,
    LPCSTR lpWindowName,
    DWORD dwStyle,
    int X,
    int Y,
    int nWidth,
    int nHeight,
    HWND hWndParent,
    HMENU hMenu,
    HINSTANCE hInstance,
    LPVOID lpParam
);
static HWND WINAPI hook_CreateWindowExW(
    DWORD dwExStyle,
    LPCWSTR lpClassName,
    LPCWSTR lpWindowName,
    DWORD dwStyle,
    int X,
    int Y,
    int nWidth,
    int nHeight,
    HWND hWndParent,
    HMENU hMenu,
    HINSTANCE hInstance,
    LPVOID lpParam
);
static BOOL WINAPI hook_SetWindowPos(
    HWND hWnd,
    HWND hWndInsertAfter,
    int X,
    int Y,
    int cx,
    int cy,
    UINT uFlags
);
static BOOL WINAPI hook_ClipCursor(const RECT *lpRect);
static LONG WINAPI hook_SetWindowLongA(HWND hWnd, int nIndex, LONG dwNewLong);
static BOOL WINAPI hook_RegisterHotKey(
    HWND hWnd,
    int id,
    UINT fsModifiers,
    UINT vk
);

static BOOL WINAPI hook_GetTouchInputInfo(
    HANDLE hTouchInput,
    UINT cInputs,
    void *pInputs,
    int cbSize
);

/* Link pointers */

static BOOL (WINAPI *next_GetTouchInputInfo)(
    HANDLE hTouchInput,
    UINT cInputs,
    void *pInputs,
    int cbSize
);

static BOOL (WINAPI *next_ShowWindow)(HWND hWnd, int nCmdShow);
static HWND (WINAPI *next_CreateWindowExA)(
    DWORD dwExStyle,
    LPCSTR lpClassName,
    LPCSTR lpWindowName,
    DWORD dwStyle,
    int X,
    int Y,
    int nWidth,
    int nHeight,
    HWND hWndParent,
    HMENU hMenu,
    HINSTANCE hInstance,
    LPVOID lpParam
);
static HWND (WINAPI *next_CreateWindowExW)(
    DWORD dwExStyle,
    LPCWSTR lpClassName,
    LPCWSTR lpWindowName,
    DWORD dwStyle,
    int X,
    int Y,
    int nWidth,
    int nHeight,
    HWND hWndParent,
    HMENU hMenu,
    HINSTANCE hInstance,
    LPVOID lpParam
);
static BOOL (WINAPI *next_SetWindowPos)(
    HWND hWnd,
    HWND hWndInsertAfter,
    int X,
    int Y,
    int cx,
    int cy,
    UINT uFlags
);
static BOOL (WINAPI *next_ClipCursor)(const RECT *lpRect);
static LONG (WINAPI *next_SetWindowLongA)(HWND hWnd, int nIndex, LONG dwNewLong);
static BOOL (WINAPI *next_RegisterHotKey)(
    HWND hWnd,
    int id,
    UINT fsModifiers,
    UINT vk
);

static struct gfx_config gfx_config;

static const struct hook_symbol gfx_hooks[] = {
    {
        .name = "ShowWindow",
        .patch = hook_ShowWindow,
        .link = (void **) &next_ShowWindow,
    }, {
        .name = "CreateWindowExA",
        .patch = hook_CreateWindowExA,
        .link = (void **) &next_CreateWindowExA,
    }, {
        .name = "CreateWindowExW",
        .patch = hook_CreateWindowExW,
        .link = (void **) &next_CreateWindowExW,
    }, {
        .name = "SetWindowPos",
        .patch = hook_SetWindowPos,
        .link = (void **) &next_SetWindowPos,
    }, {
        .name = "ClipCursor",
        .patch = hook_ClipCursor,
        .link = (void **) &next_ClipCursor,
    }, {
        .name = "SetWindowLongA",
        .patch = hook_SetWindowLongA,
        .link = (void **) &next_SetWindowLongA,
    }, {
        .name = "RegisterHotKey",
        .patch = hook_RegisterHotKey,
        .link = (void **) &next_RegisterHotKey,
    }, {
        .name = "GetTouchInputInfo",
        .patch = hook_GetTouchInputInfo,
        .link = (void **) &next_GetTouchInputInfo,
    },
};

/*
 * Focus handling (segatools.ini, [gfx] pauseWhenNotFocused).
 *
 * 0 (default): the game keeps running and rendering while its window is not
 *   focused. The game's own window procedure marks the app inactive on
 *   WM_ACTIVATEAPP(FALSE), after which its main loop just sleeps instead of
 *   running frames. We subclass the main window and swallow that message.
 *
 * 1: everything pauses while the game is not the foreground app. A watcher
 *   thread suspends all other threads of the process (except the window's UI
 *   thread, so the window stays responsive) and resumes them when focus
 *   returns. Pausing only starts once the game has been in the foreground at
 *   least once, and not until GFX_PAUSE_DELAY_MS after the window is created,
 *   so it can't freeze during startup.
 */

#define GFX_MAX_PAUSED_THREADS 256

/* Don't start pausing until this long after the game window is created, so a
   focus change during startup (while the game is still loading and talking to
   the server) can't freeze it. */
#define GFX_PAUSE_DELAY_MS 50000

static HWND gfx_main_hwnd;
static WNDPROC gfx_orig_wndproc;
static HANDLE gfx_paused_threads[GFX_MAX_PAUSED_THREADS];
static int gfx_paused_count;
static bool gfx_watcher_started;

static LRESULT CALLBACK gfx_subclass_wndproc(
    HWND hwnd,
    UINT msg,
    WPARAM wp,
    LPARAM lp
)
{
    if (msg == WM_ACTIVATEAPP && wp == FALSE) {
        /* Pretend the app is still active so the game keeps running */
        return 0;
    }

    return CallWindowProcW(gfx_orig_wndproc, hwnd, msg, wp, lp);
}

static bool gfx_process_is_foreground(void)
{
    HWND fg;
    DWORD pid = 0;

    fg = GetForegroundWindow();

    if (fg == NULL) {
        return false;
    }

    GetWindowThreadProcessId(fg, &pid);

    return pid == GetCurrentProcessId();
}

static void gfx_pause_threads(DWORD skip_a, DWORD skip_b)
{
    THREADENTRY32 te;
    HANDLE snap;
    HANDLE h;
    DWORD pid;
    int i;

    pid = GetCurrentProcessId();
    snap = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);

    if (snap == INVALID_HANDLE_VALUE) {
        return;
    }

    /* Collect everything first; no allocations happen once we suspend */
    ZeroMemory(&te, sizeof(te));
    te.dwSize = sizeof(te);

    if (Thread32First(snap, &te)) {
        do {
            if (te.th32OwnerProcessID != pid ||
                    te.th32ThreadID == skip_a ||
                    te.th32ThreadID == skip_b ||
                    gfx_paused_count >= GFX_MAX_PAUSED_THREADS) {
                continue;
            }

            h = OpenThread(THREAD_SUSPEND_RESUME, FALSE, te.th32ThreadID);

            if (h != NULL) {
                gfx_paused_threads[gfx_paused_count++] = h;
            }
        } while (Thread32Next(snap, &te));
    }

    CloseHandle(snap);

    dprintf("Gfx: Focus lost, pausing %d threads\n", gfx_paused_count);

    for (i = 0; i < gfx_paused_count; i++) {
        SuspendThread(gfx_paused_threads[i]);
    }
}

static void gfx_resume_threads(void)
{
    int count = gfx_paused_count;
    int i;

    for (i = 0; i < count; i++) {
        ResumeThread(gfx_paused_threads[i]);
        CloseHandle(gfx_paused_threads[i]);
    }

    gfx_paused_count = 0;

    dprintf("Gfx: Focus regained, resumed %d threads\n", count);
}

static DWORD WINAPI gfx_focus_watcher(LPVOID param)
{
    DWORD ui_tid;
    DWORD self;
    DWORD start_tick;
    bool seen_active = false;
    bool armed = false;

    (void) param;

    ui_tid = GetWindowThreadProcessId(gfx_main_hwnd, NULL);
    self = GetCurrentThreadId();
    start_tick = GetTickCount();

    for (;;) {
        if (!armed) {
            if (GetTickCount() - start_tick < GFX_PAUSE_DELAY_MS) {
                Sleep(50);

                continue;
            }

            armed = true;
            dprintf("Gfx: Startup delay over, focus pausing is now active\n");
        }

        if (gfx_process_is_foreground()) {
            seen_active = true;

            if (gfx_paused_count > 0) {
                gfx_resume_threads();
            }
        } else if (seen_active && gfx_paused_count == 0) {
            gfx_pause_threads(ui_tid, self);
        }

        Sleep(50);
    }

    return 0;
}

static void gfx_on_window_created(HWND hwnd, HWND parent)
{
    HANDLE thread;

    /* Only the first top-level window (the one the game renders into) */
    if (hwnd == NULL || parent != NULL || gfx_main_hwnd != NULL) {
        return;
    }

    gfx_main_hwnd = hwnd;

    if (gfx_config.pause_when_not_focused) {
        thread = CreateThread(NULL, 0, gfx_focus_watcher, NULL, 0, NULL);

        if (thread != NULL) {
            CloseHandle(thread);
            gfx_watcher_started = true;
            dprintf("Gfx: pauseWhenNotFocused=1, watching focus\n");
        }
    } else {
        gfx_orig_wndproc = (WNDPROC) SetWindowLongPtrW(
            hwnd, GWLP_WNDPROC, (LONG_PTR) gfx_subclass_wndproc);
        dprintf("Gfx: pauseWhenNotFocused=0, game keeps running when unfocused\n");
    }
}

/*
 * DirectInput keyboard: the game acquires the system keyboard, and an
 * exclusive / no-Windows-key cooperative level stops the Windows key and
 * media (volume) keys from working while the game has focus. In borderless
 * mode, force a plain non-exclusive foreground level instead.
 */

static HRESULT (WINAPI *next_DirectInput8Create)(
    HINSTANCE hinst,
    DWORD dwVersion,
    REFIID riidltf,
    LPVOID *ppvOut,
    LPUNKNOWN punkOuter
);

static HRESULT WINAPI hook_DirectInput8Create(
    HINSTANCE hinst,
    DWORD dwVersion,
    REFIID riidltf,
    LPVOID *ppvOut,
    LPUNKNOWN punkOuter
);
static HRESULT STDMETHODCALLTYPE my_IDirectInput8_CreateDevice(
    IDirectInput8A *self,
    REFGUID rguid,
    LPDIRECTINPUTDEVICE8A *pdev,
    LPUNKNOWN punkOuter
);
static HRESULT STDMETHODCALLTYPE my_IDirectInputDevice8_SetCooperativeLevel(
    IDirectInputDevice8A *self,
    HWND hwnd,
    DWORD flags
);

static const GUID gfx_guid_syskeyboard = {
    0x6F1D2B61, 0xD5A0, 0x11CF,
    { 0xBF, 0xC7, 0x44, 0x45, 0x53, 0x54, 0x00, 0x00 }
};

static const struct hook_symbol gfx_dinput_hooks[] = {
    {
        .name = "DirectInput8Create",
        .patch = hook_DirectInput8Create,
        .link = (void **) &next_DirectInput8Create,
    },
};

void gfx_hook_init(const struct gfx_config *cfg)
{
    assert(cfg != NULL);

    if (!cfg->enable) {
        return;
    }

    memcpy(&gfx_config, cfg, sizeof(*cfg));
    hook_table_apply(NULL, "user32.dll", gfx_hooks, _countof(gfx_hooks));
    hook_table_apply(
        NULL, "dinput8.dll", gfx_dinput_hooks, _countof(gfx_dinput_hooks));
}

static HRESULT WINAPI hook_DirectInput8Create(
    HINSTANCE hinst,
    DWORD dwVersion,
    REFIID riidltf,
    LPVOID *ppvOut,
    LPUNKNOWN punkOuter
)
{
    struct com_proxy *proxy;
    IDirectInput8AVtbl *vtbl;
    IDirectInput8A *api;
    HRESULT hr;

    hr = next_DirectInput8Create(hinst, dwVersion, riidltf, ppvOut, punkOuter);

    dprintf("Gfx: DirectInput8Create hook hit (hr=%lx)\n", (unsigned long) hr);

    if (FAILED(hr) || ppvOut == NULL || *ppvOut == NULL ||
            !gfx_config.borderless) {
        return hr;
    }

    api = (IDirectInput8A *) *ppvOut;

    if (FAILED(com_proxy_wrap(&proxy, api, sizeof(*api->lpVtbl)))) {
        dprintf("Gfx: Failed to wrap IDirectInput8\n");

        return hr;
    }

    vtbl = proxy->vptr;
    vtbl->CreateDevice = my_IDirectInput8_CreateDevice;
    *ppvOut = proxy;

    return hr;
}

static HRESULT STDMETHODCALLTYPE my_IDirectInput8_CreateDevice(
    IDirectInput8A *self,
    REFGUID rguid,
    LPDIRECTINPUTDEVICE8A *pdev,
    LPUNKNOWN punkOuter
)
{
    struct com_proxy *proxy;
    struct com_proxy *dev_proxy;
    IDirectInputDevice8AVtbl *dev_vtbl;
    IDirectInputDevice8A *dev;
    HRESULT hr;

    proxy = com_proxy_downcast(self);
    hr = IDirectInput8_CreateDevice(
        (IDirectInput8A *) proxy->real, rguid, pdev, punkOuter);

    if (FAILED(hr) || pdev == NULL || *pdev == NULL) {
        return hr;
    }

    if (memcmp(rguid, &gfx_guid_syskeyboard, sizeof(GUID)) != 0) {
        return hr;
    }

    dev = *pdev;

    if (SUCCEEDED(com_proxy_wrap(&dev_proxy, dev, sizeof(*dev->lpVtbl)))) {
        dev_vtbl = dev_proxy->vptr;
        dev_vtbl->SetCooperativeLevel = my_IDirectInputDevice8_SetCooperativeLevel;
        *pdev = (IDirectInputDevice8A *) dev_proxy;
        dprintf("Gfx: Wrapped DirectInput system keyboard device\n");
    } else {
        dprintf("Gfx: Failed to wrap DirectInput keyboard device\n");
    }

    return hr;
}

static HRESULT STDMETHODCALLTYPE my_IDirectInputDevice8_SetCooperativeLevel(
    IDirectInputDevice8A *self,
    HWND hwnd,
    DWORD flags
)
{
    struct com_proxy *proxy;
    DWORD new_flags;

    proxy = com_proxy_downcast(self);

    /* Drop exclusive access and the Windows-key block; keep it foreground */
    new_flags = flags & ~(DISCL_EXCLUSIVE | DISCL_NOWINKEY | DISCL_BACKGROUND);
    new_flags |= DISCL_NONEXCLUSIVE | DISCL_FOREGROUND;

    dprintf("Gfx: Keyboard SetCooperativeLevel hwnd=%p flags=%lx -> %lx\n",
            hwnd, (unsigned long) flags, (unsigned long) new_flags);

    return IDirectInputDevice8_SetCooperativeLevel(
        (IDirectInputDevice8A *) proxy->real, hwnd, new_flags);
}

static BOOL WINAPI hook_ShowWindow(HWND hWnd, int nCmdShow)
{
    dprintf("Gfx: ShowWindow hook hit\n");

    if (!gfx_config.framed && nCmdShow == SW_RESTORE) {
        nCmdShow = SW_SHOW;
    }

    return next_ShowWindow(hWnd, nCmdShow);
}

/*
 * Shared by the A and W CreateWindowEx hooks. Only top-level windows are
 * touched (no parent, so child and message-only windows are left alone).
 */
static void gfx_adjust_create_params(
    DWORD *dwExStyle,
    DWORD *dwStyle,
    int *X,
    int *Y,
    int *nWidth,
    int *nHeight,
    HWND hWndParent,
    HMENU hMenu
)
{
    RECT rect;

    if (hWndParent != NULL) {
        return;
    }

    if (gfx_config.borderless) {
        /* Never create the window always-on-top */
        *dwExStyle &= ~WS_EX_TOPMOST;
    }

    if (gfx_config.windowed)
    {
        if (gfx_config.framed)
            *dwStyle |= WS_BORDER | WS_CAPTION | WS_MINIMIZEBOX | WS_SYSMENU;
        else
            *dwStyle = WS_POPUP | (*dwStyle & WS_VISIBLE);

        rect.left = ((*X == CW_USEDEFAULT) ? 0 : *X);
        rect.top = ((*Y == CW_USEDEFAULT) ? 0 : *Y);
        rect.right = rect.left + *nWidth;
        rect.bottom = rect.top + *nHeight;

        // Don't care if it's ok or not, since we are creating window and we can't just return a NULL
        AdjustWindowRect(&rect, *dwStyle, !!hMenu);

        *X = ((*X == CW_USEDEFAULT) ? *X : rect.left);
        *Y = ((*Y == CW_USEDEFAULT) ? *Y : rect.top);
        *nWidth = rect.right - rect.left;
        *nHeight = rect.bottom - rect.top;
    }
}

static HWND WINAPI hook_CreateWindowExA(
    DWORD dwExStyle,
    LPCSTR lpClassName,
    LPCSTR lpWindowName,
    DWORD dwStyle,
    int X,
    int Y,
    int nWidth,
    int nHeight,
    HWND hWndParent,
    HMENU hMenu,
    HINSTANCE hInstance,
    LPVOID lpParam
)
{
    dprintf("Gfx: CreateWindowExA hook hit (exstyle=%lx style=%lx parent=%p)\n",
            (unsigned long) dwExStyle, (unsigned long) dwStyle, hWndParent);

    gfx_adjust_create_params(
        &dwExStyle, &dwStyle, &X, &Y, &nWidth, &nHeight, hWndParent, hMenu);

    return next_CreateWindowExA(
        dwExStyle,
        lpClassName,
        lpWindowName,
        dwStyle,
        X,
        Y,
        nWidth,
        nHeight,
        hWndParent,
        hMenu,
        hInstance,
        lpParam
    );
}

static HWND WINAPI hook_CreateWindowExW(
    DWORD dwExStyle,
    LPCWSTR lpClassName,
    LPCWSTR lpWindowName,
    DWORD dwStyle,
    int X,
    int Y,
    int nWidth,
    int nHeight,
    HWND hWndParent,
    HMENU hMenu,
    HINSTANCE hInstance,
    LPVOID lpParam
)
{
    HWND hwnd;

    dprintf("Gfx: CreateWindowExW hook hit (exstyle=%lx style=%lx parent=%p)\n",
            (unsigned long) dwExStyle, (unsigned long) dwStyle, hWndParent);

    gfx_adjust_create_params(
        &dwExStyle, &dwStyle, &X, &Y, &nWidth, &nHeight, hWndParent, hMenu);

    hwnd = next_CreateWindowExW(
        dwExStyle,
        lpClassName,
        lpWindowName,
        dwStyle,
        X,
        Y,
        nWidth,
        nHeight,
        hWndParent,
        hMenu,
        hInstance,
        lpParam
    );

    gfx_on_window_created(hwnd, hWndParent);

    return hwnd;
}

static BOOL WINAPI hook_SetWindowPos(
    HWND hWnd,
    HWND hWndInsertAfter,
    int X,
    int Y,
    int cx,
    int cy,
    UINT uFlags
)
{
    if (gfx_config.borderless) {
        dprintf("Gfx: SetWindowPos hWnd=%p after=%p pos=(%d,%d) size=%dx%d flags=%x\n",
                hWnd, hWndInsertAfter, X, Y, cx, cy, uFlags);
    }

    if (gfx_config.borderless && hWndInsertAfter == HWND_TOPMOST) {
        dprintf("Gfx: Stripped HWND_TOPMOST from SetWindowPos\n");
        hWndInsertAfter = HWND_NOTOPMOST;
    }

    if (gfx_config.borderless && hWnd == gfx_main_hwnd && !gfx_util_placing) {
        /*
         * The game sizes its own window to its render resolution right after
         * we placed it. Keep our placement (ini width/height, monitor, or
         * fill) and only let it change visibility/z-order.
         */
        if (!(uFlags & SWP_NOMOVE) || !(uFlags & SWP_NOSIZE)) {
            dprintf("Gfx: Ignoring the game's own move/resize of its window\n");
        }

        uFlags |= SWP_NOMOVE | SWP_NOSIZE;
    }

    return next_SetWindowPos(hWnd, hWndInsertAfter, X, Y, cx, cy, uFlags);
}

static BOOL WINAPI hook_ClipCursor(const RECT *lpRect)
{
    if (gfx_config.borderless) {
        /* Let the cursor leave the window (e.g. to other monitors) */
        return next_ClipCursor(NULL);
    }

    return next_ClipCursor(lpRect);
}

static LONG WINAPI hook_SetWindowLongA(HWND hWnd, int nIndex, LONG dwNewLong)
{
    if (gfx_config.borderless && nIndex == GWL_EXSTYLE) {
        dwNewLong &= ~WS_EX_TOPMOST;
    }

    if (gfx_config.borderless && nIndex == GWL_STYLE) {
        LONG requested = dwNewLong;

        /* Keep the window frameless if the game tries to put a frame back */
        dwNewLong &= ~(LONG) (WS_CAPTION | WS_BORDER | WS_DLGFRAME |
            WS_THICKFRAME | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX);
        dwNewLong |= (LONG) WS_POPUP;

        dprintf("Gfx: SetWindowLongA(GWL_STYLE) %lx -> %lx\n",
                (unsigned long) requested, (unsigned long) dwNewLong);
    }

    return next_SetWindowLongA(hWnd, nIndex, dwNewLong);
}

static BOOL WINAPI hook_RegisterHotKey(
    HWND hWnd,
    int id,
    UINT fsModifiers,
    UINT vk
)
{
    /* Always log, so we can see what the game grabs system-wide */
    dprintf("Gfx: RegisterHotKey hWnd=%p id=%d mods=%x vk=%x\n",
            hWnd, id, fsModifiers, vk);

    if (gfx_config.borderless &&
            vk >= VK_VOLUME_MUTE && vk <= VK_VOLUME_UP) {
        /* Don't let the game swallow the system volume keys */
        dprintf("Gfx: Skipped RegisterHotKey for volume key vk=%x\n", vk);

        return TRUE;
    }

    return next_RegisterHotKey(hWnd, id, fsModifiers, vk);
}

/*
 * The game turns a touch's screen position into game coordinates with
 * MapWindowPoints(screen -> client) and uses the result as-is, assuming the
 * window's client area is the same size as its render resolution. When the
 * window has been resized (ini width/height, or borderless=2), rescale the
 * touch position around the window's client origin so the game's own
 * conversion lands on the right game coordinate.
 */
static BOOL WINAPI hook_GetTouchInputInfo(
    HANDLE hTouchInput,
    UINT cInputs,
    void *pInputs,
    int cbSize
)
{
    BOOL ok;
    RECT rc;
    POINT origin;
    LONG cw;
    LONG ch;
    UINT i;

    ok = next_GetTouchInputInfo(hTouchInput, cInputs, pInputs, cbSize);

    if (!ok || pInputs == NULL || cbSize < 8 || !gfx_config.borderless ||
            gfx_main_hwnd == NULL ||
            gfx_util_bb_width == 0 || gfx_util_bb_height == 0) {
        return ok;
    }

    origin.x = 0;
    origin.y = 0;

    if (!GetClientRect(gfx_main_hwnd, &rc) ||
            !ClientToScreen(gfx_main_hwnd, &origin)) {
        return ok;
    }

    cw = rc.right - rc.left;
    ch = rc.bottom - rc.top;

    if (cw <= 0 || ch <= 0 ||
            (cw == (LONG) gfx_util_bb_width && ch == (LONG) gfx_util_bb_height)) {
        return ok;
    }

    for (i = 0; i < cInputs; i++) {
        /* TOUCHINPUT starts with LONG x, y in hundredths of a screen pixel */
        LONG *xy = (LONG *) ((BYTE *) pInputs + (size_t) i * (size_t) cbSize);
        double x = xy[0] / 100.0;
        double y = xy[1] / 100.0;

        x = origin.x + (x - origin.x) * (double) gfx_util_bb_width / (double) cw;
        y = origin.y + (y - origin.y) * (double) gfx_util_bb_height / (double) ch;

        xy[0] = (LONG) (x * 100.0 + (x >= 0 ? 0.5 : -0.5));
        xy[1] = (LONG) (y * 100.0 + (y >= 0 ? 0.5 : -0.5));
    }

    return ok;
}
