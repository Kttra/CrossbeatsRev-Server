# CrossBeats Rev Server

A solution for running **Crossbeats Rev. Sunrise** locally, without SEGA's online service. It bundles multiple projects, each trimmed down and improved to support this one game. This project also features additional enhancements and settings that make playing the game better.

| Component | What it does | Docs |
| --------- | ------------ | ---- |
| [`artemis`](artemis/) | The game server. Handles aime card login and Crossbeats Rev. Sunrise's requests (profiles, scores, game settings and song data), all saved to a MariaDB database. Also includes an admin [TUI](#artemis-tui) to manage the db. | [artemis/readme.md](artemis/readme.md) |
| [`segatools`](segatools/) | Lets the game run on a normal PC. `inject.exe` loads `cxbhook.dll` into the game exe, which emulates the cabinet hardware (keyboard controls, virtual aime card, `DEVICE` files) and points the game's network traffic to the ARTEMiS server. Configured in `segatools.ini` | [segatools/README.md](segatools/README.md) |
| [`Rev_v11_patched.exe`](scripts/) | Original crossbeats launch executable file updated with quality of life features | [features](#features) |

## Supported game

* Crossbeats Rev. Sunrise

## Features

* **Score and game setting saving**: your scores and game settings are saved to the local server's database, so they carry over between play sessions.
* **No music selection timeout**: the timer on the music selection screen is set to infinite.
* **More songs**: loads more songs than the original 1.0 offline patch (if anyone has files for missing songs like the ios songs, please contact me).
* **Borderless window mode**: run the game borderless instead of being forced into fullscreen.
* **No aime password prompt**: the 4-digit passcode keypad is skipped when logging in with an existing aime profile.
* **Automatic content mounting**: every folder under the game's `Mount\Option` directory whose name starts with `0` (`0000`, `0001`, ... `0068`, `0100`, ...) is mounted automatically, instead of the fixed list hardcoded in the original exe. `9999` is still mounted first.
* **Pause when not focused**: set `pauseWhenNotFocused` in the `[gfx]` section of `segatools.ini` to choose whether the game keeps rendering in the background when its window isn't selected (only activates 50 seconds after launch so the game can connect to artemis without being interrupted). Defaults to `0` (the game keeps rendering).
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

Download `crossbeats-rev-server-v<version>.zip` from the releases page and **extract it into your game folder**, the folder that contains the game exe (for example `C:\cxbs`). The examples below use `C:\cxbs`, but any location works as long as you adjust the paths. Run commands from the game folder.

The zip contains the ARTEMiS server (with a default `config`), `crossbeats_sunrise.bat`, the helper `scripts`, `segatools.ini`, the `DEVICE` folder, `inject.exe`, `cxbhook.dll`, the patched game exe `Rev_v11_patched.exe`, and `CommIo.dll` (with the original saved as `CommIo.dll.orig`). See [Game folder reference](#game-folder-reference) for what each file is. It does not include the game itself, Python or MariaDB. If you already have a `segatools.ini` or `core.yaml` you want to keep, back them up first because the zip replaces them.

**Updating an existing install:** download `crossbeats-rev-server-v<version>-update.zip` instead and extract it over your game folder (choose to overwrite when asked). It has the same contents as the full zip except for `artemis\config\core.yaml` and `segatools.ini`, so your database password, aimedb key, IP address and key bindings are not touched. Everything else is replaced, including `CommIo.dll`. For more background on ARTEMiS itself, see the [ARTEMiS Windows install guide](artemis/docs/INSTALL_WINDOWS.md).

### 1. Install prerequisites

* [Python 3.11](https://www.python.org/downloads/release/python-3119/): on that page, download **Windows installer (64-bit)** (3.11.9 is the last 3.11 release with a Windows installer). Tick **Add python.exe to PATH** on the first screen. The installer also installs the `py` launcher used in the commands below, so you don't need anything else. If `py -3.11` is later not recognized, run the installer again, choose **Modify**, and make sure **py launcher** is ticked.
* [MariaDB](https://mariadb.org/download/): choose **Windows**, **x86_64** and the **MSI package**, then download and run it. Remember the root password you set during the install.

### 2. Set up ARTEMiS

In a new Command Prompt, run these one at a time:

```bat
cd C:\cxbs\artemis
py -3.11 -m venv venv
venv\Scripts\activate.bat
pip install -r requirements.txt
```

### 3. Create the database

Run `scripts\db_setup.bat`. It asks for the MariaDB root password (the one you set when installing MariaDB) and for a password to give the `aime` database user (be sure to remember it, the next step asks for it), then creates the `aime` database and user:

```bat
scripts\db_setup.bat
```

If it says it can't find MariaDB, run it as `scripts\db_setup.bat -MariaDbBin "C:\path\to\MariaDB\bin"` (the folder that contains `mariadb.exe`). It is safe to run again: an existing database is left as it is, and if the `aime` user already exists its password is set to the one you type.

<details>
<summary><b>Or do it manually:</b></summary>

Open the MariaDB client, log in as root, and run the following, replacing `<password>` with a password you choose:

```sql
CREATE USER 'aime'@'localhost' IDENTIFIED BY '<password>';
CREATE DATABASE aime;
GRANT Alter,Create,Delete,Drop,Index,Insert,References,Select,Update ON aime.* TO 'aime'@'localhost';
```

</details>

### 4. Configure ARTEMiS and segatools

Both config files need your server PC's LAN IP (`127.0.0.1` is rejected for `segatools.ini` because the games refuse loopback addresses), and ARTEMiS's `config\core.yaml` also needs the database password you chose in step 3. Run `scripts\config_setup.bat` to set all of this. It auto-detects the IP and asks you to confirm it, then asks for the database password (press Enter to leave it unchanged):

```bat
scripts\config_setup.bat                :: asks for the IP (auto-detected) and the database password
scripts\config_setup.bat 192.168.1.50   :: uses the IP you give it
scripts\config_setup.bat -DryRun        :: shows the changes without writing anything
```

It updates `segatools.ini` (`[dns]` `default` and `title`) and `artemis\config\core.yaml` (`server` → `listen_address` and `hostname`, `database` → `password`). Backups of the changed files are saved as `.bak_setup`. You can also edit these values manually instead.

**No network adapter?** If the PC has no Wi-Fi or Ethernet linked (`ipconfig` shows every adapter as *Media disconnected*), there is no LAN IP for the game to connect to. Add a static address to the loopback adapter instead, it needs no hardware and works for a same-machine connection:

```powershell
New-NetIPAddress -InterfaceAlias "Loopback Pseudo-Interface 1" -IPAddress 192.168.50.10 -PrefixLength 24
```

Then run `scripts\config_setup.bat 192.168.50.10` so `segatools.ini` dials that address, and ARTEMiS binds it as well. If you want to remove it, run:

```powershell
Remove-NetIPAddress -InterfaceAlias "Loopback Pseudo-Interface 1" -IPAddress 192.168.50.10 -Confirm:$false
```

### 5. Create the tables and import the songs

From the `artemis` folder, with the venv from step 2 still active (or re-run `venv\Scripts\activate.bat` in a new window) run the below commands. Version 2 means non-omni mix version and version 3 means omni-mix version. Most likely, your game is version 2 as I have been unsuccessful in finding version 3 online.

```bat
cd C:\cxbs\artemis
venv\Scripts\activate.bat
python dbutils.py create
python read.py --game SDCA --version 2 --binfolder titles/cxb/data
```

### 6. Launch

Run `crossbeats_sunrise.bat` from the game folder. It starts ARTEMiS in its own window, waits until ARTEMiS is listening on port 80 (up to 30 seconds), gives it a 5-second settle, then injects `cxbhook.dll` into the game exe. The exe name is set by `GAME_EXE` at the top of the script (`Rev_v11_patched.exe` by default), so edit it there if you use a different exe.

**Creating a user:** after the game loads, hold `Enter` to scan the virtual aime card and create a user. [This demo video](media/aime-user-creation-demo.mp4) shows the process. The first time, a random card ID is generated and saved to `DEVICE\aime.txt`. Your user is tied to that ID, so it persists as long as that file is there and the ID in it doesn't change (see [The DEVICE folder](#the-device-folder)).

If the game can't connect, allow inbound TCP 80, 8443, and 22345 in Windows Firewall. Also try checking your IP LAN address and make sure it is correct for `segatools.ini` and ARTEMiS's `core.yaml`.

To run the server on its own, from the `artemis` folder:

```bat
python index.py
```

### 7. Add songs (Optional)

Song files are located in `Mount\Option` inside of the game folder which means you may have a different version that contains less or more songs. It is possible to manually edit the song list through `..\artemis\titles\cxb\data\rss2\MusicArchiveList-NonOmni.csv` or `..\artemis\titles\cxb\data\rss2\MusicArchiveList.csv`. If you ever edit the song list, run the below commands in powershell to normalise line endings and trailing commas:

```powershell
$p = Join-Path $PWD 'artemis\titles\cxb\data\rss2\MusicArchiveList-NonOmni.csv'
$lines=([IO.File]::ReadAllText($p) -split "\r?\n") | Where-Object { $_.Trim() -ne '' } | ForEach-Object { if ($_.EndsWith(',')) { $_ } else { $_ + ',' } }
[IO.File]::WriteAllText($p,($lines -join "`r`n"),(New-Object Text.UTF8Encoding $false))
```

</details>

## Database maintenance

<details>
<summary>Click to show database details</summary>

### Backup Data

On your main computer, there are three ways to back up the database: the script (Method 1), the command (Method 2) or the [TUI](#artemis-tui) (Method 3). All three do the same thing.

<details>
<summary><b>Method 1: Script</b></summary>

Run [`scripts/db_backup.ps1`](scripts/db_backup.ps1) from the game folder:

```bat
powershell -ExecutionPolicy Bypass -File scripts\db_backup.ps1
```

It asks for the MariaDB root password and writes `aime_backup_<date>_<time>.sql` into the `backups` folder in the game folder (created if needed). Add `-File name.sql` to choose a different file name. If it says it can't find MariaDB, add `-MariaDbBin "C:\Program Files\MariaDB 13.1\bin"` (the folder that contains `mariadb-dump.exe`). The restore script takes the same option.

</details>

<details>
<summary><b>Method 2: Command</b></summary>

In Command Prompt:

```bat
cd C:\Program Files\MariaDB 13.1\bin
mariadb-dump -h 127.0.0.1 -u root -p --single-transaction --routines --triggers --events --default-character-set=utf8mb4 --databases aime --result-file=aime_backup.sql
```

</details>

<details>
<summary><b>Method 3: TUI</b></summary>

Run `python tui.py` from the `artemis` folder and choose **Backup Database** (see [ARTEMiS TUI](#artemis-tui)). It writes the same `aime_backup_<date>_<time>.sql` file into the `backups` folder.

</details>

On some installs the programs are named `mysqldump` and `mysql` instead of `mariadb-dump` and `mariadb`. Use whichever exists in MariaDB's `bin` folder (for example `C:\Program Files\MariaDB 13.1\bin`). The scripts and the TUI try both names.

Keep backups private, since they contain user data.

**Your aime card ID is saved too.** Your user is tied to the card ID in `DEVICE\aime.txt` (see [The DEVICE folder](#the-device-folder)), so the script and the TUI also copy it next to the database backup as `aime_backup_<date>_<time>.aime.txt`. Keep the two files together. Add `-SkipAimeFile` to the script to leave it out. Method 2 only dumps the database, so copy `DEVICE\aime.txt` yourself if you use it.

### Restore data on a new computer

Repeat the ARTEMiS install steps (without `dbutils.py create`) if the new computer has never been set up before:

```bat
cd artemis
py -3.11 -m venv venv
venv\Scripts\activate.bat
pip install -r requirements.txt
```

Then run `scripts\db_setup.bat` as in [step 3](#3-create-the-database) to create the `aime` database and user.

Then restore the backup using one of three methods: the script (Method 1), the command (Method 2) or the [TUI](#artemis-tui) (Method 3). All three do the same thing.

<details>
<summary><b>Method 1: Script</b></summary>

Put the `.sql` file in the `backups` folder (in the game folder, next to `scripts`) and run [`scripts/db_restore.ps1`](scripts/db_restore.ps1) from the game folder:

```bat
powershell -ExecutionPolicy Bypass -File scripts\db_restore.ps1
```

This uses `aime_backup*.sql` in the `backups` folder (or pass `-File name.sql`) and asks you to type `YES` before it overwrites the `aime` database. Before restoring, it saves the current data to `aime_backup_<date>_<time>_before_restore.sql` in the `backups` folder, and if that fails nothing is restored. Add `-SkipSafetyBackup` to skip this step. The safety backup is also skipped when the `aime` database doesn't exist yet, as on a new computer.

</details>

<details>
<summary><b>Method 2: Command</b></summary>

In Command Prompt, if you want to manually restore instead of using the existing scripts:

```bat
cd C:\Program Files\MariaDB 13.1\bin
mariadb -u root -p < aime_backup.sql
```

</details>

<details>
<summary><b>Method 3: TUI</b></summary>

Run `python tui.py` from the `artemis` folder, choose **Restore Database**, pick a backup from the list (or type a file name), enter the MariaDB root password and type `YES` to confirm (see [ARTEMiS TUI](#artemis-tui)).

</details>

**aime.txt:** if a `.aime.txt` file with the same name as the backup sits next to it (the backup script and the TUI create one), the restore puts it back as `DEVICE\aime.txt` so you log in as the same user. If a different `aime.txt` is already there, the script asks you to type `YES` before replacing it, and the one it replaces is kept as `aime_backup_<date>_<time>_before_restore.aime.txt` in the `backups` folder. Add `-SkipAimeFile` to the script to leave `aime.txt` alone. When restoring by hand (Method 2), copy the saved file to `DEVICE\aime.txt` yourself, or you will start as a new user.

### Connect and inspect (optional)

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
-- these commands are not required to run and are here as an example of editing the db
DELETE FROM cxb_static_music WHERE version = 2;
DELETE FROM cxb_static_music WHERE version = 3;
```

</details>

## Game folder reference

<details>
<summary>Click to show what is in the game folder and where it comes from</summary>

The **game folder** is the folder that contains the game exe. After extracting the release zip into it, it holds these files:

| Item | What it is | Source in this repository |
| ---- | ---------- | ------------------------- |
| `artemis\` | The ARTEMiS server. `config\` is a default copy of `example_config`; `cert\` holds the stock certificates | [`artemis/`](artemis/) |
| `scripts\` | Helper scripts for setting up the database and configs, and for database backups (see the table below) | [`scripts/`](scripts/) |
| `crossbeats_sunrise.bat` | Run this to play: starts ARTEMiS (unless it's already running), then launches the game. It lives in the game folder itself, not in `scripts` | [`scripts/crossbeats_sunrise.bat`](scripts/crossbeats_sunrise.bat) |
| `segatools.ini` | Segatools config: borderless mode, key bindings, paths relative to the game folder | [`segatools/dist/cxb/segatools.ini`](segatools/dist/cxb/segatools.ini) |
| `Rev_v11_patched.exe` | The patched game exe, see [Features](#features). Launched by `crossbeats_sunrise.bat` | [`scripts/`](scripts/) |
| `CommIo.dll`, `CommIo.dll.orig` | Updated `CommIo.dll` for the game, with the original kept as `CommIo.dll.orig`. Both go directly in the game folder | [`scripts/`](scripts/) |
| `inject.exe`, `cxbhook.dll` | Segatools loader and hook, injected into the game exe | Built from [`segatools/`](segatools/) |
| `DEVICE\` | Emulated hardware files, see the table below | `segatools/pki/` |

The helper scripts, all in `scripts\`:

| File | Purpose |
| ---- | ------- |
| [`config_setup.bat`](scripts/config_setup.bat) / [`config_setup.ps1`](scripts/config_setup.ps1) | Writes your PC's LAN IP into `segatools.ini` and ARTEMiS's `config/core.yaml`, and the database password into `core.yaml` (run the `.bat`, it calls the `.ps1`) |
| [`db_setup.bat`](scripts/db_setup.bat) / [`db_setup.ps1`](scripts/db_setup.ps1) | Creates the ARTEMiS database and its `aime` user in MariaDB (setup step 3; run the `.bat`, it calls the `.ps1`) |
| [`db_backup.ps1`](scripts/db_backup.ps1) | Backs up the ARTEMiS database (see [Database maintenance](#database-maintenance)) |
| [`db_restore.ps1`](scripts/db_restore.ps1) | Restores the ARTEMiS database from a backup |

These scripts work out the game folder themselves, as the folder above `scripts`. `crossbeats_sunrise.bat` uses the folder it is in.

### The DEVICE folder

Segatools reads its emulated hardware files from the `DEVICE` folder in the game folder (the paths are set in `segatools.ini`):

| File | Required | Notes |
| ---- | -------- | ----- |
| `ca.crt` | Yes | Billing certificate, from [`segatools/pki/ca.crt`](segatools/pki/ca.crt). |
| `billing.pub` | Yes | Billing public key, from [`segatools/pki/billing.pub`](segatools/pki/billing.pub). It must match the private key ARTEMiS uses for billing (`artemis/cert/billing.key`), so don't change one without the other. |
| `aime.txt` | No | Your 20-digit Aime card ID. Segatools generates a random one and saves it here the first time, and your user stays the same as long as this file is there and the ID in it doesn't change. Database backups save a copy of it next to the `.sql` file, see [Backup Data](#backup-data). You can also create it yourself to use a specific ID. |
| `eeprom.bin`, `sram.bin` | No | Created automatically as blank files on first run. |

### Setting up without the release zip

If you'd rather assemble the game folder yourself from a clone of this repository:

1. Copy the `artemis` folder into the game folder, then copy `artemis\example_config` to `artemis\config`.
2. Copy the `scripts` folder into the game folder, then move `scripts\crossbeats_sunrise.bat`, `scripts\Rev_v11_patched.exe`, `scripts\CommIo.dll` and `scripts\CommIo.dll.orig` up into the game folder itself.
3. Build segatools (see [Building a release](#building-a-release)) and copy `inject.exe` and `cxbhook.dll` from `segatools\build\zip\cxb\` into the game folder, along with `segatools\dist\cxb\segatools.ini`.
4. Create the `DEVICE` folder in the game folder and copy `ca.crt` and `billing.pub` into it.
5. Follow the [Setup](#setup) steps from step 1.

</details>

## ARTEMiS TUI

<details>
<summary>Click to show TUI instructions</summary>
   
<p align="center">
<img width="638" height="321" alt="image" src="https://github.com/user-attachments/assets/80668db5-dc87-4f5f-8427-6971cd6dd93b" />
</p>

The TUI is a text-based admin tool for managing the server's data (users, cards, arcades, machines, songs and database backups) without writing SQL. Start it from the `artemis` folder with the venv active:

```bat
cd C:\cxbs\artemis
venv\Scripts\activate.bat
pip install asciimatics
python tui.py
```

`asciimatics` is not in `requirements.txt`, so the `pip install` is needed once. The TUI reads `config\core.yaml` and talks to the database directly, so MariaDB must be running but the ARTEMiS server does not. Use `python tui.py --config <folder>` to read a different config folder. Move around with `Tab` and the arrow keys and press buttons with `Enter`.

| Menu | What you can do |
| ---- | --------------- |
| User Management | Create, look up, edit (name, email, password, role) and delete users. View a user's best scores and export them to CSV, or jump to one of their cards |
| Card Management | Create, look up, edit (user, access code, memo, locked / banned) and delete cards. Access codes are 20 digits |
| Arcade Management | Create, look up, edit and delete arcades |
| Machine Management | Create, look up, edit, reassign to another arcade and delete machines |
| Song List | The imported songs with artist and chart levels, with CSV export. It is empty until the songs are imported (setup step 5) |
| Backup Database | Save the `aime` database to a `.sql` file |
| Restore Database | Load a `.sql` backup back into the `aime` database |

Lookup screens search by the field you pick, and a blank search lists everything. After you select a result, it shows at the bottom of that management screen and the Edit / Delete buttons become available. Deleting a user also deletes their cards, profile and scores, deleting an arcade also deletes its machines, and none of it can be undone.

### CSV export

The **Song List** and **Player Scores** screens have an **Export CSV** button. Files are written to the `exports` folder in the game folder (created if needed), and the screen shows the file name.

| Screen | File | Columns |
| ------ | ---- | ------- |
| Song List | `songs_<date>_<time>.csv` | Code, title, artist, category and the level of each chart |
| Player Scores | `scores_<user>_<date>_<time>.csv` | Code, song, plays, best score and the score on each chart |

`<user>` is the username followed by the user ID. It starts with `None` if the account has no username.

### Backup and restore

These do the same job as `db_backup.ps1` and `db_restore.ps1` (see [Database maintenance](#database-maintenance)), and the files are interchangeable. Backups are written to, and listed from, the `backups` folder in the game folder (next to `artemis` and `scripts`).

Both screens ask for the MariaDB **user** (default `root`), **password**, **host** and **port** (defaults come from `core.yaml`). Use an account that can create databases, not the `aime` app user. The password is passed to the MariaDB tool through an environment variable, so it never appears on a command line. The **bin folder** box is only needed if the MariaDB tools are not found automatically (it looks on `PATH` and in `Program Files\MariaDB*\bin`).

* **Backup Database:** type a file name or leave it blank for `aime_backup_<date>_<time>.sql`. It will not overwrite an existing file. It also saves `DEVICE\aime.txt` (your aime card ID) next to it as `aime_backup_<date>_<time>.aime.txt`, and the result box tells you whether that was saved.
* **Restore Database:** pick a backup from the list (newest first), or type a file name or full path. This overwrites the tables in the database, so it only runs after you type `YES`. With **Safety backup** ticked (the default), it first saves the current data to `aime_backup_<date>_<time>_before_restore.sql` in the `backups` folder, and if that backup fails nothing is restored. The safety backup is skipped when the database doesn't exist yet. It's safest to close the game and server first.

The restore screen also has an **Aime card ID** box (ticked by default). When it is ticked and a `.aime.txt` was saved with the backup, it is put back as `DEVICE\aime.txt`. If a different `aime.txt` is already there, the TUI replaces it without asking and keeps the old one as `aime_backup_<date>_<time>_before_restore.aime.txt` in the `backups` folder. Untick the box to leave `aime.txt` alone.

The screen stays still while a backup or restore runs, then shows the result or the error from the MariaDB tool.

</details>

## Building a release

<details>
<summary>Click to show release instructions (for maintainers)</summary>

The release zips are meant to be extracted straight into a user's game folder. One script builds both of them, including segatools.

**Before you start**

* Docker Desktop must be installed and running (the script builds segatools in Docker).
* `scripts\Rev_v11_patched.exe` must be the exe you want to ship.
* `segatools\dist\cxb\segatools.ini` is shipped exactly as it is in the repository, so check that it has the defaults you want (users change the IP with `scripts\config_setup.bat`). Don't edit the copy in `segatools\build`, it is overwritten by the build.

**Build the release**

1. From the repository root, run:

   ```bat
   make_release.bat
   ```

   It asks for a version, for example `1.0.0`, and names the files `crossbeats-rev-server-v1.0.0.zip` and `crossbeats-rev-server-v1.0.0-update.zip`. Leave it blank to get `crossbeats-rev-server.zip` and `crossbeats-rev-server-update.zip`.

2. The script first builds segatools with Docker (the first run is slow because it has to build the Docker image), which produces `segatools\build\zip\cxb\` with `inject.exe`, `cxbhook.dll` and the `DEVICE` files. Then it packages everything. It stops with an error if the build fails or a needed file is missing.

3. Two zips are written to the `release` folder. Upload both to the releases page:

   | Zip | For | Contents |
   | --- | --- | -------- |
   | `crossbeats-rev-server-v<version>.zip` | New installs | Everything |
   | `crossbeats-rev-server-v<version>-update.zip` | People who already have working configs | The same, without `artemis\config\core.yaml` and `segatools.ini`, so extracting it over an existing install doesn't change those configs |

**Options**

Extra arguments to `make_release.bat` are passed on to `make_release.ps1`. To skip the version prompt, run the script directly:

```bat
powershell -ExecutionPolicy Bypass -File make_release.ps1 -Version 1.0.0
```

| Option | What it does |
| ------ | ------------ |
| `-Version <x.y.z>` | Sets the version used in the zip names (a leading `v` is accepted) |
| `-SkipSegatoolsBuild` | Skips the Docker build and uses the existing output in `segatools\build`. Handy when only artemis or the scripts changed, but don't use it after changing anything in `segatools\` |
| `-OutDir <folder>` | Writes the zips to this folder instead of `release` |
| `-KeepStaging` | Keeps the `release\staging` folder (the unzipped bundle) so you can inspect it |

To build segatools on its own without making a release, run `.\docker-build.bat` from the `segatools` folder.

The full zip contains, at its top level:

| Item | Source |
| ---- | ------ |
| `artemis\` | The `artemis` folder, with `config\` made from `example_config` and only the stock certificates in `cert\` |
| `scripts\` | Everything in `scripts\` except the files that go directly in the game folder (listed below) |
| `DEVICE\` | `ca.crt` and `billing.pub` from the segatools build |
| `crossbeats_sunrise.bat`, `Rev_v11_patched.exe`, `CommIo.dll`, `CommIo.dll.orig` | From `scripts\` |
| `inject.exe`, `cxbhook.dll` | From the segatools build (`segatools\build\zip\cxb\`) |
| `segatools.ini` | `segatools\dist\cxb\segatools.ini`, the file the segatools build packages (edit it there) |
| `README.md` | This file |

The update zip has the same layout, minus `artemis\config\core.yaml` and `segatools.ini`. Its other files, including the rest of `artemis\config` if there are any, are still replaced when it is extracted.

The script leaves out your own `artemis\config` (database password and aimedb key), `venv`, logs, `.git` folders and Docker files. It also stops with an error if it finds a database backup (`aime_backup*`), a `.bak` file, a log or `aime.txt` anywhere in the bundle.

</details>

## Credits

This project started when I came across ARTEMiS and Segatools, two amazing projects that I saw years ago but hadn't gotten around to trying them until recently. I ran into some issues getting them set up, so I wanted to write a guide made specifically for Crossbeats Rev. Sunrise. On top of that, the version of the game that's floating around (1.03.14) doesn't seem to work quite right with ARTEMiS out of the box (the original non-omni music list was crashing with it). I ended up making more and more edits to both projects, and eventually felt it was worth releasing my modified version in case anyone else wants to set it up themselves. I hope this project ends up being useful for someone.

Below are the projects that this one has branched off from:

* [ARTEMiS](https://gitea.tendokyu.moe/Hay1tsme/artemis): network service emulator, by Hay1tsme and contributors
* [Segatools](https://gitea.tendokyu.moe/Hay1tsme/segatools): loaders and hardware emulators, originally by Hay1tsme and contributors

See the original repositories for their full documentation, supported games, and differences.
