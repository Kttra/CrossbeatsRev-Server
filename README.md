# CrossBeats Rev Server

A solution for running **Crossbeats Rev. Sunrise** without SEGA's online service. It bundles multiple projects, each trimmed down and improved to support this one game:

| Component | What it does | Docs |
| --------- | ------------ | ---- |
| [`artemis`](artemis/) | Network service emulator (ALL.NET and the game's server-side services) | [artemis/readme.md](artemis/readme.md) |
| [`segatools`](segatools/) | Loaders and hardware emulators for the Nu and ALLS platforms | [segatools/README.md](segatools/README.md) |
| [`Rev_v11_automount.exe`](scripts/) | Original crossbeats launch executable file updated with new features | [features](#features) |

## Supported game

* Crossbeats Rev. Sunrise

## Features

* **No music selection timeout**: the timer on the music selection screen is set to infinite.
* **More songs**: loads more songs than the original 1.0 offline patch.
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
| `H` | Service button |
| `Up` / `Down` | Menu up / down |
| `Esc` | Menu back / exit |

All keys can be rebound in `segatools.ini` (`[revio]` and `[aime]` sections) using [virtual-key codes](https://docs.microsoft.com/en-us/windows/win32/inputdev/virtual-key-codes).

## Setup

<details>
<summary>Click to show setup instructions</summary>

The **game folder** is the folder that contains the game exe, `inject.exe` and `cxbhook.dll`, with the `artemis` folder inside it. The examples below use `C:\cxbs`, but any location should work as long as you adjust the steps to your directory. Run commands from the game folder. For more background, see the documentation [ARTEMiS Windows install guide](artemis/docs/INSTALL_WINDOWS.md). For more simplified setup instructions, check the releases.

The helper files are in [`scripts/`](scripts/). Copy the whole `scripts` folder into the game folder (for example `C:\cxbs\scripts`), except `segatools.ini`, which belongs in the game folder itself (`C:\cxbs\segatools.ini`):

| File | Purpose |
| ---- | ------- |
| [`crossbeats_sunrise.bat`](scripts/crossbeats_sunrise.bat) | Starts ARTEMiS, then launches the game |
| [`set_ip.bat`](scripts/set_ip.bat) / [`set_ip.ps1`](scripts/set_ip.ps1) | Writes your PC's LAN IP into `segatools.ini` and ARTEMiS's `config/core.yaml` (run the `.bat`, it calls the `.ps1`) |
| [`db_backup.ps1`](scripts/db_backup.ps1) | Backs up the ARTEMiS database (see [Database maintenance](#database-maintenance)) |
| [`db_restore.ps1`](scripts/db_restore.ps1) | Restores the ARTEMiS database from a backup |
| [`segatools.ini`](scripts/segatools.ini) | Example segatools config (borderless mode, key bindings, relative paths). Goes in the game folder, not in `scripts` |

The scripts work out the game folder themselves, as the folder above `scripts`.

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

Then configure ARTEMiS. If `artemis\config` doesn't exist yet, copy the `artemis\example_config` folder to `artemis\config`, and edit `config\core.yaml`:

* `database` → `password`: the password you chose above.
* `aimedb` → `key`: **required.** The server won't start without it, and aimedb requests fail if it's wrong. ARTEMiS doesn't generate this key for you.
* `server` → `hostname`: your PC's LAN IP (`set_ip.bat` in step 4 can write this for you).

Finally, create the tables and import the song data (from the `artemis` folder, with the venv active):

```bat
python dbutils.py create
python read.py --game SDCA --version 2 --binfolder titles/cxb/data
```

### 4. Configure segatools

A template segatools config file is provided here: [`scripts/segatools.ini`](scripts/segatools.ini). Copy it to the game folder (next to the game exe, not inside `scripts`). Its paths are relative to the game folder. The `[dns]` `default` address and the `title` address must be your server PC's LAN IP (`127.0.0.1` and `localhost` are rejected). Let `set_ip` write it into both `segatools.ini` and ARTEMiS's `config/core.yaml` (backups are saved as `.bak_ip`). Double-click `scripts\set_ip.bat`, or run it from the game folder:

```bat
scripts\set_ip.bat                :: auto-detects this PC's LAN IP and asks you to confirm
scripts\set_ip.bat 192.168.1.50   :: uses the IP you give it
scripts\set_ip.bat -DryRun        :: shows the changes without writing anything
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

Run `scripts\crossbeats_sunrise.bat`. It starts ARTEMiS in its own window, waits 4 seconds, then injects `cxbhook.dll` into the game exe. The patched game exe, `Rev_v11_automount.exe`, is included inside of the scripts folder/release.zip and needs to be placed in the game folder. Its name is set by `GAME_EXE` at the top of the script, so edit it there if you use a different exe.

If the game can't connect, allow inbound TCP 80, 8443 and 22345 in Windows Firewall. Also try checking your IP LAN address and make sure it is correct for segatools.ini and artemis's core.yaml.

To run the server on its own, from the `artemis` folder:

```bat
venv\Scripts\activate
python index.py
```

### 7. Add songs

Put song folders in `Mount\Option` inside the game folder. If you ever edit `..\artemis\titles\cxb\data\rss2\MusicArchiveList-NonOmni.csv`, run this from the game folder afterwards to normalise line endings and trailing commas:

```powershell
$p = Join-Path $PWD 'artemis\titles\cxb\data\rss2\MusicArchiveList-NonOmni.csv'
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

On the main computer, use either the script or the command. Both do the same thing.

**Script:** run [`scripts/db_backup.ps1`](scripts/db_backup.ps1) from the game folder:

```bat
powershell -ExecutionPolicy Bypass -File scripts\db_backup.ps1
```

It asks for the MariaDB root password and writes `aime_backup_<date>_<time>.sql` into the `scripts` folder. Add `-File name.sql` to choose a different file name.

**Command** (in Command Prompt):

```bat
mariadb-dump -h 127.0.0.1 -u root -p --single-transaction --routines --triggers --events --default-character-set=utf8mb4 --databases aime --result-file=aime_backup.sql
```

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

## Credits

This solution has been modified and improved to better support and setup for Crossbeats Rev. Sunrise. Below are the projects that it has branched off from:

* [ARTEMiS](https://gitea.tendokyu.moe/Hay1tsme/artemis): network service emulator, by Hay1tsme and contributors
* [Segatools](https://gitea.tendokyu.moe/Hay1tsme/segatools): loaders and hardware emulators, originally by Hay1tsme and contributors

See the original repositories for their full documentation, supported games, and differences.
