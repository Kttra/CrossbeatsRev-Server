
#include <windows.h>

#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <winuser.h>

#include "cxbhook/revio.h"
#include "cxbhook/cxb-dll.h"

#include "hook/procaddr.h"
#include "hook/table.h"

#include "util/dprintf.h"

/*
 * NOTE: Only cCommIo_Open, cCommIo_Close and cCommIo_GetStatus are hooked
 * (see revio_syms below). Coins, buttons, touch and volume are handled by the
 * CommIo.dll proxy in the game folder.
 */

static int my_cCommIo_Open(char *port);
static int my_cCommIo_Close(void);
static int my_cCommIo_GetStatus(void);

/* ---- Hook table ----------------------------------------------------- */
static struct hook_symbol revio_syms[] = {
	// { .name = "cCommIo_GetCoin", .patch = my_cCommIo_GetCoin },
    // { .name = "cCommIo_SetCoin", .patch = my_cCommIo_SetCoin},
    { .name = "cCommIo_Open",         .patch = my_cCommIo_Open },
    { .name = "cCommIo_Close",        .patch = my_cCommIo_Close },
    { .name = "cCommIo_GetStatus",    .patch = my_cCommIo_GetStatus },
    // { .name = "cCommIo_GetSwitch",    .patch = my_cCommIo_GetSwitch },
    // { .name = "cCommIo_GetTrigger",   .patch = my_cCommIo_GetTrigger },
    // { .name = "cCommIo_GetRelease",   .patch = my_cCommIo_GetRelease },
    // { .name = "cCommIo_GetVolume",    .patch = my_cCommIo_GetVolume },
    // { .name = "cCommIo_SetAmpVolume", .patch = my_cCommIo_SetAmpVolume },
    // { .name = "cCommIo_GetAmpVolume", .patch = my_cCommIo_GetAmpVolume },
    // { .name = "cCommIo_SetAmpMute",   .patch = my_cCommIo_SetAmpMute },
};

HRESULT revio_hook_init(struct revio_config *cfg)
{
    assert(cfg != NULL);

    if (!cfg->enable) {
        return S_FALSE;
    }

    dprintf("Revio: Hook enabled.\n");

    return proc_addr_table_push(
        NULL, "CommIo.dll", revio_syms, _countof(revio_syms));
}

/* ---- CommIo implementation ----------------------------------------- */

static int my_cCommIo_Open(char *port)
{
    dprintf("Revio: Open port %s\n", port);

    cxb_dll.revio_init();

    return 1;
}

static int my_cCommIo_Close(void)
{
    dprintf("Revio: Close\n");
    return 0;
}

static int my_cCommIo_GetStatus(void)
{
    return 1;
}

/*
 * ============================================================================
 * ============================================================================
 *
 *                              UNUSED CODE
 *
 *   Everything below this line is disabled (#if 0) and is not compiled.
 *   It is kept for reference: the coin / button / touch / volume handling is
 *   done by the CommIo.dll in the game folder instead.
 *
 *   To bring a hook back: move its code above this region, and uncomment its
 *   entry in revio_syms.
 *
 * ============================================================================
 * ============================================================================
 */

#if 0

static long my_cCommIo_GetCoin(void);
static int my_cCommIo_SetCoin(int coin_ct);
static int my_cCommIo_GetSwitch(void);
static int my_cCommIo_GetTrigger(void);
static int my_cCommIo_GetRelease(void);
static long my_cCommIo_GetVolume(void);
static int my_cCommIo_SetAmpVolume(int amp_id, long new_volume);
static int my_cCommIo_GetAmpVolume(int amp_id);
static int my_cCommIo_SetAmpMute(int amp_id, int a2);

static int amp_volume[] = {20, 20, 20};

/* Shared button state */
static int previous_button_state = 0;
static int pending_release_state = 0;
static int last_is_mouse_down = false;
static long last_logged_coin_count = -1;

/* ---- Mouse -> touch injection -------------------------------------- */

#define TOUCH_FLAG_INRANGE   0x00000002
#define TOUCH_FLAG_INCONTACT 0x00000004
#define TOUCH_FLAG_DOWN      0x00010000
#define TOUCH_FLAG_UPDATE    0x00020000
#define TOUCH_FLAG_UP        0x00040000

typedef BOOL (WINAPI *touch_init_t)(UINT32 max_count, DWORD mode);
typedef BOOL (WINAPI *touch_inject_t)(UINT32 count, const void *contacts);

static touch_init_t touch_init_fn;
static touch_inject_t touch_inject_fn;
static bool touch_tried = false;
static bool touch_ready = false;

static void touch_setup(void)
{
    HMODULE user32;

    touch_tried = true;

    user32 = GetModuleHandleA("user32.dll");

    if (user32 == NULL) {
        user32 = LoadLibraryA("user32.dll");
    }

    if (user32 == NULL) {
        dprintf("Revio: user32.dll unavailable\n");
        return;
    }

    touch_init_fn = (touch_init_t)(void *)
        GetProcAddress(user32, "InitializeTouchInjection");

    touch_inject_fn = (touch_inject_t)(void *)
        GetProcAddress(user32, "InjectTouchInput");

    if (touch_init_fn == NULL || touch_inject_fn == NULL) {
        dprintf("Revio: Touch injection APIs unavailable\n");
        return;
    }

    if (!touch_init_fn(1, 1)) {
        dprintf("Revio: InitializeTouchInjection failed: %lu\n",
            GetLastError());
        return;
    }

    touch_ready = true;
    dprintf("Revio: Mouse-to-touch injection enabled\n");
}

