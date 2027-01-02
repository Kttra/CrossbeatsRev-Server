#!/usr/bin/env 
from typing import Optional, List, Tuple
import asyncio
import argparse
import csv
import json
import ipaddress
import os
import re
import glob
import shutil
import subprocess
from datetime import datetime
from os import path, mkdir, W_OK, access
import yaml
import bcrypt
import secrets
import string
from sqlalchemy.engine import Row
import inflection

from core.data import Data
from core.data.schema.card import aime_card
from core.data.schema.user import aime_user
from core.data.schema.arcade import arcade as arcade_table, machine as machine_table
from core.config import CoreConfig
from core.const import AllnetCountryCode
from titles.cxb.database import CxbData
from titles.cxb.schema.static import music as music_table

if os.name == "nt":
    # The console's default OEM code page can't render the checkbox glyph
    # asciimatics draws, so switch this console to UTF-8 before it starts.
    import ctypes
    ctypes.windll.kernel32.SetConsoleOutputCP(65001)
    ctypes.windll.kernel32.SetConsoleCP(65001)

try:
    from asciimatics.widgets import Frame, Layout, Text, TextBox, Button, RadioButtons, CheckBox, Divider, Label, ListBox, MultiColumnListBox, Widget
    from asciimatics.scene import Scene
    from asciimatics.event import KeyboardEvent
    from asciimatics.screen import Screen
    from asciimatics.exceptions import ResizeScreenError, NextScene, StopApplication
except:
    print("Artemis TUI requires asciimatics, please install it using pip")
    exit(1)


class State:   
    class SelectedUser:
        def __init__(self, id: Optional[int] = None, name: Optional[str] = None):
            self.id = id
            self.name = name

        def __str__(self):
            if self.id is not None:
                return f"{self.name} ({self.id})" if self.name else f"User{self.id:04d}"
            return "None"

        def __int__(self):
            return self.id if self.id else 0

    class SelectedCard:
        def __init__(self, id: Optional[int] = None, access_code: Optional[str] = None):
            self.id = id
            self.access_code = access_code
        
        def __str__(self):
            if self.id is not None and self.access_code:
                return f"{self.access_code} ({self.id})"
            return "None"

        def __int__(self):
            return self.id if self.id else 0

    class SelectedArcade:
        def __init__(self, id: Optional[int] = None, country: Optional[str] = None, name: Optional[str] = None):
            self.id = id
            self.country = country
            self.name = name
        
        def __str__(self):
            if self.id is not None:
                return f"{self.name} ({self.country}{self.id:05d})" if self.name else f"{self.country}{self.id:05d}"
            return "None"
        
        def __int__(self):
            return self.id if self.id else 0

    class SelectedMachine:
        def __init__(self, id: Optional[int] = None, serial: Optional[str] = None):
            self.id = id
            self.serial = serial
        
        def __str__(self):
            if self.id is not None:
                return f"{self.serial} ({self.id})"
            return "None"
        
        def __int__(self):
            return self.id if self.id else 0

    def __init__(self):
        self.selected_user = self.SelectedUser()
        self.selected_card = self.SelectedCard()
        self.selected_arcade = self.SelectedArcade()
        self.selected_machine = self.SelectedMachine()
        self.last_err: str = ""
        self.search_results: List[Row] = []
        self.search_type: str = ""

    def set_user(self, id: int, username: Optional[str]) -> None:
        self.selected_user = self.SelectedUser(id, username)

    def clear_user(self) -> None:
        self.selected_user = self.SelectedUser()

    def set_card(self, id: int, access_code: Optional[str]) -> None:
        self.selected_card = self.SelectedCard(id, access_code)

    def clear_card(self) -> None:
        self.selected_card = self.SelectedCard()

    def set_arcade(self, id: int, country: str = "JPN", name: Optional[str] = None) -> None:
        self.selected_arcade = self.SelectedArcade(id, country, name)

    def clear_arcade(self) -> None:
        self.selected_arcade = self.SelectedArcade()

    def set_machine(self, id: int, serial: Optional[str]) -> None:
        self.selected_machine = self.SelectedMachine(id, serial)

    def clear_machine(self) -> None:
        self.selected_machine = self.SelectedMachine()

    def set_last_err(self, err: str) -> None:
        self.last_err = err

    def clear_last_err(self) -> None:
        self.last_err = ""
    
    def clear_search_results(self) -> None:
        self.search_results = []

state = State()

def _card_status(card) -> str:
    locked = bool(card['is_locked'])
    banned = bool(card['is_banned'])
    if locked and banned:
        return "Locked and Banned"
    if banned:
        return "Banned"
    if locked:
        return "Locked"
    return "Available"

def _is_access_code(code: str) -> bool:
    return len(code) == 20 and code.isascii() and code.isdigit()

def _is_number(value: str) -> bool:
    return value.isascii() and value.isdigit()

def _country_options(allow_unset: bool = False):
    opts = [(inflection.titleize(x.name), x.value) for x in AllnetCountryCode]
    if allow_unset:
        return [("Not Set", "")] + opts
    return opts

def _to_int(value) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0

def _as_list(value) -> list:
    if isinstance(value, list):
        return value
    if value is None:
        return []
    return [value]

def _score_json(raw) -> dict:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return {}
    return raw if isinstance(raw, dict) else {}

def _cell(text) -> str:
    """Text for one list cell: no line breaks, tabs or other control characters that would mess up the drawing."""
    return " ".join(str(text).split())

data: CxbData = None
cfg: CoreConfig = None
loop: asyncio.AbstractEventLoop = asyncio.new_event_loop()

async def _check_serial(serial: str, machine_id: Optional[int] = None) -> Optional[str]:
    """Returns an error message if the (dash-less, upper case) serial can't be used."""
    if not data.arcade.validate_keychip_format(serial):
        return "Invalid serial. Example: A69E01A1234 (dashes are optional)"

    other = await data.arcade.get_machine(serial)
    if other is not None and other['id'] != machine_id:
        return "That serial is already used by another machine"
    return None

def _check_game(game: str) -> Optional[str]:
    if game and len(game) != 4:
        return "Game code must be 4 characters (for example SDCA)"
    return None

async def _load_song_info() -> dict:
    """Song catalog from the imported music data, keyed by song code (mcode)."""
    songs = {}
    result = await data.static.execute(music_table.select().order_by(music_table.c.version, music_table.c.songId, music_table.c.chartId))
    if result is None:
        return songs

    for row in result.fetchall():
        r = row._asdict()
        s = songs.setdefault(str(r['songId']), {'title': r['title'], 'artist': r['artist'], 'category': r['category'], 'levels': {}})
        if r['title']:
            s['title'] = r['title']
        s['levels'][r['chartId']] = r['level']
    return songs

# ---- database backup / restore (same idea as scripts\db_backup.ps1 and scripts\db_restore.ps1) ----------

def _backup_dir() -> str:
    """Where backups are written and looked for: the "backups" folder in the game folder (next to artemis and
    scripts). scripts\\db_backup.ps1 and db_restore.ps1 use the same folder, so backups are interchangeable."""
    here = path.dirname(path.abspath(__file__))
    return path.join(path.dirname(here), "backups")

def _list_backups() -> List[str]:
    """All aime_backup*.sql files in the backup folder, newest first."""
    files = glob.glob(path.join(_backup_dir(), "aime_backup*.sql"))
    files.sort(key=path.getmtime, reverse=True)
    return files

def _backup_label(file: str) -> str:
    st = os.stat(file)
    return f"{path.basename(file)}  |  {max(1, st.st_size // 1024)} KB  |  {datetime.fromtimestamp(st.st_mtime):%Y-%m-%d %H:%M}"

# The aime card ID (DEVICE\aime.txt) is what ties a player to their data, so it is saved and restored together
# with the database. A backup aime_backup_<date>_<time>.sql gets aime_backup_<date>_<time>.aime.txt next to it.

def _aime_file() -> str:
    """DEVICE\\aime.txt in the game folder (next to artemis and scripts)."""
    here = path.dirname(path.abspath(__file__))
    return path.join(path.dirname(here), "DEVICE", "aime.txt")

def _aime_backup_path(sql_file: str) -> str:
    base, ext = path.splitext(sql_file)
    return (base if ext.lower() == ".sql" else sql_file) + ".aime.txt"

