# CrossBeats-Rev-Toolkit

A toolkit for running **crossbeats REV. SUNRISE** without SEGA's online service. It bundles two projects, each trimmed down to support this one game:

| Component | What it does | Docs |
| --------- | ------------ | ---- |
| [`artemis`](artemis/) | Network service emulator (ALL.NET and the game's server-side services) | [artemis/readme.md](artemis/readme.md) |
| [`segatools`](segatools/) | Loaders and hardware emulators for the Nu and ALLS platforms | [segatools/README.md](segatools/README.md) |

## Supported game

* crossbeats REV. SUNRISE

## Getting started

1. Set up the server by following the install guides in [`artemis/docs`](artemis/docs/) (Windows, Linux or Docker).
2. Import the game data and configure the server as described in [`artemis/docs/game_specific_info.md`](artemis/docs/game_specific_info.md).
3. Configure the game loader and hardware emulation with [`segatools`](segatools/README.md).

## Credits

This toolkit is based on [ARTEMiS](artemis/readme.md) and [Segatools](segatools/README.md). See each project's own documentation and license for details.
