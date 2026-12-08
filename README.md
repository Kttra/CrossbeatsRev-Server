# CrossBeats Rev Server

A solution for running **Crossbeats Rev. Sunrise** locally, without SEGA's online service. It bundles multiple projects, each trimmed down and improved to support this one game. This project also features additional enhancements and settings that make playing the game better.

| Component | What it does | Docs |
| --------- | ------------ | ---- |
| [`artemis`](artemis/) | Network service emulator (ALL.NET and the game's server-side services) | [artemis/readme.md](artemis/readme.md) |
| [`segatools`](segatools/) | Loaders and hardware emulators for the Nu and ALLS platforms | [segatools/README.md](segatools/README.md) |
| [`Rev_v11_patched.exe`](scripts/) | Original crossbeats launch executable file updated with new features | [features](#features) |

## Supported game

* Crossbeats Rev. Sunrise

## Features

* **No music selection timeout**: the timer on the music selection screen is set to infinite.
* **More songs**: loads more songs than the original 1.0 offline patch (if anyone has files for missing songs like the ios songs, please contact me).
* **Borderless window mode**: run the game borderless instead of being forced into fullscreen.
* **No aime password prompt**: the 4-digit passcode keypad is skipped when logging in with an existing aime profile.
* **Automatic content mounting**: every folder under the game's `Mount\Option` directory whose name starts with `0` (`0000`, `0001`, ... `0068`, `0100`, ...) is mounted automatically, instead of the fixed list hardcoded in the original exe. `9999` is still mounted first.
* **Pause when not focused**: set `pauseWhenNotFocused` in the `[gfx]` section of `segatools.ini` to choose whether the game keeps rendering in the background when its window isn't selected.
* **Resolution / window size**: set `width` and `height` in the `[gfx]` section of `segatools.ini` (both must be set, the game's own 1920x1080 is used by default).

## Controls

| Key | Action |
| --- | ------ |
| `C` | Add credit (max is 9) |
| Hold `Enter` | Scan the virtual aime card |
| `Space` | Test button (operator menu) |
| `H` | Headphone button (does nothing currently) |
| `Up` / `Down` | Menu up / down in operator menu |
| `Esc` | Menu back / exit in operator menu |

## Setup

<details>
<summary>Click to show setup instructions</summary>

Download `release.zip` from the releases page and **extract it into your game folder**, the folder that contains the game exe (for example `C:\cxbs`). The examples below use `C:\cxbs`, but any location works as long as you adjust the paths. Run commands from the game folder.

The zip contains the ARTEMiS server (with a default `config`), `crossbeats_sunrise.bat`, the helper `scripts`, `segatools.ini`, the `DEVICE` folder, `inject.exe`, `cxbhook.dll`, the patched game exe `Rev_v11_patched.exe`, and `CommIo.dll` (with the original saved as `CommIo.dll.orig`). See [Game folder reference](#game-folder-reference) for what each file is. It does not include the game itself, Python or MariaDB. If you already have a `segatools.ini` or `CommIo.dll` you want to keep, back them up first because the zip replaces them.

For more background on ARTEMiS itself, see the [ARTEMiS Windows install guide](artemis/docs/INSTALL_WINDOWS.md).

### 1. Install prerequisites

* Python 3.11 (tick **Add to PATH** in the installer)
* MariaDB (remember the root password you set)

### 2. Set up ARTEMiS

In a new Command Prompt, run these one at a time:

```bat
cd C:\cxbs\artemis
py -3.11 -m venv venv
venv\Scripts\activate.bat
pip install -r requirements.txt
python -m pip install starlette==0.52.1
```

### 3. Create the database and configure ARTEMiS

Open the MariaDB client, log in as root, and run the following, replacing `<password>` with a password you choose:

```sql
CREATE USER 'aime'@'localhost' IDENTIFIED BY '<password>';
CREATE DATABASE aime;
GRANT Alter,Create,Delete,Drop,Index,Insert,References,Select,Update ON aime.* TO 'aime'@'localhost';
```

Then edit `artemis\config\core.yaml`:

* `database` → `password`: the password you chose above.
* `aimedb` → `key`: **required.** The server won't start without it, and aimedb requests fail if it's wrong. ARTEMiS doesn't generate this key for you.
* `server` → `hostname`: your PC's LAN IP (step 4 can write this for you).

Finally, create the tables and import the song data (from the `artemis` folder, with the venv active):

```bat
python dbutils.py create
python read.py --game SDCA --version 2 --binfolder titles/cxb/data
```

### 4. Set your IP address

Both `segatools.ini` (`[dns]` `default` and `title`) and ARTEMiS's `config\core.yaml` need your server PC's LAN IP (`127.0.0.1` and `localhost` are rejected). `set_ip` writes it into both (backups are saved as `.bak_ip`). Double-click `scripts\set_ip.bat`, or run it from the game folder:

```bat
scripts\set_ip.bat                :: auto-detects this PC's LAN IP and asks you to confirm
scripts\set_ip.bat 192.168.1.50   :: uses the IP you give it
scripts\set_ip.bat -DryRun        :: shows the changes without writing anything
```

### 5. Launch

Run `crossbeats_sunrise.bat` from the game folder. It starts ARTEMiS in its own window, waits 4 seconds, then injects `cxbhook.dll` into the game exe. The exe name is set by `GAME_EXE` at the top of the script (`Rev_v11_patched.exe` by default), so edit it there if you use a different exe.

If the game can't connect, allow inbound TCP 80, 8443 and 22345 in Windows Firewall. Also try checking your IP LAN address and make sure it is correct for `segatools.ini` and ARTEMiS's `core.yaml`.

To run the server on its own, from the `artemis` folder:

```bat
venv\Scripts\activate
python index.py
```

### 6. Add songs

Put song folders in `Mount\Option` inside the game folder. If you ever edit `..\artemis\titles\cxb\data\rss2\MusicArchiveList-NonOmni.csv`, run this from the game folder afterwards to normalise line endings and trailing commas:

```powershell
$p = Join-Path $PWD 'artemis\titles\cxb\data\rss2\MusicArchiveList-NonOmni.csv'
$lines=([IO.File]::ReadAllText($p) -split "\r?\n") | Where-Object { $_.Trim() -ne '' } | ForEach-Object { if ($_.EndsWith(',')) { $_ } else { $_ + ',' } }
[IO.File]::WriteAllText($p,($lines -join "`r`n"),(New-Object Text.UTF8Encoding $false))
```

</details>

## Game folder reference

<details>
<summary>Click to show what is in the game folder and where it comes from</summary>

The **game folder** is the folder that contains the game exe. After extracting `release.zip` into it, it holds these files:

| Item | What it is | Source in this repository |
| ---- | ---------- | ------------------------- |
| `artemis\` | The ARTEMiS server. `config\` is a default copy of `example_config`; `cert\` holds the stock certificates | [`artemis/`](artemis/) |
| `scripts\` | Helper scripts for the IP address and database backups (see the table below) | [`scripts/`](scripts/) |
| `crossbeats_sunrise.bat` | Run this to play: starts ARTEMiS, then launches the game. It lives in the game folder itself, not in `scripts` | [`scripts/crossbeats_sunrise.bat`](scripts/crossbeats_sunrise.bat) |
| `segatools.ini` | Segatools config: borderless mode, key bindings, paths relative to the game folder. Goes in the game folder itself, not in `scripts` | [`scripts/segatools.ini`](scripts/segatools.ini) |
| `Rev_v11_patched.exe` | The patched game exe, see [Features](#features). Launched by `crossbeats_sunrise.bat` | [`scripts/`](scripts/) |
| `CommIo.dll`, `CommIo.dll.orig` | Updated `CommIo.dll` for the game, with the original kept as `CommIo.dll.orig`. Both go directly in the game folder | [`scripts/`](scripts/) |
| `inject.exe`, `cxbhook.dll` | Segatools loader and hook, injected into the game exe | Built from [`segatools/`](segatools/) |
| `DEVICE\` | Emulated hardware files, see the table below | `segatools/pki/` |

The helper scripts, all in `scripts\`:

| File | Purpose |
| ---- | ------- |
| [`set_ip.bat`](scripts/set_ip.bat) / [`set_ip.ps1`](scripts/set_ip.ps1) | Writes your PC's LAN IP into `segatools.ini` and ARTEMiS's `config/core.yaml` (run the `.bat`, it calls the `.ps1`) |
| [`db_backup.ps1`](scripts/db_backup.ps1) | Backs up the ARTEMiS database (see [Database maintenance](#database-maintenance)) |
| [`db_restore.ps1`](scripts/db_restore.ps1) | Restores the ARTEMiS database from a backup |

These scripts work out the game folder themselves, as the folder above `scripts`. `crossbeats_sunrise.bat` uses the folder it is in.

### The DEVICE folder

Segatools reads its emulated hardware files from the `DEVICE` folder in the game folder (the paths are set in `segatools.ini`):

| File | Required | Notes |
| ---- | -------- | ----- |
| `ca.crt` | Yes | Billing certificate, from [`segatools/pki/ca.crt`](segatools/pki/ca.crt). |
| `billing.pub` | Yes | Billing public key, from [`segatools/pki/billing.pub`](segatools/pki/billing.pub). It must match the private key ARTEMiS uses for billing (`artemis/cert/billing.key`), so don't change one without the other. |
| `aime.txt` | No | A text file with your 20-digit Aime card ID. If it's missing, segatools generates a random ID. Create the file to keep the same profile between runs. |
| `eeprom.bin`, `sram.bin` | No | Created automatically as blank files on first run. |

### Setting up without the release zip

If you'd rather assemble the game folder yourself from a clone of this repository:

1. Copy the `artemis` folder into the game folder, then copy `artemis\example_config` to `artemis\config`.
2. Copy the `scripts` folder into the game folder, then move `scripts\crossbeats_sunrise.bat`, `scripts\segatools.ini`, `scripts\Rev_v11_patched.exe`, `scripts\CommIo.dll` and `scripts\CommIo.dll.orig` up into the game folder itself.
3. Build segatools (see [Building a release](#building-a-release)) and copy `inject.exe` and `cxbhook.dll` from `segatools\build\zip\cxb\` into the game folder.
4. Create the `DEVICE` folder in the game folder and copy `ca.crt` and `billing.pub` into it.
5. Follow the [Setup](#setup) steps from step 1.

</details>

## Database maintenance

<details>
<summary>Click to show database details</summary>

Connect and inspect:

```bat
mariadb -u aime -p -h 127.0.0.1
```

```sql
USE aime;
SELECT COUNT(*) FROM cxb_static_music;
SELECT version, COUNT(*) AS records FROM cxb_static_music GROUP BY version;
SELECT COUNT(*) FROM aime_card;
SELECT * FROM aime_card;

-- remove imported songs for a version (e.g. before re-importing)
DELETE FROM cxb_static_music WHERE version = 2;
DELETE FROM cxb_static_music WHERE version = 3;
```

### Backup

On the main computer, use either the script or the command. Both do the same thing.

**Script:** run [`scripts/db_backup.ps1`](scripts/db_backup.ps1) from the game folder:

```bat
powershell -ExecutionPolicy Bypass -File scripts\db_backup.ps1
```

It asks for the MariaDB root password and writes `aime_backup_<date>_<time>.sql` into the `scripts` folder. Add `-File name.sql` to choose a different file name. If it says it can't find MariaDB, add `-MariaDbBin "C:\path\to\MariaDB\bin"` (the folder that contains `mariadb-dump.exe`). The restore script takes the same option.

**Command** (in Command Prompt):

```bat
mariadb-dump -h 127.0.0.1 -u root -p --single-transaction --routines --triggers --events --default-character-set=utf8mb4 --databases aime --result-file=aime_backup.sql
```

On some installs the programs are named `mysqldump` and `mysql` instead of `mariadb-dump` and `mariadb`. Use whichever exists in MariaDB's `bin` folder (for example `C:\Program Files\MariaDB 13.0\bin`). The scripts try both names.

Keep backups private, since they contain user data.

### Restore on a new computer

Repeat the ARTEMiS install steps (without `dbutils.py create`):

```bat
cd artemis
py -3.11 -m venv venv
venv\Scripts\activate.bat
pip install -r requirements.txt
python -m pip install starlette==0.52.1
```

Then in the MariaDB client, replacing `<password>` with your password:

```sql
CREATE USER 'aime'@'localhost' IDENTIFIED BY '<password>';
GRANT Alter,Create,Delete,Drop,Index,Insert,References,Select,Update ON aime.* TO 'aime'@'localhost';
```

Then restore the backup, using either the script or the command. Both do the same thing.

**Script:** put the `.sql` file in the `scripts` folder and run [`scripts/db_restore.ps1`](scripts/db_restore.ps1) from the game folder:

```bat
powershell -ExecutionPolicy Bypass -File scripts\db_restore.ps1
```

This uses the newest `aime_backup*.sql` in the `scripts` folder (or pass `-File name.sql`) and asks you to type `YES` before it overwrites the `aime` database.

**Command** (in Command Prompt, not PowerShell):

```bat
mariadb -u root -p < aime_backup.sql
```

</details>

## Building a release

<details>
<summary>Click to show release instructions (for maintainers)</summary>

The release zip is meant to be extracted straight into a user's game folder. A script builds it.

1. Build segatools (needs Docker):

   ```bat
   cd segatools
   .\docker-build.bat
   ```

   This produces `segatools\build\zip\cxb\` with `inject.exe`, `cxbhook.dll` and the `DEVICE` files.

2. Make sure `scripts\Rev_v11_patched.exe` is the exe you want to ship, then run this from the repository root:

   ```bat
   powershell -ExecutionPolicy Bypass -File make_release.ps1
   ```

   Add `-Version 1.0` to name the file `release-1.0.zip`.

3. The zip is written to `release\release.zip`. Upload it to the releases page.

The zip contains, at its top level:

| Item | Source |
| ---- | ------ |
| `artemis\` | The `artemis` folder, with `config\` made from `example_config` and only the stock certificates in `cert\` |
| `scripts\` | Everything in `scripts\` except the files that go directly in the game folder (listed below) |
| `DEVICE\` | `ca.crt` and `billing.pub` from the segatools build |
| `crossbeats_sunrise.bat`, `segatools.ini`, `Rev_v11_patched.exe`, `CommIo.dll`, `CommIo.dll.orig` | From `scripts\` |
| `inject.exe`, `cxbhook.dll` | From the segatools build |
| `README.md` | This file |

The script leaves out your own `artemis\config` (database password and aimedb key), `venv`, logs, `.git` folders and Docker files. It also stops with an error if it finds a database backup (`aime_backup*`), a `.bak` file, a log or `aime.txt` anywhere in the bundle.

</details>

## Credits

This solution has been modified and improved to better support and setup for Crossbeats Rev. Sunrise. Below are the projects that it has branched off from:

* [ARTEMiS](https://gitea.tendokyu.moe/Hay1tsme/artemis): network service emulator, by Hay1tsme and contributors
* [Segatools](https://gitea.tendokyu.moe/Hay1tsme/segatools): loaders and hardware emulators, originally by Hay1tsme and contributors

See the original repositories for their full documentation, supported games, and differences.