def _read_text(file: str) -> Optional[str]:
    try:
        with open(file, "r", encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return None

def _backup_aime(sql_file: str) -> Tuple[Optional[str], Optional[str]]:
    """Copies DEVICE\\aime.txt next to a database backup. Returns (error message or None, path of the copy).
    Both are None when there is no aime.txt to save."""
    src = _aime_file()
    if not path.isfile(src):
        return None, None

    dst = _aime_backup_path(sql_file)
    try:
        shutil.copyfile(src, dst)
    except OSError as e:
        return f"Could not save aime.txt: {e}", None
    return None, dst

def _restore_aime(sql_file: str) -> str:
    """Puts the aime.txt that was saved with a database backup back into DEVICE. A different aime.txt that is
    already there is kept first as aime_backup_<date>_<time>_before_restore.aime.txt in the backups folder.
    Returns a line for the status box (blank when there is nothing to say)."""
    src = _aime_backup_path(sql_file)
    dst = _aime_file()

    if not path.isfile(src):
        if path.isfile(dst):
            return ""
        return ("No aime.txt was saved with this backup, and DEVICE\\aime.txt does not exist. Copy your old "
                "DEVICE\\aime.txt into the DEVICE folder, or you will start as a new user.")

    saved = _read_text(src)
    if saved is None:
        return f"Could not read {src}"

    current = _read_text(dst) if path.isfile(dst) else None
    if current == saved:
        return "DEVICE\\aime.txt already matches the backup."

    note = ""
    try:
        os.makedirs(path.dirname(dst), exist_ok=True)
        if current is not None:
            keep = path.join(_backup_dir(), datetime.now().strftime("aime_backup_%Y%m%d_%H%M%S_before_restore.aime.txt"))
            os.makedirs(_backup_dir(), exist_ok=True)
            shutil.copyfile(dst, keep)
            note = f" The previous one was saved to {keep}"
        shutil.copyfile(src, dst)
    except OSError as e:
        return f"Could not restore aime.txt: {e}"
    return f"Restored DEVICE\\aime.txt from the backup.{note}"

def _find_db_tool(names: List[str], bin_dir: str = "") -> Optional[str]:
    """Finds a MariaDB client tool. Newer installs have mariadb-dump / mariadb, older ones mysqldump / mysql.
    Looks in bin_dir when given, otherwise on PATH and then in the default MariaDB / MySQL install folders."""
    bin_dir = bin_dir.strip().strip('"')
    if bin_dir:
        folders = [bin_dir]
    else:
        for n in names:
            found = shutil.which(n)
            if found:
                return found

        folders = []
        for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
            if not base:
                continue
            for pattern in ("MariaDB*", "MySQL*"):
                folders += sorted(glob.glob(path.join(base, pattern, "bin")), reverse=True)

    for folder in folders:
        for n in names:
            for ext in (".exe", ""):
                candidate = path.join(folder, n + ext)
                if path.isfile(candidate):
                    return candidate
    return None

def _last_line(text: Optional[str]) -> str:
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    return lines[-1] if lines else ""

def _run_db_tool(cmd: List[str], password: str, stdin=None) -> Tuple[Optional[str], str]:
    """Runs a MariaDB client tool. Returns (error message or None when it worked, what the tool printed).
    The password is handed over through the environment, so it never shows up on a command line."""
    env = os.environ.copy()
    if password:
        env["MYSQL_PWD"] = password

    try:
        res = subprocess.run(
            cmd, env=env,
            stdin=stdin if stdin is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace",
            timeout=3600,
        )
    except subprocess.TimeoutExpired:
        return f"{path.basename(cmd[0])} timed out", ""
    except OSError as e:
        return f"Could not run {path.basename(cmd[0])}: {e}", ""

    if res.returncode != 0:
        detail = _last_line(res.stderr)
        return f"{path.basename(cmd[0])} failed (exit code {res.returncode})" + (f": {detail}" if detail else ""), ""
    return None, res.stdout or ""

def _check_db_login(db: dict) -> Optional[str]:
    if not db['user']:
        return "User cannot be blank (a MariaDB account that may back up / restore, e.g. root)"
    if not db['host']:
        return "Host cannot be blank"
    if not _is_number(db['port']):
        return "Port must be a number"
    return None

def _conn_args(db: dict) -> List[str]:
    return ["-h", db['host'], "-P", db['port'], "-u", db['user']]

def _backup_database(file_name: str, db: dict) -> Tuple[Optional[str], str]:
    """Dumps the database to a .sql file. Returns (error message or None, full path of the file)."""
    file_name = (file_name or "").strip()
    if not file_name:
        file_name = datetime.now().strftime("aime_backup_%Y%m%d_%H%M%S.sql")
    file = file_name if path.isabs(file_name) else path.join(_backup_dir(), file_name)

    err = _check_db_login(db)
    if err:
        return err, file

    dump = _find_db_tool(["mariadb-dump", "mysqldump"], db['bindir'])
    if dump is None:
        return "Could not find mariadb-dump or mysqldump. Add MariaDB's bin folder to PATH, or type it in the bin folder box.", file
    if path.exists(file):
        return f"{file} already exists. Pick another name or delete it first.", file

    try:
        os.makedirs(path.dirname(file), exist_ok=True)
    except OSError as e:
        return f"Could not create the folder for {file}: {e}", file
    cmd = [dump] + _conn_args(db) + [
        "--single-transaction", "--routines", "--triggers", "--events",
        "--default-character-set=utf8mb4", "--databases", str(cfg.database.name), f"--result-file={file}",
    ]
    err, _ = _run_db_tool(cmd, db['password'])
    if err:
        if path.exists(file):
            os.remove(file)
        return err, file
    return None, file

def _database_exists(client: str, db: dict) -> Tuple[Optional[str], bool]:
    """Returns (error message or None, whether the database exists)."""
    name = str(cfg.database.name).replace("'", "''")
    query = f"SELECT COUNT(*) FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = '{name}'"
    err, out = _run_db_tool([client] + _conn_args(db) + ["-N", "-B", "-e", query], db['password'])
    if err:
        return err, False
    return None, out.strip() == "1"

def _restore_database(file: str, db: dict, safety_backup: bool = True) -> Tuple[Optional[str], Optional[str]]:
    """Loads a .sql backup into MariaDB. This overwrites the tables of the database, so with safety_backup the
    current data is saved first (aime_backup_<date>_<time>_before_restore.sql). If that backup fails, nothing is
    restored. Returns (error message or None, path of the safety backup or None)."""
    err = _check_db_login(db)
    if err:
        return err, None

    client = _find_db_tool(["mariadb", "mysql"], db['bindir'])
    if client is None:
        return "Could not find mariadb or mysql. Add MariaDB's bin folder to PATH, or type it in the bin folder box.", None

    safety_file = None
    if safety_backup:
        err, exists = _database_exists(client, db)
        if err:
            return f"Could not check the current database, nothing was restored: {err}", None
        if exists:  # a brand new install has nothing to save yet
            stamp = datetime.now().strftime("aime_backup_%Y%m%d_%H%M%S_before_restore.sql")
            err, safety_file = _backup_database(stamp, db)
            if err:
                return f"Safety backup failed, nothing was restored: {err}", None

    cmd = [client] + _conn_args(db) + ["--default-character-set=utf8mb4"]
    try:
        with open(file, "rb") as f:
            err, _ = _run_db_tool(cmd, db['password'], stdin=f)
    except OSError as e:
        return f"Could not read {file}: {e}", safety_file
    return err, safety_file

def _add_db_fields(frame: Frame) -> None:
    """The MariaDB login fields shared by the backup and restore screens."""
    creds = Layout([1, 1])
    frame.add_layout(creds)
    creds.add_widget(Text("User:", "user"), 0)
    creds.add_widget(Text("Password:", "passwd", hide_char="*"), 0)
    creds.add_widget(Text("Host:", "host"), 1)
    creds.add_widget(Text("Port:", "port"), 1)

    extra = Layout([100])
    frame.add_layout(extra)
    extra.add_widget(Text("Bin folder:", "bindir"))
    extra.add_widget(Label("Bin folder is only needed if the MariaDB tools are not found automatically."))

def _reset_db_fields(frame: Frame) -> None:
    frame.find_widget('user').value = "root"
    frame.find_widget('passwd').value = ""
    frame.find_widget('host').value = str(cfg.database.host) if cfg else "127.0.0.1"
    frame.find_widget('port').value = str(cfg.database.port) if cfg else "3306"
    frame.find_widget('bindir').value = ""
    frame.find_widget('status').value = ""

def _read_db_fields(form: dict) -> dict:
    return {
        'user': (form.get("user") or "").strip(),
        'password': form.get("passwd") or "",
        'host': (form.get("host") or "").strip(),
        'port': (form.get("port") or "").strip(),
        'bindir': (form.get("bindir") or "").strip(),
    }

class _ScrollBarFix:
    """Makes the scroll bar of a list usable with the mouse.

    asciimatics moves the view when the scroll bar is clicked, but on the next redraw it pulls the view back so
    the selected row stays visible, which undoes the click. So clicking the scroll bar also moves the selection
    into the new view. The position maths also leaves out the title row, so the last rows can be reached."""
    __slots__ = ()

    def _visible_rows(self) -> int:
        return max(1, self._h - (1 if getattr(self, "_titles", None) else 0))

    def _get_pos(self):
        visible = self._visible_rows()
        if len(self._options) <= visible:
            return 0
        return self._start_line / (len(self._options) - visible)

    def _set_pos(self, pos):
        visible = self._visible_rows()
        total = len(self._options)
        if total <= visible:
            return

        self._start_line = int(round(min(1, max(0, pos)) * (total - visible)))

        # Keep the selected row inside the new view (use value so on_change still fires)
        line = min(max(self._line, self._start_line), self._start_line + visible - 1)
        if line != self._line:
            self._line = line
            self.value = self._options[line][1]

class ScrollListBox(_ScrollBarFix, ListBox):
    pass

class ScrollMultiColumnListBox(_ScrollBarFix, MultiColumnListBox):
    pass

class EscFrame(Frame):
    """A Frame that goes back to `back_scene` when Esc is pressed, even while a text box or list has focus."""
    back_scene: Optional[str] = None

    def _escape(self):
        if self.back_scene:
            raise NextScene(self.back_scene)

    def process_event(self, event):
        if isinstance(event, KeyboardEvent) and event.key_code == Screen.KEY_ESCAPE:
            self._escape()
        return super(EscFrame, self).process_event(event)

class CenteredButton(Button):
    """A Button whose text is centered across the whole width of its column (a plain Button is not)."""
    def set_layout(self, x, y, offset, w, h):
        super(CenteredButton, self).set_layout(x, y, offset, w, h)
        # Remember the raw column position so the centering does not depend on how Button places itself
        self._col_x = x + offset
        self._col_w = w - offset

    def update(self, frame_no):
        try:
            self._draw_label()
            colour, attr, background = self._pick_colours("button")
            text = str(self._text)  # asciimatics already wraps the label in "< >"
            x = self._col_x + max(0, (self._col_w - len(text)) // 2)
            self._frame.canvas.print_at(text, x, self._y, colour, attr, background)
        except AttributeError:
            # Different asciimatics internals: fall back to the normal (left aligned) button
            super(CenteredButton, self).update(frame_no)

class MainView(Frame):
    def __init__(self, screen: Screen):
        super(MainView, self).__init__(
            screen, 
            screen.height * 2 // 3, 
            screen.width * 2 // 3, 
            hover_focus=True, 
            can_scroll=False, 
            title="ARTEMiS TUI"
        )

        layout = Layout([100], True)
        self.add_layout(layout)
        layout.add_widget(CenteredButton("User Management", self._user_mgmt))
        layout.add_widget(CenteredButton("Card Management", self._card_mgmt))
        layout.add_widget(CenteredButton("Arcade Management", self._arcade_mgmt))
        layout.add_widget(CenteredButton("Machine Management", self._machine_mgmt))
        layout.add_widget(CenteredButton("Song List", self._songs))
        layout.add_widget(CenteredButton("Backup Database", self._backup))
        layout.add_widget(CenteredButton("Restore Database", self._restore))
        layout.add_widget(CenteredButton("Quit", self._quit))
        
        self.fix()
    
    def _user_mgmt(self):
        self.save()
        raise NextScene("User Management")
    
    def _card_mgmt(self):
        self.save()
        raise NextScene("Card Management")
    
    def _arcade_mgmt(self):
        self.save()
        raise NextScene("Arcade Management")
    
    def _machine_mgmt(self):
        self.save()
        raise NextScene("Machine Management")

    def _songs(self):
        self.save()
        raise NextScene("Song List")

    def _backup(self):
        self.save()
        raise NextScene("Backup Database")

    def _restore(self):
        self.save()
        raise NextScene("Restore Database")
    
    @staticmethod
    def _quit():
        raise StopApplication("User pressed quit")

class ManageUserView(EscFrame):
    back_scene = "Main"
    def __init__(self, screen: Screen):
        super(ManageUserView, self).__init__(
            screen,
            screen.height * 2 // 3,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="User Management",
            on_load=self._redraw
        )

        layout = Layout([3])
        self.add_layout(layout)
        layout.add_widget(Button("Create User", self._create_user))
        layout.add_widget(Button("Lookup User", self._lookup))
    
    def _redraw(self):
        self._layouts = [self._layouts[0]]
        
        layout = Layout([3])
        self.add_layout(layout)
        layout.add_widget(Button("Edit User", self._edit_user, disabled=state.selected_user.id == 0 or state.selected_user.id is None))
        layout.add_widget(Button("Delete User", self._del_user, disabled=state.selected_user.id == 0 or state.selected_user.id is None))
        layout.add_widget(Button("View Scores", self._scores, disabled=state.selected_user.id == 0 or state.selected_user.id is None))
        layout.add_widget((Divider()))
        
        usr_cards = []
        if state.selected_user.id != 0:
            cards = loop.run_until_complete(data.card.get_user_cards(state.selected_user.id))
            for card in cards or []:
                usr_cards.append(card._asdict())

        if len(usr_cards) > 0:
            layout3 = Layout([100], True)
            self.add_layout(layout3)
            
            card_status = "Available"
            if card['is_locked'] and card['is_banned']:
                card_status = "Locked and Banned"
            if card['is_locked']:
                card_status = "Locked"
            if card['is_banned']:
                card_status = "Banned"

            layout3.add_widget(RadioButtons(
                [(f"{card['id']} | {card['access_code']} | {card_status} | {card['memo'] if card['memo'] else '-'}", state.SelectedCard(card['id'], card['access_code'])) for card in usr_cards],
                "Cards:",
                "usr_cards"
            ))
            layout3.add_widget(Button('Select Card', self._sel_card))
            layout3.add_widget(Divider())

        layout2 = Layout([1, 1, 1])
        self.add_layout(layout2)
        a = Text("", f"status", readonly=True, disabled=True)
        a.value = f"Selected User: {state.selected_user}"
        layout2.add_widget(a)
        layout2.add_widget(Button("Back", self._back), 2)
        
        self.fix()
    
    def _sel_card(self):
        self.save()
        a = self.data.get('usr_cards')
        state.set_card(a.id, a.access_code)
        raise NextScene("Card Management")
    
    def _create_user(self):
        self.save()
        raise NextScene("Create User")
    
    def _lookup(self):
        self.save()
        raise NextScene("Lookup User")
    
    def _edit_user(self):
        self.save()
        raise NextScene("Edit User")
    
    def _del_user(self):
        self.save()
        raise NextScene("Delete User")

    def _scores(self):
        self.save()
        raise NextScene("Player Scores")

    def _back(self):
        self.save()
        raise NextScene("Main")

class ManageCardView(EscFrame):
    back_scene = "Main"
    def __init__(self, screen: Screen):
        super(ManageCardView, self).__init__(
            screen,
            screen.height * 2 // 3,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="Card Management",
            on_load=self._redraw
        )

        layout = Layout([3])
        self.add_layout(layout)
        layout.add_widget(Button("Create Card", self._create_card))
        layout.add_widget(Button("Lookup Card", self._lookup))
    
    def _redraw(self):
        self._layouts = [self._layouts[0]]
        
        layout = Layout([3])
        self.add_layout(layout)
        layout.add_widget(Button("Edit Card", self._edit_card, disabled=state.selected_card.id == 0 or state.selected_card.id is None))
        layout.add_widget(Button("Reassign Card", self._edit_card, disabled=state.selected_card.id == 0 or state.selected_card.id is None))
        layout.add_widget(Button("Delete Card", self._del_card, disabled=state.selected_card.id == 0 or state.selected_card.id is None))
        layout.add_widget((Divider()))

        layout2 = Layout([1, 1, 1])
        self.add_layout(layout2)
        a = Text("", f"status", readonly=True, disabled=True)
        a.value = f"Selected Card: {state.selected_card}"
        layout2.add_widget(a)
        layout2.add_widget(Button("Back", self._back), 2)
        
        self.fix()
    
    def _create_card(self):
        self.save()
        raise NextScene("Create Card")
    
    def _lookup(self):
        self.save()
        raise NextScene("Lookup Card")
    
    def _edit_card(self):
        self.save()
        raise NextScene("Edit Card")
    
    def _del_card(self):
        self.save()
        raise NextScene("Delete Card")

    def _back(self):
        self.save()
        raise NextScene("Main")

class CreateUserView(EscFrame):
    back_scene = "User Management"
    def __init__(self, screen: Screen):
        super(CreateUserView, self).__init__(
            screen,
            screen.height * 2 // 3,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="Create User"
        )

        layout = Layout([100], fill_frame=True)
        self.add_layout(layout)
        layout.add_widget(Text("Username:", "username"))
        layout.add_widget(Text("Email:", "email"))
        layout.add_widget(Text("Password:", "passwd"))
        layout.add_widget(CheckBox("", "Add Card:", "is_add_card", ))
        layout.add_widget(RadioButtons([
            ("User", "1"),
            ("User Manager", "2"),
            ("Arcde Manager", "4"),
            ("Sysadmin", "8"),
            ("Owner", "255"),
        ], "Role:", "role"))

        layout3 = Layout([100])
        self.add_layout(layout3)
        layout3.add_widget(Text("", f"status", readonly=True, disabled=True))
        
        layout2 = Layout([1, 1, 1, 1])
        self.add_layout(layout2)
        layout2.add_widget(Button("OK", self._ok), 0)
        layout2.add_widget(Button("Cancel", self._cancel), 3)
        
        self.fix()

    def _ok(self):
        self.save()
        if not self.data.get("username"):
            state.set_last_err("Username cannot be blank")
            self.find_widget('status').value = state.last_err
            self.screen.reset()
            return

        state.clear_last_err()
        self.find_widget('status').value = state.last_err

        if not self.data.get("passwd"):
            pw = "".join(
                secrets.choice(string.ascii_letters + string.digits) for i in range(20)
            )
        else:
            pw = self.data.get("passwd")
        
        hash = bcrypt.hashpw(pw.encode(), bcrypt.gensalt())

        loop.run_until_complete(self._create_user_async(self.data.get("username"), hash.decode(), self.data.get("email"), self.data.get('role')))

        raise NextScene("User Management")
    
    async def _create_user_async(self, username: str, password: str, email: Optional[str], role: str):
        usr_id = await data.user.create_user(
            username=username,
            email=email if email else None,
            password=password,
            permission=int(role)
        )

        state.set_user(usr_id, username)

    def _cancel(self):
        state.clear_last_err()
        self.find_widget('status').value = state.last_err
        raise NextScene("User Management")

class SearchResultsView(EscFrame):
    def _escape(self):
        self._cancel()  # goes back to whichever lookup the results came from

    def __init__(self, screen: Screen):
        super(SearchResultsView, self).__init__(
            screen,
            screen.height * 2 // 3,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="Search Results",
            on_load=self._redraw
        )
        
        layout2 = Layout([1, 1, 1, 1])
        self.add_layout(layout2)
        layout2.add_widget(Button("Select", self._select_current), 2)
        layout2.add_widget(Button("Cancel", self._cancel), 2)
    
    def _redraw(self):
        self._layouts = [self._layouts[0]]
        layout = Layout([100], fill_frame=True)
        self.add_layout(layout)
        opts = []
        if state.search_type == "user":
            layout.add_widget(Label("      ID   | Username |   Role   | Email"))
            layout.add_widget(Divider())
            
            for usr in state.search_results:
                name = str(usr['username'])
                if len(name) < 8:
                    name = str(usr['username']) + ' ' * (8 - len(name))
                elif len(name) > 8:
                    name = usr['username'][:5] + "..."
                
                opts.append((f"{usr['id']:05d} | {name} | {int(usr['permissions'] or 0):08b} | {usr['email']}", state.SelectedUser(usr["id"], str(usr['username']))))
        
        elif state.search_type == "arcade":
            layout.add_widget(Label("      ID   | Name | Country | # Machines "))
            layout.add_widget(Divider())
            
            for ac in state.search_results:
                name = str(ac['name'] or '')
                if len(name) < 8:
                    name = name + ' ' * (8 - len(name))
                elif len(name) > 8:
                    name = name[:5] + "..."
                
                opts.append((f"{ac['id']:04X} | {name} | {ac['country']} | {ac['mech_ct']}", state.SelectedArcade(ac["id"], ac['country'], str(ac['name'] or ''))))
            
        elif state.search_type == "machine":
            layout.add_widget(Label("      ID | Serial          | Arcade | Game | Cab | Memo"))
            layout.add_widget(Divider())

            for mc in state.search_results:
                opts.append((f"{mc['id']:05d} | {str(mc['serial']):<15} | {mc['arcade']:05d} | {str(mc['game'] or '-'):<4} | {'Yes' if mc['is_cab'] else 'No':<3} | {mc['memo'] if mc['memo'] else '-'}", state.SelectedMachine(mc["id"], str(mc["serial"]))))

        elif state.search_type == "card":
            layout.add_widget(Label("      ID | Access Code          | Status | User  | Memo"))
            layout.add_widget(Divider())

            for cd in state.search_results:
                opts.append((f"{cd['id']:05d} | {cd['access_code']} | {_card_status(cd)} | {cd['user']:05d} | {cd['memo'] if cd['memo'] else '-'}", state.SelectedCard(cd["id"], cd["access_code"])))

        layout.add_widget(RadioButtons(opts, "", "selopt"))
        
        self.fix()

    def _select_current(self):
        self.save()
        a = self.data.get('selopt')
        if state.search_type == "user":
            state.set_user(a.id, a.name)
            raise NextScene("User Management")
        
        elif state.search_type == "arcade":
            state.set_arcade(a.id, a.country, a.name)
            raise NextScene("Arcade Management")

        elif state.search_type == "machine":
            state.set_machine(a.id, a.serial)
            raise NextScene("Machine Management")

        elif state.search_type == "card":
            state.set_card(a.id, a.access_code)
            raise NextScene("Card Management")

    def _cancel(self):
        state.clear_last_err()
        if state.search_type == "user":
            raise NextScene("User Management")
        
        elif state.search_type == "arcade":
            raise NextScene("Arcade Management")

        elif state.search_type == "machine":
            raise NextScene("Machine Management")

        elif state.search_type == "card":
            raise NextScene("Card Management")

    def _back(self):
        self.save()
        raise NextScene("Main")

class LookupUserView(EscFrame):
    back_scene = "User Management"
    def __init__(self, screen):
        super(LookupUserView, self).__init__(
            screen,
            screen.height * 2 // 3,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="Lookup User"
        )
        
        layout = Layout([1, 1], fill_frame=True)
        self.add_layout(layout)
        layout.add_widget(RadioButtons([
            ("Username", "1"),
            ("Email", "2"),
            ("Access Code", "3"),
            ("User ID", "4"),
        ], "Search By:", "search_type"))
        layout.add_widget(Text("Blank = all:", "search_str"), 1)

        layout3 = Layout([100])
        self.add_layout(layout3)
        layout3.add_widget(Text("", f"status", readonly=True, disabled=True))
        
        layout2 = Layout([1, 1, 1, 1])
        self.add_layout(layout2)
        layout2.add_widget(Button("Search", self._lookup), 0)
        layout2.add_widget(Button("Cancel", self._cancel), 3)
        
        self.fix()
    
    def _lookup(self):
        self.save()
        state.clear_search_results()
        search_str = (self.data.get("search_str") or "").strip()

        err = loop.run_until_complete(self._search(self.data.get("search_type"), search_str))
        if err:
            state.set_last_err(err)
            self.find_widget('status').value = state.last_err
            self.screen.reset()
            return

        if len(state.search_results) < 1:
            state.set_last_err("Search returned no results")
            self.find_widget('status').value = state.last_err
            self.screen.reset()
            return

        state.clear_last_err()
        self.find_widget('status').value = state.last_err
        state.search_type = "user"
        raise NextScene("Search Results")

    async def _search(self, search_type: str, search_str: str) -> Optional[str]:
        users = []
        if not search_str:
            # Nothing typed: list every user
            result = await data.user.execute(aime_user.select().order_by(aime_user.c.id))
            if result is None:
                return "Failed to read users"
            users = result.fetchall()

        elif search_type == "1":
            users = await data.user.find_user_by_username(search_str) or []

        elif search_type == "2":
            usr = await data.user.find_user_by_email(search_str)
            if usr:
                users = [usr]

        elif search_type == "3":
            card = await data.card.get_card_by_access_code(search_str)
            if card is not None:
                usr = await data.user.get_user(card['user'])
                if usr:
                    users = [usr]

        elif search_type == "4":
            if not _is_number(search_str):
                return "User ID must be a number"
            usr = await data.user.get_user(int(search_str))
            if usr:
                users = [usr]

        else:
            return "Unknown search type"

        state.search_results = [u._asdict() for u in users]
        return None

    def _cancel(self):
        state.clear_last_err()
        self.find_widget('status').value = state.last_err
        raise NextScene("User Management")

class EditUserView(EscFrame):
    back_scene = "User Management"
    def __init__(self, screen):
        super(EditUserView, self).__init__(
            screen,
            screen.height * 2 // 3,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="Edit User",
            on_load=self._redraw
        )

        layout = Layout([100], fill_frame=True)
        self.add_layout(layout)
        layout.add_widget(Text("Username:", "username"))
        layout.add_widget(Text("Email:", "email"))
        layout.add_widget(Text("Password:", "passwd"))
        layout.add_widget(RadioButtons([
            ("User", "1"),
            ("User Manager", "2"),
            ("Arcde Manager", "4"),
            ("Sysadmin", "8"),
            ("Owner", "255"),
        ], "Role:", "role"))

        layout3 = Layout([100])
        self.add_layout(layout3)
        layout3.add_widget(Text("", f"status", readonly=True, disabled=True))
        
        layout2 = Layout([1, 1, 1, 1])
        self.add_layout(layout2)
        layout2.add_widget(Button("Save", self._ok), 0)
        layout2.add_widget(Button("Cancel", self._cancel), 3)
        
        self.fix()
    
    def _redraw(self):
        uinfo = loop.run_until_complete(data.user.get_user(state.selected_user.id))
        self.find_widget('username').value = uinfo['username']
        self.find_widget('email').value = uinfo['email']
        self.find_widget('role').value = str(uinfo['permissions'])

    def _ok(self):
        self.save()
        if not self.data.get("username"):
            state.set_last_err("Username cannot be blank")
            self.find_widget('status').value = state.last_err
            self.screen.reset()
            return

        state.clear_last_err()
        self.find_widget('status').value = state.last_err

        # Leave the password alone unless a new one was typed
        pw = self.data.get("passwd")
        hashed = bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode() if pw else None

        is_good = loop.run_until_complete(self._update_user_async(self.data.get("username"), hashed, self.data.get("email"), self.data.get('role')))
        
        self.find_widget('status').value = "User Updated" if is_good else "User update failed"

        raise NextScene("User Management")

    async def _update_user_async(self, username: Optional[str], password: Optional[str], email: Optional[str], role: Optional[str]) -> bool:
        if username: namechange_ok = await data.user.change_username(state.selected_user.id, username)
        else: namechange_ok = True
        
        if password: pw_ok = await data.user.change_password(state.selected_user.id, password)
        else: pw_ok = True
        
        if role: role_ok = await data.user.change_permission(state.selected_user.id, role)
        else: role_ok = True
        
        if email: email_ok = await data.user.change_email(state.selected_user.id, email)
        else: email_ok = True

        state.set_user(state.selected_user.id, username if username and namechange_ok else state.selected_user.name)
        return namechange_ok and pw_ok and role_ok and email_ok
    
    def _cancel(self):
        state.clear_last_err()
        self.find_widget('status').value = state.last_err
        raise NextScene("User Management")

class DeleteUserView(EscFrame):
    back_scene = "User Management"
    def __init__(self, screen):
        super(DeleteUserView, self).__init__(
            screen,
            screen.height * 2 // 3,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="Delete User",
            on_load=self._redraw
        )

        layout = Layout([100], fill_frame=True)
        self.add_layout(layout)
        layout.add_widget(Label("Are you sure you want to delete this user? This cannot be undone."))
        layout.add_widget(Label("Their cards, profile and scores are deleted as well."))
        layout.add_widget(Divider())
        layout.add_widget(Text("User:", "user_info", readonly=True, disabled=True))

        layout2 = Layout([1, 1, 1, 1])
        self.add_layout(layout2)
        layout2.add_widget(Button("Delete", self._ok), 0)
        layout2.add_widget(Button("Cancel", self._cancel), 3)

        self.fix()

    def _redraw(self):
        self.find_widget('user_info').value = str(state.selected_user)

    def _ok(self):
        loop.run_until_complete(data.user.delete_user(state.selected_user.id))
        state.clear_user()
        state.clear_card()
        raise NextScene("User Management")

    def _cancel(self):
        raise NextScene("User Management")

class PlayerScoresView(Frame):
    def __init__(self, screen):
        super(PlayerScoresView, self).__init__(
            screen,
            screen.height * 3 // 4,
            screen.width * 5 // 6,
            hover_focus=True,
            can_scroll=False,
            title="Player Scores",
            on_load=self._redraw
        )

    def _redraw(self):
        self._layouts = []
        layout = Layout([100], fill_frame=True)
        self.add_layout(layout)

        rows = loop.run_until_complete(self._load_rows())
        layout.add_widget(Label(f"Best scores for {state.selected_user} ({len(rows)} songs)"))
        layout.add_widget(Divider())
        layout.add_widget(ScrollMultiColumnListBox(
            Widget.FILL_FRAME,
            ["35%", ">6", ">10", 0],
            [(r, i) for i, r in enumerate(rows)] if rows else [(["No scores recorded for this user", "", "", ""], 0)],
            titles=["Song", "Plays", "Best", "Score per chart (chart number: score)"],
            name="rows",
            add_scroll_bar=True
        ))
        self._status = Label("")
        layout.add_widget(self._status)

        buttons = Layout([1, 1, 1, 1])
        self.add_layout(buttons)
        buttons.add_widget(Button("Export CSV", self._export), 2)
        buttons.add_widget(Button("Back", self._back), 3)

        # Layouts built in on_load miss Frame.reset(), so pick their live widgets here
        layout.reset()
        buttons.reset()
        self.fix()

    async def _load_scores(self):
        if not state.selected_user.id:
            return []

        songs = await _load_song_info()
        scores = await data.score.get_best_scores(state.selected_user.id) or []

        results = []
        for sc in scores:
            d = _score_json(sc['data'])
            mcode = str(d.get('mcode') or sc['song_mcode'] or '?')
            info = songs.get(mcode)
            title = info['title'] if info and info['title'] else mcode

            highs = [_to_int(v) for v in _as_list(d.get('highScore'))]
            results.append((str(title), mcode, _to_int(d.get('playCount')), highs))

        results.sort(key=lambda r: r[0].lower())
        return results

    async def _load_rows(self) -> List[List[str]]:
        rows = []
        for title, _, plays, highs in await self._load_scores():
            per_chart = " ".join(f"{i}:{s}" for i, s in enumerate(highs) if s)
            rows.append([_cell(title), str(plays), str(max(highs, default=0)), per_chart])
        return rows

    def _export(self):
        results = loop.run_until_complete(self._load_scores())
        if not results:
            self._status.text = "No scores to export"
            return

        charts = max(len(r[3]) for r in results)
        folder = path.join(path.dirname(path.dirname(path.abspath(__file__))), "exports")
        user = re.sub(r"[^\w-]+", "_", str(state.selected_user)).strip("_")
        name = f"scores_{user}_{datetime.now():%Y%m%d_%H%M%S}.csv"
        try:
            os.makedirs(folder, exist_ok=True)
            # utf-8-sig so Excel shows Japanese titles correctly
            with open(path.join(folder, name), "w", newline="", encoding="utf-8-sig") as f:
                out = csv.writer(f)
                out.writerow(["Code", "Song", "Plays", "Best"] + [f"Chart {i} score" for i in range(charts)])
                for title, mcode, plays, highs in results:
                    scores = [s or "" for s in highs] + [""] * (charts - len(highs))
                    out.writerow([mcode, title, plays, max(highs, default=0)] + scores)
        except OSError as e:
            self._status.text = f"Export failed: {e.strerror}"
            return

        self._status.text = f"Exported {len(results)} songs to exports{os.sep}{name}"

    def process_event(self, event):
        # Esc goes back, even while the list has focus
        if isinstance(event, KeyboardEvent) and event.key_code == Screen.KEY_ESCAPE:
            self._back()
        return super(PlayerScoresView, self).process_event(event)

    def _back(self):
        raise NextScene("User Management")

class SongListView(Frame):
    def __init__(self, screen):
        super(SongListView, self).__init__(
            screen,
            screen.height * 3 // 4,
            screen.width * 5 // 6,
            hover_focus=True,
            can_scroll=False,
            title="Song List",
            on_load=self._redraw
        )

    def _redraw(self):
        self._layouts = []
        layout = Layout([100], fill_frame=True)
        self.add_layout(layout)

        rows = loop.run_until_complete(self._load_rows())
        layout.add_widget(Label(f"Imported songs ({len(rows)})"))
        layout.add_widget(Divider())
        layout.add_widget(ScrollMultiColumnListBox(
            Widget.FILL_FRAME,
            [9, "35%", "30%", 0],
            [(r, i) for i, r in enumerate(rows)] if rows else [(["No songs imported yet, see the README (python read.py ...)", "", "", ""], 0)],
            titles=["Code", "Title", "Artist", "Chart levels"],
            name="rows",
            add_scroll_bar=True
        ))
        self._status = Label("")
        layout.add_widget(self._status)

        buttons = Layout([1, 1, 1, 1])
        self.add_layout(buttons)
        buttons.add_widget(Button("Export CSV", self._export), 2)
        buttons.add_widget(Button("Back", self._back), 3)

        # Layouts built in on_load miss Frame.reset(), so pick their live widgets here
        layout.reset()
        buttons.reset()
        self.fix()

    async def _load_rows(self) -> List[List[str]]:
        songs = await _load_song_info()
        rows = []
        for mcode, s in sorted(songs.items(), key=lambda kv: str(kv[1]['title'] or kv[0]).lower()):
            levels = "/".join(f"{lvl:g}" if lvl is not None else "-" for _, lvl in sorted(s['levels'].items()))
            rows.append([_cell(mcode), _cell(s['title'] or '-'), _cell(s['artist'] or '-'), levels])
        return rows

    def _export(self):
        songs = loop.run_until_complete(_load_song_info())
        if not songs:
            self._status.text = "No songs to export"
            return

        chart_ids = sorted({c for s in songs.values() for c in s['levels']})
        folder = path.join(path.dirname(path.dirname(path.abspath(__file__))), "exports")
        name = f"songs_{datetime.now():%Y%m%d_%H%M%S}.csv"
        try:
            os.makedirs(folder, exist_ok=True)
            # utf-8-sig so Excel shows Japanese titles correctly
            with open(path.join(folder, name), "w", newline="", encoding="utf-8-sig") as f:
                out = csv.writer(f)
                out.writerow(["Code", "Title", "Artist", "Category"] + [f"Chart {c} level" for c in chart_ids])
                for mcode, s in sorted(songs.items(), key=lambda kv: str(kv[1]['title'] or kv[0]).lower()):
                    out.writerow([mcode, s['title'], s['artist'], s['category']] + [s['levels'].get(c) for c in chart_ids])
        except OSError as e:
            self._status.text = f"Export failed: {e.strerror}"
            return

        self._status.text = f"Exported {len(songs)} songs to exports{os.sep}{name}"

    def process_event(self, event):
        # Esc goes back, even while the list has focus
        if isinstance(event, KeyboardEvent) and event.key_code == Screen.KEY_ESCAPE:
            self._back()
        return super(SongListView, self).process_event(event)

    def _back(self):
        raise NextScene("Main")

class ManageArcadeView(EscFrame):
    back_scene = "Main"
    def __init__(self, screen: Screen):
        super(ManageArcadeView, self).__init__(
            screen,
            screen.height * 2 // 3,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="Arcade Management",
            on_load=self._redraw
        )

        layout = Layout([3])
        self.add_layout(layout)
        layout.add_widget(Button("Create Arcade", self._create_arcade))
        layout.add_widget(Button("Lookup Arcade", self._lookup))
    
    def _redraw(self):
        self._layouts = [self._layouts[0]]
        
        layout = Layout([3])
        self.add_layout(layout)
        layout.add_widget(Button("Edit Arcade", self._edit_arcade, disabled=state.selected_arcade.id == 0 or state.selected_arcade.id is None))
        layout.add_widget(Button("Delete Arcade", self._del_arcade, disabled=state.selected_arcade.id == 0 or state.selected_arcade.id is None))
        layout.add_widget((Divider()))

        layout2 = Layout([1, 1, 1])
        self.add_layout(layout2)
        a = Text("", f"status", readonly=True, disabled=True)
        a.value = f"Selected Arcade: {state.selected_arcade}"
        layout2.add_widget(a)
        layout2.add_widget(Button("Back", self._back), 2)
        
        self.fix()

    def _create_arcade(self):
        self.save()
        raise NextScene("Create Arcade")
    
    def _lookup(self):
        self.save()
        raise NextScene("Lookup Arcade")
    
    def _edit_arcade(self):
        self.save()
        raise NextScene("Edit Arcade")
    
    def _del_arcade(self):
        self.save()
        raise NextScene("Delete Arcade")

    def _back(self):
        self.save()
        raise NextScene("Main")

class CreateArcadeView(EscFrame):
    back_scene = "Arcade Management"
    def __init__(self, screen: Screen):
        super(CreateArcadeView, self).__init__(
            screen,
            screen.height * 2 // 3,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="Create Arcade"
        )

        layout = Layout([100], fill_frame=True)
        self.add_layout(layout)
        layout.add_widget(Text("Name:", "name"))
        layout.add_widget(Text("Nickname:", "nickname"))
        layout.add_widget(Text("Timezone:", "timezone"))
        layout.add_widget(Text("VPN IP:", "ip"))
        layout.add_widget(CheckBox("", "Add Machine:", "is_add_machine", ))
        layout.add_widget(RadioButtons(_country_options(), "Country:", "country"))

        layout3 = Layout([100])
        self.add_layout(layout3)
        layout3.add_widget(Text("", f"status", readonly=True, disabled=True))
        
        layout2 = Layout([1, 1, 1, 1])
        self.add_layout(layout2)
        layout2.add_widget(Button("OK", self._ok), 0)
        layout2.add_widget(Button("Cancel", self._cancel), 3)
        
        self.fix()

    def _ok(self):
        self.save()
        if not self.data.get("name"):
            state.set_last_err("Name cannot be blank")
            self.find_widget('status').value = state.last_err
            self.screen.reset()
            return

        state.clear_last_err()
        self.find_widget('status').value = state.last_err

        loop.run_until_complete(self._create_arcade_async(self.data.get("name"), self.data.get("nickname"), self.data.get("country"), self.data.get('timezone'), self.data.get('ip')))

        raise NextScene("Create Machine" if self.data.get("is_add_machine") else "Arcade Management")

    async def _create_arcade_async(self, name: str, nickname: Optional[str], country: str, timezone: Optional[str], ip: Optional[str]):
        arcade_id = await data.arcade.create_arcade(name, nickname if nickname != "" else None, country)

        if arcade_id and timezone:
            await data.arcade.set_arcade_timezone(arcade_id, timezone)
        
        if arcade_id and ip:
            await data.arcade.set_arcade_vpn_ip(arcade_id, ip)

        if arcade_id:
            state.set_arcade(arcade_id, country, name)

    def _cancel(self):
        state.clear_last_err()
        self.find_widget('status').value = state.last_err
        raise NextScene("Arcade Management")

class LookupArcadeView(EscFrame):
    back_scene = "Arcade Management"
    def __init__(self, screen):
        super(LookupArcadeView, self).__init__(
            screen,
            screen.height * 2 // 3,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="Lookup Arcade"
        )
        
        layout = Layout([1, 1], fill_frame=True)
        self.add_layout(layout)
        layout.add_widget(RadioButtons([
            ("Name", "1"),
            ("Serial", "2"),
            ("Place ID", "3"),
            ("Arcade ID", "4"),
        ], "Search By:", "search_type"))
        layout.add_widget(Text("Blank = all:", "search_str"), 1)

        layout3 = Layout([100])
        self.add_layout(layout3)
        layout3.add_widget(Text("", f"status", readonly=True, disabled=True))
        
        layout2 = Layout([1, 1, 1, 1])
        self.add_layout(layout2)
        layout2.add_widget(Button("Search", self._lookup), 0)
        layout2.add_widget(Button("Cancel", self._cancel), 3)
        
        self.fix()
    
    def _lookup(self):
        self.save()
        state.clear_search_results()
        search_str = (self.data.get("search_str") or "").strip()

        err = loop.run_until_complete(self._search(self.data.get("search_type"), search_str))
        if err:
            state.set_last_err(err)
            self.find_widget('status').value = state.last_err
            self.screen.reset()
            return

        if len(state.search_results) < 1:
            state.set_last_err("Search returned no results")
            self.find_widget('status').value = state.last_err
            self.screen.reset()
            return

        state.clear_last_err()
        self.find_widget('status').value = state.last_err
        state.search_type = "arcade"
        raise NextScene("Search Results")

    async def _search(self, search_type: str, search_str: str) -> Optional[str]:
        arcades = []
        if not search_str:
            # Nothing typed: list every arcade
            result = await data.arcade.execute(arcade_table.select().order_by(arcade_table.c.id))
            if result is None:
                return "Failed to read arcades"
            arcades = result.fetchall()

        elif search_type == "1":
            arcades = await data.arcade.get_arcade_by_name(search_str) or []

        elif search_type == "2":
            mech = await data.arcade.get_machine(search_str)
            if mech is not None:
                ac = await data.arcade.get_arcade(mech['arcade'])
                if ac is not None:
                    arcades = [ac]

        elif search_type == "3":
            try:
                real_id = int(search_str, 16)
            except ValueError:
                return "Place ID must be hexadecimal"
            ac = await data.arcade.get_arcade(real_id)
            if ac is not None:
                arcades = [ac]

        elif search_type == "4":
            if not _is_number(search_str):
                return "Arcade ID must be a number"
            ac = await data.arcade.get_arcade(int(search_str))
            if ac is not None:
                arcades = [ac]

        else:
            return "Unknown search type"

        results = []
        for ac in arcades:
            res = ac._asdict()
            machines = await data.arcade.get_arcade_machines(res['id'])
            res['mech_ct'] = len(machines) if machines else 0
            results.append(res)

        state.search_results = results
        return None

    def _cancel(self):
        state.clear_last_err()
        self.find_widget('status').value = state.last_err
        raise NextScene("Arcade Management")

class EditArcadeView(EscFrame):
    back_scene = "Arcade Management"
    def __init__(self, screen):
        super(EditArcadeView, self).__init__(
            screen,
            screen.height - 10,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="Edit Arcade",
            on_load=self._redraw
        )

        layout = Layout([100], fill_frame=True)
        self.add_layout(layout)
        layout.add_widget(Text("Name:", "name"))
        layout.add_widget(Text("Nickname:", "nickname"))
        layout.add_widget(Text("Timezone:", "timezone"))
        layout.add_widget(Text("VPN IP:", "ip"))
        layout.add_widget(RadioButtons(_country_options(), "Country:", "country"))

        layout3 = Layout([100])
        self.add_layout(layout3)
        layout3.add_widget(Text("", "status", readonly=True, disabled=True))

        layout2 = Layout([1, 1, 1, 1])
        self.add_layout(layout2)
        layout2.add_widget(Button("Save", self._ok), 0)
        layout2.add_widget(Button("Cancel", self._cancel), 3)

        self.fix()

    def _redraw(self):
        ac = loop.run_until_complete(data.arcade.get_arcade(state.selected_arcade.id))
        if ac is None:
            self.find_widget('status').value = "Arcade not found"
            return

        self.find_widget('name').value = ac['name'] or ""
        self.find_widget('nickname').value = ac['nickname'] or ""
        self.find_widget('timezone').value = ac['timezone'] or ""
        self.find_widget('ip').value = ac['ip'] or ""
        self.find_widget('country').value = ac['country']
        self.find_widget('status').value = ""

    def _ok(self):
        self.save()
        err = loop.run_until_complete(self._update_arcade_async(
            (self.data.get("name") or "").strip(),
            (self.data.get("nickname") or "").strip(),
            (self.data.get("timezone") or "").strip(),
            (self.data.get("ip") or "").strip(),
            self.data.get("country"),
        ))
        if err:
            state.set_last_err(err)
            self.find_widget('status').value = state.last_err
            return

        state.clear_last_err()
        raise NextScene("Arcade Management")

    async def _update_arcade_async(self, name: str, nickname: str, timezone: str, ip: str, country: str) -> Optional[str]:
        if not name:
            return "Name cannot be blank"

        if ip:
            try:
                ipaddress.ip_address(ip)
            except ValueError:
                return "VPN IP is not a valid IP address"

        sql = arcade_table.update(arcade_table.c.id == state.selected_arcade.id).values(
            name=name,
            nickname=nickname if nickname else name,
            country=country,
            timezone=timezone if timezone else None,
            ip=ip if ip else None,
        )
        if await data.arcade.execute(sql) is None:
            return "Failed to update arcade"

        state.set_arcade(state.selected_arcade.id, country, name)
        return None

    def _cancel(self):
        state.clear_last_err()
        self.find_widget('status').value = state.last_err
        raise NextScene("Arcade Management")

class DeleteArcadeView(EscFrame):
    back_scene = "Arcade Management"
    def __init__(self, screen):
        super(DeleteArcadeView, self).__init__(
            screen,
            screen.height * 2 // 3,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="Delete Arcade",
            on_load=self._redraw
        )

        layout = Layout([100], fill_frame=True)
        self.add_layout(layout)
        layout.add_widget(Label("Are you sure you want to delete this arcade? This cannot be undone."))
        layout.add_widget(Label("All of its machines are deleted as well."))
        layout.add_widget(Divider())
        layout.add_widget(Text("Arcade:", "arcade_info", readonly=True, disabled=True))
        layout.add_widget(Text("Machines:", "machine_count", readonly=True, disabled=True))

        layout2 = Layout([1, 1, 1, 1])
        self.add_layout(layout2)
        layout2.add_widget(Button("Delete", self._ok), 0)
        layout2.add_widget(Button("Cancel", self._cancel), 3)

        self.fix()

    def _redraw(self):
        machines = loop.run_until_complete(data.arcade.get_arcade_machines(state.selected_arcade.id))
        self.find_widget('arcade_info').value = str(state.selected_arcade)
        self.find_widget('machine_count').value = str(len(machines) if machines else 0)

    def _ok(self):
        loop.run_until_complete(data.arcade.execute(arcade_table.delete().where(arcade_table.c.id == state.selected_arcade.id)))
        state.clear_arcade()
        state.clear_machine()
        raise NextScene("Arcade Management")

    def _cancel(self):
        raise NextScene("Arcade Management")

class ManageMachineView(EscFrame):
    back_scene = "Main"
    def __init__(self, screen: Screen):
        super(ManageMachineView, self).__init__(
            screen,
            screen.height * 2 // 3,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="Machine Management",
            on_load=self._redraw
        )

        layout = Layout([3])
        self.add_layout(layout)
        layout.add_widget(Button("Create Machine", self._create))
        layout.add_widget(Button("Lookup Machine", self._lookup))
    
    def _redraw(self):
        self._layouts = [self._layouts[0]]
        
        layout = Layout([3])
        self.add_layout(layout)
        layout.add_widget(Button("Reassign Machine", self._reassign, disabled=state.selected_machine.id == 0 or state.selected_machine.id is None))
        layout.add_widget(Button("Edit Machine", self._edit, disabled=state.selected_machine.id == 0 or state.selected_machine.id is None))
        layout.add_widget(Button("Delete Machine", self._del, disabled=state.selected_machine.id == 0 or state.selected_machine.id is None))
        layout.add_widget((Divider()))

        layout2 = Layout([1, 1, 1])
        self.add_layout(layout2)
        a = Text("", f"status", readonly=True, disabled=True)
        a.value = f"Selected Machine: {state.selected_machine}"
        layout2.add_widget(a)
        layout2.add_widget(Button("Back", self._back), 2)
        
        self.fix()

    def _create(self):
        self.save()
        raise NextScene("Create Machine")
    
    def _lookup(self):
        self.save()
        raise NextScene("Lookup Machine")
    
    def _reassign(self):
        self.save()
        raise NextScene("Reassign Machine")
    
    def _edit(self):
        self.save()
        raise NextScene("Edit Machine")
    
    def _del(self):
        self.save()
        raise NextScene("Delete Machine")

    def _back(self):
        self.save()
        raise NextScene("Main")

class CreateMachineView(EscFrame):
    back_scene = "Machine Management"
    def __init__(self, screen: Screen):
        super(CreateMachineView, self).__init__(
            screen,
            screen.height - 10,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="Create Machine",
            on_load=self._redraw
        )

        layout = Layout([100], fill_frame=True)
        self.add_layout(layout)
        layout.add_widget(Text("Arcade ID:", "arcade_id"))
        layout.add_widget(Text("Serial:", "serial"))
        layout.add_widget(Text("Game:", "game_id", max_length=4))
        layout.add_widget(CheckBox("", "Real Cabinet:", "is_cab", ))
        layout.add_widget(RadioButtons(_country_options(allow_unset=True), "Country Override:", "country"))

        layout3 = Layout([100])
        self.add_layout(layout3)
        layout3.add_widget(Text("", f"status", readonly=True, disabled=True))
        
        layout2 = Layout([1, 1, 1, 1])
        self.add_layout(layout2)
        layout2.add_widget(Button("OK", self._ok), 0)
        layout2.add_widget(Button("Cancel", self._cancel), 3)
        
        self.fix()
    
    def _redraw(self):
        # Pre-fill the arcade from the current selection, if there is one
        self.find_widget("arcade_id").value = str(state.selected_arcade.id) if state.selected_arcade.id else ""
        self.find_widget("serial").value = ""
        self.find_widget("game_id").value = ""
        self.find_widget("is_cab").value = False
        self.find_widget("country").value = ""
        self.find_widget("status").value = ""

    def _ok(self):
        self.save()
        err = loop.run_until_complete(self._create_machine_async(
            (self.data.get("arcade_id") or "").strip(),
            (self.data.get("serial") or "").strip().replace("-", "").upper(),
            (self.data.get("game_id") or "").strip().upper(),
            bool(self.data.get("is_cab")),
            self.data.get("country"),
        ))
        if err:
            state.set_last_err(err)
            self.find_widget('status').value = state.last_err
            return

        state.clear_last_err()
        raise NextScene("Machine Management")

    async def _create_machine_async(self, arcade_id: str, serial: str, game: str, is_cab: bool, country: Optional[str]) -> Optional[str]:
        if not _is_number(arcade_id):
            return "Arcade ID must be a number (use Lookup Arcade to find it)"
        if await data.arcade.get_arcade(int(arcade_id)) is None:
            return f"Arcade {arcade_id} not found"

        err = await _check_serial(serial)
        if err:
            return err
        err = _check_game(game)
        if err:
            return err

        machine_id = await data.arcade.create_machine(int(arcade_id), serial, None, game if game else None, is_cab)
        if machine_id is None:
            return "Failed to create machine"

        if country:
            await data.arcade.set_machine_country(machine_id, country)

        state.set_machine(machine_id, serial)
        return None

    def _cancel(self):
        state.clear_last_err()
        self.find_widget('status').value = state.last_err
        raise NextScene("Machine Management")

class LookupMachineView(EscFrame):
    back_scene = "Machine Management"
    def __init__(self, screen):
        super(LookupMachineView, self).__init__(
            screen,
            screen.height * 2 // 3,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="Lookup Machine"
        )
        
        layout = Layout([1, 1], fill_frame=True)
        self.add_layout(layout)
        layout.add_widget(RadioButtons([
            ("Serial", "1"),
            ("Arcade ID", "2"),
            ("Machine ID", "3"),
        ], "Search By:", "search_type"))
        layout.add_widget(Text("Blank = all:", "search_str"), 1)

        layout3 = Layout([100])
        self.add_layout(layout3)
        layout3.add_widget(Text("", f"status", readonly=True, disabled=True))
        
        layout2 = Layout([1, 1, 1, 1])
        self.add_layout(layout2)
        layout2.add_widget(Button("Search", self._lookup), 0)
        layout2.add_widget(Button("Cancel", self._cancel), 3)
        
        self.fix()
    
    def _lookup(self):
        self.save()
        state.clear_search_results()
        search_str = (self.data.get("search_str") or "").strip()

        err = loop.run_until_complete(self._search(self.data.get("search_type"), search_str))
        if err:
            state.set_last_err(err)
            self.find_widget('status').value = state.last_err
            self.screen.reset()
            return

        if len(state.search_results) < 1:
            state.set_last_err("Search returned no results")
            self.find_widget('status').value = state.last_err
            self.screen.reset()
            return

        state.clear_last_err()
        self.find_widget('status').value = state.last_err
        state.search_type = "machine"
        raise NextScene("Search Results")

    async def _search(self, search_type: str, search_str: str) -> Optional[str]:
        machines = []
        if not search_str:
            # Nothing typed: list every machine
            result = await data.arcade.execute(machine_table.select().order_by(machine_table.c.id))
            if result is None:
                return "Failed to read machines"
            machines = result.fetchall()

        elif search_type == "1":
            # Serials are stored without dashes, and a partial serial is fine
            serial = search_str.replace("-", "")
            result = await data.arcade.execute(machine_table.select(machine_table.c.serial.like(f"%{serial}%")).order_by(machine_table.c.id))
            if result is None:
                return "Failed to read machines"
            machines = result.fetchall()

        elif search_type == "2":
            if not _is_number(search_str):
                return "Arcade ID must be a number"
            machines = await data.arcade.get_arcade_machines(int(search_str)) or []

        elif search_type == "3":
            if not _is_number(search_str):
                return "Machine ID must be a number"
            mech = await data.arcade.get_machine(id=int(search_str))
            if mech is not None:
                machines = [mech]

        else:
            return "Unknown search type"

        state.search_results = [m._asdict() for m in machines]
        return None

    def _cancel(self):
        state.clear_last_err()
        self.find_widget('status').value = state.last_err
        raise NextScene("Machine Management")

class EditMachineView(EscFrame):
    back_scene = "Machine Management"
    def __init__(self, screen):
        super(EditMachineView, self).__init__(
            screen,
            screen.height - 10,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="Edit Machine",
            on_load=self._redraw
        )

        layout = Layout([100], fill_frame=True)
        self.add_layout(layout)
        layout.add_widget(Text("Serial:", "serial"))
        layout.add_widget(Text("Board ID:", "board", max_length=15))
        layout.add_widget(Text("Game:", "game_id", max_length=4))
        layout.add_widget(Text("Memo:", "memo", max_length=255))
        layout.add_widget(Text("Timezone:", "timezone"))
        layout.add_widget(CheckBox("", "Real Cabinet:", "is_cab"))
        layout.add_widget(RadioButtons(_country_options(allow_unset=True), "Country Override:", "country"))

        layout3 = Layout([100])
        self.add_layout(layout3)
        layout3.add_widget(Text("", "status", readonly=True, disabled=True))

        layout2 = Layout([1, 1, 1, 1])
        self.add_layout(layout2)
        layout2.add_widget(Button("Save", self._ok), 0)
        layout2.add_widget(Button("Cancel", self._cancel), 3)

        self.fix()

    def _redraw(self):
        mc = loop.run_until_complete(data.arcade.get_machine(id=state.selected_machine.id))
        if mc is None:
            self.find_widget('status').value = "Machine not found"
            return

        self.find_widget('serial').value = mc['serial'] or ""
        self.find_widget('board').value = mc['board'] or ""
        self.find_widget('game_id').value = mc['game'] or ""
        self.find_widget('memo').value = mc['memo'] or ""
        self.find_widget('timezone').value = mc['timezone'] or ""
        self.find_widget('is_cab').value = bool(mc['is_cab'])
        self.find_widget('country').value = mc['country'] or ""
        self.find_widget('status').value = ""

    def _ok(self):
        self.save()
        err = loop.run_until_complete(self._update_machine_async(
            (self.data.get("serial") or "").strip().replace("-", "").upper(),
            (self.data.get("board") or "").strip(),
            (self.data.get("game_id") or "").strip().upper(),
            (self.data.get("memo") or "").strip(),
            (self.data.get("timezone") or "").strip(),
            bool(self.data.get("is_cab")),
            self.data.get("country"),
        ))
        if err:
            state.set_last_err(err)
            self.find_widget('status').value = state.last_err
            return

        state.clear_last_err()
        raise NextScene("Machine Management")

    async def _update_machine_async(self, serial: str, board: str, game: str, memo: str, timezone: str, is_cab: bool, country: Optional[str]) -> Optional[str]:
        err = await _check_serial(serial, state.selected_machine.id)
        if err:
            return err
        err = _check_game(game)
        if err:
            return err
        if len(board) > 15:
            return "Board ID can be at most 15 characters"

        sql = machine_table.update(machine_table.c.id == state.selected_machine.id).values(
            serial=serial,
            board=board if board else None,
            game=game if game else None,
            memo=memo if memo else None,
            timezone=timezone if timezone else None,
            is_cab=is_cab,
            country=country if country else None,
        )
        if await data.arcade.execute(sql) is None:
            return "Failed to update machine"

        state.set_machine(state.selected_machine.id, serial)
        return None

    def _cancel(self):
        state.clear_last_err()
        self.find_widget('status').value = state.last_err
        raise NextScene("Machine Management")

class ReassignMachineView(EscFrame):
    back_scene = "Machine Management"
    def __init__(self, screen):
        super(ReassignMachineView, self).__init__(
            screen,
            screen.height * 2 // 3,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="Reassign Machine",
            on_load=self._redraw
        )

        layout = Layout([100], fill_frame=True)
        self.add_layout(layout)
        layout.add_widget(Text("Machine:", "machine_info", readonly=True, disabled=True))
        layout.add_widget(Text("Current arcade:", "current_arcade", readonly=True, disabled=True))
        layout.add_widget(Divider())
        layout.add_widget(Label("Tip: select an arcade with Lookup Arcade first to pre-fill its ID."))
        layout.add_widget(Text("New arcade ID:", "arcade_id"))

        layout3 = Layout([100])
        self.add_layout(layout3)
        layout3.add_widget(Text("", "status", readonly=True, disabled=True))

        layout2 = Layout([1, 1, 1, 1])
        self.add_layout(layout2)
        layout2.add_widget(Button("Reassign", self._ok), 0)
        layout2.add_widget(Button("Cancel", self._cancel), 3)

        self.fix()

    def _redraw(self):
        mc = loop.run_until_complete(data.arcade.get_machine(id=state.selected_machine.id))
        self.find_widget('machine_info').value = str(state.selected_machine)
        self.find_widget('current_arcade').value = str(mc['arcade']) if mc is not None else "unknown"
        self.find_widget('arcade_id').value = str(state.selected_arcade.id) if state.selected_arcade.id else ""
        self.find_widget('status').value = ""

    def _ok(self):
        self.save()
        err = loop.run_until_complete(self._reassign_async((self.data.get("arcade_id") or "").strip()))
        if err:
            state.set_last_err(err)
            self.find_widget('status').value = state.last_err
            return

        state.clear_last_err()
        raise NextScene("Machine Management")

    async def _reassign_async(self, arcade_id: str) -> Optional[str]:
        if not _is_number(arcade_id):
            return "Arcade ID must be a number (use Lookup Arcade to find it)"
        if await data.arcade.get_arcade(int(arcade_id)) is None:
            return f"Arcade {arcade_id} not found"

        if not await data.arcade.set_machine_arcade(state.selected_machine.id, int(arcade_id)):
            return "Failed to reassign machine"
        return None

    def _cancel(self):
        state.clear_last_err()
        self.find_widget('status').value = state.last_err
        raise NextScene("Machine Management")

class DeleteMachineView(EscFrame):
    back_scene = "Machine Management"
    def __init__(self, screen):
        super(DeleteMachineView, self).__init__(
            screen,
            screen.height * 2 // 3,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="Delete Machine",
            on_load=self._redraw
        )

        layout = Layout([100], fill_frame=True)
        self.add_layout(layout)
        layout.add_widget(Label("Are you sure you want to delete this machine? This cannot be undone."))
        layout.add_widget(Divider())
        layout.add_widget(Text("Machine:", "machine_info", readonly=True, disabled=True))

        layout2 = Layout([1, 1, 1, 1])
        self.add_layout(layout2)
        layout2.add_widget(Button("Delete", self._ok), 0)
        layout2.add_widget(Button("Cancel", self._cancel), 3)

        self.fix()

    def _redraw(self):
        self.find_widget('machine_info').value = str(state.selected_machine)

    def _ok(self):
        loop.run_until_complete(data.arcade.execute(machine_table.delete().where(machine_table.c.id == state.selected_machine.id)))
        state.clear_machine()
        raise NextScene("Machine Management")

    def _cancel(self):
        raise NextScene("Machine Management")

class CreateCardView(EscFrame):
    back_scene = "Card Management"
    def __init__(self, screen: Screen):
        super(CreateCardView, self).__init__(
            screen,
            screen.height * 2 // 3,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="Create Card",
            on_load=self._redraw
        )

        layout = Layout([100], fill_frame=True)
        self.add_layout(layout)
        layout.add_widget(Text("User ID:", "user_id"))
        layout.add_widget(Text("Access Code:", "access_code", max_length=20))
        layout.add_widget(Text("Memo:", "memo", max_length=16))

        layout3 = Layout([100])
        self.add_layout(layout3)
        layout3.add_widget(Text("", "status", readonly=True, disabled=True))

        layout2 = Layout([1, 1, 1, 1])
        self.add_layout(layout2)
        layout2.add_widget(Button("OK", self._ok), 0)
        layout2.add_widget(Button("Cancel", self._cancel), 3)

        self.fix()

    def _redraw(self):
        # Pre-fill the user from the current selection, if there is one
        self.find_widget("user_id").value = str(state.selected_user.id) if state.selected_user.id else ""
        self.find_widget("access_code").value = ""
        self.find_widget("memo").value = ""
        self.find_widget("status").value = ""

    def _ok(self):
        self.save()
        user_id = (self.data.get("user_id") or "").strip()
        access_code = (self.data.get("access_code") or "").strip()
        memo = (self.data.get("memo") or "").strip()

        err = loop.run_until_complete(self._create_card_async(user_id, access_code, memo))
        if err:
            state.set_last_err(err)
            self.find_widget('status').value = state.last_err
            return

        state.clear_last_err()
        raise NextScene("Card Management")

    async def _create_card_async(self, user_id: str, access_code: str, memo: str) -> Optional[str]:
        if not _is_number(user_id):
            return "User ID must be a number (use Lookup User to find it)"
        if not _is_access_code(access_code):
            return "Access code must be exactly 20 digits"
        if len(memo) > 16:
            return "Memo can be at most 16 characters"

        usr = await data.user.get_user(int(user_id))
        if usr is None:
            return f"User {user_id} not found"

        if await data.card.get_card_by_access_code(access_code) is not None:
            return "That access code is already registered"

        card_id = await data.card.create_card(int(user_id), access_code)
        if card_id is None:
            return "Failed to create card"

        if memo:
            await data.card.set_memo_by_access_code(access_code, memo)

        state.set_card(card_id, access_code)
        return None

    def _cancel(self):
        state.clear_last_err()
        self.find_widget('status').value = state.last_err
        raise NextScene("Card Management")

class LookupCardView(EscFrame):
    back_scene = "Card Management"
    def __init__(self, screen):
        super(LookupCardView, self).__init__(
            screen,
            screen.height * 2 // 3,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="Lookup Card"
        )

        layout = Layout([1, 1], fill_frame=True)
        self.add_layout(layout)
        layout.add_widget(RadioButtons([
            ("Access Code", "1"),
            ("Card ID", "2"),
            ("User ID", "3"),
        ], "Search By:", "search_type"))
        layout.add_widget(Text("Blank = all:", "search_str"), 1)

        layout3 = Layout([100])
        self.add_layout(layout3)
        layout3.add_widget(Text("", "status", readonly=True, disabled=True))

        layout2 = Layout([1, 1, 1, 1])
        self.add_layout(layout2)
        layout2.add_widget(Button("Search", self._lookup), 0)
        layout2.add_widget(Button("Cancel", self._cancel), 3)

        self.fix()

    def _lookup(self):
        self.save()
        search_str = (self.data.get("search_str") or "").strip()

        state.clear_search_results()
        err = loop.run_until_complete(self._search(self.data.get("search_type"), search_str))
        if err:
            state.set_last_err(err)
            self.find_widget('status').value = state.last_err
            self.screen.reset()
            return

        if len(state.search_results) < 1:
            state.set_last_err("Search returned no results")
            self.find_widget('status').value = state.last_err
            self.screen.reset()
            return

        state.clear_last_err()
        self.find_widget('status').value = state.last_err
        state.search_type = "card"
        raise NextScene("Search Results")

    async def _search(self, search_type: str, search_str: str) -> Optional[str]:
        cards = []
        if not search_str:
            # Nothing typed: list every card
            result = await data.card.execute(aime_card.select().order_by(aime_card.c.id))
            if result is None:
                return "Failed to read cards"
            cards = result.fetchall()

        elif search_type == "1":
            card = await data.card.get_card_by_access_code(search_str)
            if card is not None:
                cards = [card]

        elif search_type in ("2", "3"):
            if not _is_number(search_str):
                return "ID must be a number"

            if search_type == "2":
                card = await data.card.get_card_by_id(int(search_str))
                if card is not None:
                    cards = [card]
            else:
                cards = await data.card.get_user_cards(int(search_str)) or []

        else:
            return "Unknown search type"

        state.search_results = [c._asdict() for c in cards]
        return None

    def _cancel(self):
        state.clear_last_err()
        self.find_widget('status').value = state.last_err
        raise NextScene("Card Management")

class EditCardView(EscFrame):
    back_scene = "Card Management"
    def __init__(self, screen):
        super(EditCardView, self).__init__(
            screen,
            screen.height * 2 // 3,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="Edit Card",
            on_load=self._redraw
        )

        layout = Layout([100], fill_frame=True)
        self.add_layout(layout)
        layout.add_widget(Text("User ID:", "user_id"))
        layout.add_widget(Text("Access Code:", "access_code", max_length=20))
        layout.add_widget(Text("Memo:", "memo", max_length=16))
        layout.add_widget(CheckBox("", "Locked:", "is_locked"))
        layout.add_widget(CheckBox("", "Banned:", "is_banned"))

        layout3 = Layout([100])
        self.add_layout(layout3)
        layout3.add_widget(Text("", "status", readonly=True, disabled=True))

        layout2 = Layout([1, 1, 1, 1])
        self.add_layout(layout2)
        layout2.add_widget(Button("Save", self._ok), 0)
        layout2.add_widget(Button("Cancel", self._cancel), 3)

        self.fix()

    def _redraw(self):
        card = loop.run_until_complete(data.card.get_card_by_id(state.selected_card.id))
        if card is None:
            self.find_widget('status').value = "Card not found"
            return

        self.find_widget('user_id').value = str(card['user'])
        self.find_widget('access_code').value = card['access_code']
        self.find_widget('memo').value = card['memo'] or ""
        self.find_widget('is_locked').value = bool(card['is_locked'])
        self.find_widget('is_banned').value = bool(card['is_banned'])
        self.find_widget('status').value = ""

    def _ok(self):
        self.save()
        err = loop.run_until_complete(self._update_card_async(
            (self.data.get("user_id") or "").strip(),
            (self.data.get("access_code") or "").strip(),
            (self.data.get("memo") or "").strip(),
            bool(self.data.get("is_locked")),
            bool(self.data.get("is_banned")),
        ))
        if err:
            state.set_last_err(err)
            self.find_widget('status').value = state.last_err
            return

        state.clear_last_err()
        raise NextScene("Card Management")

    async def _update_card_async(self, user_id: str, access_code: str, memo: str, is_locked: bool, is_banned: bool) -> Optional[str]:
        card = await data.card.get_card_by_id(state.selected_card.id)
        if card is None:
            return "Card no longer exists"

        if not _is_number(user_id):
            return "User ID must be a number"
        if not _is_access_code(access_code):
            return "Access code must be exactly 20 digits"
        if len(memo) > 16:
            return "Memo can be at most 16 characters"

        if access_code != card['access_code']:
            if await data.card.get_card_by_access_code(access_code) is not None:
                return "That access code is already registered"

        if int(user_id) != card['user']:
            if await data.user.get_user(int(user_id)) is None:
                return f"User {user_id} not found"

        sql = aime_card.update(aime_card.c.id == card['id']).values(
            user=int(user_id),
            access_code=access_code,
            memo=memo if memo else None,
            is_locked=is_locked,
            is_banned=is_banned,
            # keep the last login time as is (the column would otherwise update itself on every edit)
            last_login_date=aime_card.c.last_login_date,
        )
        if await data.card.execute(sql) is None:
            return "Failed to update card"

        state.set_card(card['id'], access_code)
        return None

    def _cancel(self):
        state.clear_last_err()
        self.find_widget('status').value = state.last_err
        raise NextScene("Card Management")

class DeleteCardView(EscFrame):
    back_scene = "Card Management"
    def __init__(self, screen):
        super(DeleteCardView, self).__init__(
            screen,
            screen.height * 2 // 3,
            screen.width * 2 // 3,
            hover_focus=True,
            can_scroll=False,
            title="Delete Card",
            on_load=self._redraw
        )

        layout = Layout([100], fill_frame=True)
        self.add_layout(layout)
        layout.add_widget(Label("Are you sure you want to delete this card? This cannot be undone."))
        layout.add_widget(Divider())
        layout.add_widget(Text("Card:", "card_info", readonly=True, disabled=True))

        layout2 = Layout([1, 1, 1, 1])
        self.add_layout(layout2)
        layout2.add_widget(Button("Delete", self._ok), 0)
        layout2.add_widget(Button("Cancel", self._cancel), 3)

        self.fix()

    def _redraw(self):
        self.find_widget('card_info').value = str(state.selected_card)

    def _ok(self):
        loop.run_until_complete(data.card.delete_card(state.selected_card.id))
        state.clear_card()
        raise NextScene("Card Management")

    def _cancel(self):
        raise NextScene("Card Management")

class BackupView(EscFrame):
    back_scene = "Main"
    def __init__(self, screen):
        super(BackupView, self).__init__(
            screen,
            screen.height * 3 // 4,
            screen.width * 3 // 4,
            hover_focus=True,
            can_scroll=False,
            title="Backup Database",
            on_load=self._redraw
        )

        layout = Layout([100], fill_frame=True)
        self.add_layout(layout)
        layout.add_widget(Label("Saves the database to a .sql file in this folder:"))
        layout.add_widget(Label(_backup_dir()))
        layout.add_widget(Divider())
        layout.add_widget(Text("File name:", "file"))
        layout.add_widget(Label("Blank = aime_backup_<date>_<time>.sql"))
        layout.add_widget(Divider())

        _add_db_fields(self)

        layout3 = Layout([100])
        self.add_layout(layout3)
        layout3.add_widget(TextBox(6, name="status", as_string=True, line_wrap=True, readonly=True))

        layout2 = Layout([1, 1, 1, 1])
        self.add_layout(layout2)
        layout2.add_widget(Button("Backup", self._ok), 0)
        layout2.add_widget(Button("Back", self._back), 3)

        self.fix()

    def _redraw(self):
        _reset_db_fields(self)
        self.find_widget('file').value = ""

    def _ok(self):
        self.save()
        err, file = _backup_database(self.data.get("file"), _read_db_fields(self.data))
        if err:
            self.find_widget('status').value = err
            return

        msg = f"Backup complete ({max(1, path.getsize(file) // 1024)} KB):\n{file}"
        aime_err, aime_file = _backup_aime(file)
        if aime_err:
            msg += f"\n{aime_err}"
        elif aime_file:
            msg += f"\nAlso saved your aime card ID:\n{aime_file}"
        else:
            msg += "\nNo DEVICE\\aime.txt found, so no aime card ID was saved."
        self.find_widget('status').value = msg

    def _back(self):
        raise NextScene("Main")

class RestoreView(EscFrame):
    back_scene = "Main"
    def __init__(self, screen):
        super(RestoreView, self).__init__(
            screen,
            screen.height - 4,
            screen.width * 3 // 4,
            hover_focus=True,
            can_scroll=False,
            title="Restore Database",
            on_load=self._redraw
        )

        layout = Layout([100], fill_frame=True)
        self.add_layout(layout)
        layout.add_widget(Label("This OVERWRITES the tables in the database with the backup you pick."))
        layout.add_widget(Label("Backups (newest first):"))
        self._backup_items: List[Tuple[str, str]] = []   # (label, file) without the check mark
        self._marking = False
        layout.add_widget(ScrollListBox(Widget.FILL_FRAME, [("", "")], name="selfile", add_scroll_bar=True, on_change=self._mark_selected))

        layout4 = Layout([100])
        self.add_layout(layout4)
        layout4.add_widget(Text("Other file:", "file"))
        layout4.add_widget(Label("Other file = full path, or file name. Otherwise, select above file."))
        layout4.add_widget(Divider())

        _add_db_fields(self)

        layout5 = Layout([100])
        self.add_layout(layout5)
        layout5.add_widget(CheckBox("save the current data first (recommended)", "Safety backup:", "safety"))
        layout5.add_widget(CheckBox("put back the aime.txt saved with the backup (recommended)", "Aime card ID:", "aime"))
        layout5.add_widget(Text("Type YES:", "confirm"))
        layout5.add_widget(TextBox(5, name="status", as_string=True, line_wrap=True, readonly=True))

        layout2 = Layout([1, 1, 1, 1])
        self.add_layout(layout2)
        layout2.add_widget(Button("Restore", self._ok), 0)
        layout2.add_widget(Button("Back", self._back), 3)

        self.fix()

    def _redraw(self):
        _reset_db_fields(self)
        self.find_widget('file').value = ""
        self.find_widget('confirm').value = ""
        self.find_widget('safety').value = True
        self.find_widget('aime').value = True

        backups = _list_backups()
        box = self.find_widget('selfile')
        self._backup_items = [(_backup_label(p), p) for p in backups]
        if backups:
            box.options = list(self._backup_items)
            box.value = backups[0]
            self._mark_selected()
        else:
            box.options = [(f"No aime_backup*.sql files found in {_backup_dir()}", "")]
            box.value = ""

    def _mark_selected(self):
        """Puts a check mark to the left of the selected backup and blank space to the left of the others."""
        if self._marking or not self._backup_items:
            return
        box = self.find_widget('selfile')
        current = box.value
        self._marking = True
        try:
            box.options = [(("\u2713 " if file == current else "  ") + label, file) for label, file in self._backup_items]
        finally:
            self._marking = False

    def _ok(self):
        self.save()
        status = self.find_widget('status')

        other = (self.data.get("file") or "").strip()
        if other:
            file = other if path.isabs(other) else path.join(_backup_dir(), other)
        else:
            file = self.data.get("selfile") or ""

        if not file:
            status.value = "Pick a backup from the list, or type a file name"
            return
        if not path.isfile(file):
            status.value = f"Backup file not found: {file}"
            return
        if (self.data.get("confirm") or "").strip().upper() != "YES":
            status.value = "Nothing restored. Type YES in the box above to confirm."
            return

        err, safety = _restore_database(file, _read_db_fields(self.data), bool(self.data.get("safety")))
        saved = f"\nCurrent data was saved first to: {safety}" if safety else ""
        if err:
            status.value = err + saved
            return

        # Whatever was selected before may not exist in the restored data
        state.clear_user()
        state.clear_card()
        state.clear_arcade()
        state.clear_machine()

        self.find_widget('confirm').value = ""
        aime_msg = _restore_aime(file) if self.data.get("aime") else ""
        status.value = f"Restore complete:\n{file}{saved}" + (f"\n{aime_msg}" if aime_msg else "")

    def _back(self):
        raise NextScene("Main")

def demo(screen:Screen, scene: Scene):
    scenes = [
        Scene([MainView(screen)], -1, name="Main"),
        Scene([ManageUserView(screen)], -1, name="User Management"),
        Scene([CreateUserView(screen)], -1, name="Create User"),
        Scene([LookupUserView(screen)], -1, name="Lookup User"),
        Scene([SearchResultsView(screen)], -1, name="Search Results"),
        Scene([ManageCardView(screen)], -1, name="Card Management"),
        Scene([EditUserView(screen)], -1, name="Edit User"),
        Scene([DeleteUserView(screen)], -1, name="Delete User"),
        Scene([PlayerScoresView(screen)], -1, name="Player Scores"),
        Scene([SongListView(screen)], -1, name="Song List"),
        Scene([BackupView(screen)], -1, name="Backup Database"),
        Scene([RestoreView(screen)], -1, name="Restore Database"),
        Scene([ManageArcadeView(screen)], -1, name="Arcade Management"),
        Scene([CreateArcadeView(screen)], -1, name="Create Arcade"),
        Scene([LookupArcadeView(screen)], -1, name="Lookup Arcade"),
        Scene([EditArcadeView(screen)], -1, name="Edit Arcade"),
        Scene([DeleteArcadeView(screen)], -1, name="Delete Arcade"),
        Scene([ManageMachineView(screen)], -1, name="Machine Management"),
        Scene([LookupMachineView(screen)], -1, name="Lookup Machine"),
        Scene([CreateMachineView(screen)], -1, name="Create Machine"),
        Scene([EditMachineView(screen)], -1, name="Edit Machine"),
        Scene([ReassignMachineView(screen)], -1, name="Reassign Machine"),
        Scene([DeleteMachineView(screen)], -1, name="Delete Machine"),
        Scene([CreateCardView(screen)], -1, name="Create Card"),
        Scene([LookupCardView(screen)], -1, name="Lookup Card"),
        Scene([EditCardView(screen)], -1, name="Edit Card"),
        Scene([DeleteCardView(screen)], -1, name="Delete Card"),
    ]

    screen.play(scenes, stop_on_resize=False, start_scene=scene, allow_int=True)

last_scene = None

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Database utilities")
    parser.add_argument(
        "--config", "-c", type=str, help="Config folder to use", default="config"
    )
    args = parser.parse_args()
    
    cfg = CoreConfig()
    if path.exists(f"{args.config}/core.yaml"):
        cfg_dict = yaml.safe_load(open(f"{args.config}/core.yaml"))
        cfg_dict.get("database", {})["loglevel"] = "info"
        cfg.update(cfg_dict)

    if not path.exists(cfg.server.log_dir):
        mkdir(cfg.server.log_dir)

    if not access(cfg.server.log_dir, W_OK):
        print(
            f"Log directory {cfg.server.log_dir} NOT writable, please check permissions"
        )
        exit(1)

    data = CxbData(cfg)

    while True:
        try:
            # On Windows asciimatics only treats the console as Unicode when its code page is 65001 (UTF-8).
            # Otherwise every character counts as one cell wide, so Japanese (double-width) song titles push the
            # rest of the row over and leave stray characters behind as you scroll. Always use the Unicode-aware drawing.
            Screen.wrapper(demo, catch_interrupt=True, arguments=[last_scene], unicode_aware=True)
            exit(0)
        except ResizeScreenError as e:
            last_scene = e.scene
