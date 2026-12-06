# CrossBeats-Rev-Toolkit

A toolkit for running **crossbeats REV. SUNRISE** without SEGA's online service. It bundles two projects, each trimmed down to support this one game:

| Component | What it does | Docs |
| --------- | ------------ | ---- |
| [`artemis`](artemis/) | Network service emulator (ALL.NET and the game's server-side services) | [artemis/readme.md](artemis/readme.md) |
| [`segatools`](segatools/) | Loaders and hardware emulators for the Nu and ALLS platforms | [segatools/README.md](segatools/README.md) |

## Supported game

* crossbeats REV. SUNRISE

## Features

* **No music selection timeout**: the timer on the music selection screen is set to infinite.
* **More songs**: loads more songs than the original offline patch.
* **Borderless window mode**: run the game borderless instead of being forced into fullscreen.
* **No aime password prompt**: the aime password prompt is skipped.
* **Automatic song mounting**: all songs in the game's `\Mount\Option` directory are mounted automatically.

## Controls

| Key | Action |
| --- | ------ |
| `C` | Add a coin |
| Hold `Enter` | Scan the virtual aime card |

## Getting started

1. Set up the server by following the install guides in [`artemis/docs`](artemis/docs/) (Windows, Linux or Docker).
2. Import the game data and configure the server as described in [`artemis/docs/game_specific_info.md`](artemis/docs/game_specific_info.md).
3. Configure the game loader and hardware emulation with [`segatools`](segatools/README.md).

## Credits

This toolkit is based on [ARTEMiS](artemis/readme.md) and [Segatools](segatools/README.md). See each project's own documentation and license for details.