static void touch_send(LONG x, LONG y, DWORD flags)
{
    DWORD contact[34];

    memset(contact, 0, sizeof(contact));

    contact[0] = 2;
    contact[1] = 0;
    contact[3] = flags;
    contact[6] = (DWORD)x;
    contact[7] = (DWORD)y;

    if (!touch_inject_fn(1, contact)) {
        dprintf("Revio: InjectTouchInput failed: %lu\n",
            GetLastError());
    }
}

static void revio_update_mouse(void)
{
    bool down;
    POINT pt;
    HWND fg;
    DWORD pid = 0;

    if (!touch_tried) {
        touch_setup();
    }

    if (!touch_ready) {
        return;
    }

    down = (GetAsyncKeyState(VK_LBUTTON) & 0x8000) != 0;

    if (down && !last_is_mouse_down) {
        fg = GetForegroundWindow();

        if (fg != NULL) {
            GetWindowThreadProcessId(fg, &pid);
        }

        if (pid != GetCurrentProcessId()) {
            return;
        }
    }

    if (down) {
        if (!GetCursorPos(&pt)) {
            return;
        }

        touch_send(pt.x, pt.y,
            (last_is_mouse_down ? TOUCH_FLAG_UPDATE : TOUCH_FLAG_DOWN) |
            TOUCH_FLAG_INRANGE | TOUCH_FLAG_INCONTACT);
    }
    else if (last_is_mouse_down) {
        GetCursorPos(&pt);
        touch_send(pt.x, pt.y, TOUCH_FLAG_UP);
    }

    last_is_mouse_down = down;
}

/* ---- Operator buttons ---------------------------------------------- */

static int revio_read_state(void)
{
    uint16_t btns = 0;
    int state = 0;

    cxb_dll.revio_poll(&btns);

    if (btns & 0x01) state |= 1 << 0;
    if (btns & 0x10) state |= 1 << 1;
    if (btns & 0x04) state |= 1 << 2;
    if (btns & 0x08) state |= 1 << 3;
    if (btns & 0x02) state |= 1 << 8;

    if (state) {
        dprintf("Revio: INPUT raw=0x%04X mapped=0x%08X\n",
            btns, state);
    }

    return state;
}

/* ---- Disabled CommIo hooks ----------------------------------------- */

static long my_cCommIo_GetCoin(void)
{
    long coins = 0;

    revio_update_mouse();
    cxb_dll.revio_get_coins(&coins);

    if (coins != last_logged_coin_count) {
        dprintf("Revio: GetCoin changed %ld -> %ld\n",
            last_logged_coin_count, coins);
        last_logged_coin_count = coins;
    }

    return coins;
}

static int my_cCommIo_SetCoin(int coin_ct)
{
    cxb_dll.revio_set_coins(coin_ct);
    return 1;
}

static int my_cCommIo_GetSwitch(void)
{
    return 0;
}

/* Newly pressed buttons */
static int my_cCommIo_GetTrigger(void)
{
    int state;
    int pressed;
    int released;

    revio_update_mouse();

    /* Poll the controller exactly once. */
    state = revio_read_state();

    /* Calculate button transitions. */
    pressed = state & ~previous_button_state;
    released = previous_button_state & ~state;

    /* Save releases for GetRelease(). */
    pending_release_state |= released;

    /* Update previous state. */
    previous_button_state = state;

    if (pressed) {
        dprintf("Revio: Trigger state=0x%08X pressed=0x%08X\n",
            state, pressed);
    }

    return pressed;
}

/* Newly released buttons */
static int my_cCommIo_GetRelease(void)
{
    int released;

    released = pending_release_state;

    pending_release_state = 0;

    if (released) {
        dprintf("Revio: Release out=0x%08X\n", released);
    }

    return released;
}

static long my_cCommIo_GetVolume(void)
{
    return 0;
}

/* ---- Amplifier volume ----------------------------------------------- */

static int my_cCommIo_SetAmpVolume(int amp_id, long new_volume)
{
    if (amp_id < 0 || amp_id >= _countof(amp_volume)) {
        dprintf("Revio: SetAmpVolume INVALID id=%d\n", amp_id);
        return 0;
    }

    if (amp_volume[amp_id] != new_volume) {
        dprintf("Revio: SetAmpVolume CHANGED id=%d old=%d new=%ld\n",
            amp_id, amp_volume[amp_id], new_volume);
    }

    amp_volume[amp_id] = (int)new_volume;

    return 1;
}

static int my_cCommIo_GetAmpVolume(int amp_id)
{
    int volume = 0;

    if (amp_id >= 0 && amp_id < _countof(amp_volume)) {
        volume = amp_volume[amp_id];
    }

    dprintf("Revio: GetAmpVolume id=%d returning=%d\n",
        amp_id, volume);

    return volume;
}

static int my_cCommIo_SetAmpMute(int amp_id, int a2)
{
    dprintf("Revio: SetAmpMute id=%d value=%d\n", amp_id, a2);
    return 0;
}

#endif /* UNUSED CODE */
