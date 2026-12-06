# CrossBeats Rev Toolkit

A toolkit for running **crossbeats REV. SUNRISE** without SEGA's online service. It bundles two projects, each trimmed down and improved to support this one game:

| Component | What it does | Docs |
| --------- | ------------ | ---- |
| [`artemis`](artemis/) | Network service emulator (ALL.NET and the game's server-side services) | [artemis/readme.md](artemis/readme.md) |
| [`segatools`](segatools/) | Loaders and hardware emulators for the Nu and ALLS platforms | [segatools/README.md](segatools/README.md) |

## Supported game

* Crossbeats REV. SUNRISE

## Features

<details>
<summary>Click to show feature details</summary>

* **No music selection timeout**: the timer on the music selection screen is set to infinite.
* **More songs**: loads more songs than the original offline patch.
* **Borderless window mode**: run the game borderless instead of being forced into fullscreen.
* **No aime password prompt**: the 4-digit passcode keypad is skipped when logging in with an existing aime profile.
* **Automatic song mounting**: every folder under the game's `Mount\Option` directory whose name starts with `0` (`0000`, `0001`, ... `0068`, `0100`, ...) is mounted automatically, instead of the fixed list hardcoded in the original exe. `9999` is still mounted first.
* **Pause when not focused**: set `pauseWhenNotFocused` in the `[gfx]` section of `segatools.ini` to choose whether the game keeps rendering in the background when its window isn't selected.
* **Resolution / window size**: set `width` and `height` in the `[gfx]` section of `segatools.ini` (both must be set; the game's own 1920x1080 is used by default).

</details>

## Controls

<details>
<summary>Click to show keyboard bindings</summary>

| Key | Action |
| --- | ------ |
| `C` | Add a coin |
| Hold `Enter` | Scan the virtual aime card (holding is required, a quick tap does not register) |
| `Space` | Test button (operator menu) |
| `H` | Service button |
| `Up` / `Down` | Menu up / down |
| `Esc` | Menu back / exit |

All keys can be rebound in `segatools.ini` (`[revio]` and `[aime]` sections) using [virtual-key codes](https://docs.microsoft.com/en-us/windows/win32/inputdev/virtual-key-codes).

</details>

## Setup

<details>
<summary>Click to show setup instructions</summary>

The **game folder** is the folder that contains the game exe, `inject.exe` and `cxbhook.dll`, with the `artemis` folder inside it. The examples below use `C:\cxbs`, but any location works. Run commands from the game folder. For more background, see the upstream [ARTEMiS Windows install guide](artemis/docs/INSTALL_WINDOWS.md).

The helper files are in [`scripts/`](scripts/):

| File | Purpose |
| ---- | ------- |
| [`crossbeats_sunrise.bat`](scripts/crossbeats_sunrise.bat) | Starts ARTEMiS, then launches the game |
| [`set_ip.ps1`](scripts/set_ip.ps1) | Writes your PC's LAN IP into `segatools.ini` and ARTEMiS's `config/core.yaml` |
| [`segatools.ini`](scripts/segatools.ini) | Example segatools config (borderless mode, key bindings, relative paths) |

Copy all three into the game folder.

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
python dbutils.py create
```

### 3. Create the database

Open the MariaDB client, log in as root, and run the following, replacing `<password>` with a password you choose:

```sql
CREATE USER 'aime'@'localhost' IDENTIFIED BY '<password>';
CREATE DATABASE aime;
GRANT Alter,Create,Delete,Drop,Index,Insert,References,Select,Update ON aime.* TO 'aime'@'localhost';
```

Make sure the same password is set in ARTEMiS's `config/core.yaml`, then import the song data (from the `artemis` folder, with the venv active):

```bat
python read.py --game SDCA --version 2 --binfolder titles/cxb/data
```

### 4. Configure segatools

Copy the contents of the built `cxb.zip` into the game folder, plus [`scripts/segatools.ini`](scripts/segatools.ini). Its paths are relative to the game folder:

```ini
[vfs]
amfs=AMFS
option=Mount\Option
appdata=APPDATA
```

The `[dns]` `default` address and the `title` address must be your server PC's LAN IP (`127.0.0.1` and `localhost` are rejected). Let `set_ip.ps1` write it into both `segatools.ini` and ARTEMiS's `config/core.yaml` (backups are saved as `.bak_ip`):

```bat
powershell -ExecutionPolicy Bypass -File set_ip.ps1                 :: auto-detects this PC's LAN IP and asks you to confirm
powershell -ExecutionPolicy Bypass -File set_ip.ps1 192.168.1.50    :: uses the IP you give it
powershell -ExecutionPolicy Bypass -File set_ip.ps1 -DryRun         :: shows the changes without writing anything
```

**Building segatools (developers only):**

```bat
cd C:\cxbs\segatools-src
.\docker-build.bat
```

The build produces `segatools-src\build\zip\segatools.zip\cxb.zip`. Copy its contents into the game folder.

### 5. Device folder

Segatools reads its emulated hardware files from a `DEVICE` folder in the game folder (the paths are set in `segatools.ini`). The release zip includes it. If you're setting it up by hand:

| File | Required | Notes |
| ---- | -------- | ----- |
| `ca.crt` | Yes | Billing certificate. Copy it from [`segatools/pki/ca.crt`](segatools/pki/ca.crt). |
| `billing.pub` | Yes | Billing public key. Copy it from [`segatools/pki/billing.pub`](segatools/pki/billing.pub). It must match the private key ARTEMiS uses for billing (`artemis/cert/billing.key`), so don't change one without the other. |
| `aime.txt` | No | A text file with your 20-digit Aime card ID. If it's missing, segatools generates a random ID. Create the file to keep the same profile between runs. |
| `eeprom.bin`, `sram.bin` | No | Created automatically as blank files on first run. |

### 6. Launch

Run `crossbeats_sunrise.bat`. It starts ARTEMiS in its own window, waits 4 seconds, then injects `cxbhook.dll` into the game exe. The patched game exe, `Rev_v11_automount.exe`, is included in the release zip. Its name is set by `GAME_EXE` at the top of the script, so edit it there if you use a different exe.

If the game can't connect, allow inbound TCP 80, 8443 and 22345 in Windows Firewall.

To run the server on its own, from the `artemis` folder:

```bat
venv\Scripts\activate
python index.py
```

### 7. Add songs

Put song folders in `Mount\Option` inside the game folder (see [Features](#features)). If you ever edit `resource\ArchiveList\MusicArchiveList.csv`, run this from the game folder afterwards to normalise line endings and trailing commas:

```powershell
$p=Join-Path $PWD 'resource\ArchiveList\MusicArchiveList.csv'
$lines=([IO.File]::ReadAllText($p) -split "\r?\n") | Where-Object { $_.Trim() -ne '' } | ForEach-Object { if ($_.EndsWith(',')) { $_ } else { $_ + ',' } }
[IO.File]::WriteAllText($p,($lines -join "`r`n"),(New-Object Text.UTF8Encoding $false))
```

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

On the main computer:

```bat
mariadb-dump -h 127.0.0.1 -u root -p --single-transaction --routines --triggers --events --default-character-set=utf8mb4 --databases aime --result-file=aime_backup.sql
```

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

and import the backup:

```bat
mariadb -u root -p < aime_backup.sql
```

</details>

## Credits

<details>
<summary>Click to show credits</summary>

This toolkit is built on the work of these projects, modified here to support crossbeats REV. SUNRISE only:

* [ARTEMiS](https://gitea.tendokyu.moe/Hay1tsme/artemis): network service emulator, by Hay1tsme and contributors
* [Segatools](https://gitea.tendokyu.moe/Hay1tsme/segatools): loaders and hardware emulators, originally by Hay1tsme and contributors

See the original repositories for their full documentation, supported games and credits, and the `LICENSE` files in this repository for license terms.

</details>