# Star Gym — Gym Management System

Desktop gym management system (Python / tkinter / SQLite) integrated with a **ZKTeco K40** fingerprint
device over the network. Arabic (RTL) interface.

نظام إدارة جيم بواجهة عربية، مربوط بجهاز بصمة ZKTeco K40: تسجيل اللاعبين والموظفين بالبصمة،
عرض حالة الاشتراك لحظة البصمة، تجديد الاشتراكات، الدفعات الجزئية، حضور وانصراف الموظفين،
وتقرير يومي يُرسل لصاحب الجيم عبر واتساب ويب. وتطبيق عرض فقط لصاحب الجيم على كمبيوتره، يشتغل
حتى لو كمبيوتر الجيم مطفي.

## Features

- **Live check-in screen**: on each fingerprint scan it shows the member's name, days left, and a
  colour + sound alert (green = active, orange = ends in ≤ 3 days, red = expired / unknown fingerprint).
  Duplicate scans within a few minutes are ignored.
- **Member registration** (name, gender, phone) with fingerprint enrollment. A member can hold several
  subscription types at once (e.g. weights + aerobics), each with its own duration, price and payment; the
  remaining balance is computed automatically. The scan screen shows every type with its own days left.
- **Editing**: member name / phone, and the duration of a member's latest subscription of each type.
- **Renewals** per subscription type (continuing from its current end date) or adding a new type to an
  existing member, optional payment toward an old balance, and full subscription / payment history.
- **Section login**: the app opens on a men / women login, each section with its own password
  (PBKDF2-hashed). After logging in, the whole interface (registration, renewals, member list, daily report)
  works on that section only, and *Switch section* returns to the login. The daily report and the staff
  screens have their own passwords too.
- **Staff** registration, check-in / check-out (alternating scans), worked hours per day, and history.
- **Daily report**: staff attendance, number of members who attended, new subscribers and renewals (names,
  subscription types, amount paid and remaining balance for each), balance settlements, and total payments,
  sent to the owner through WhatsApp Web — no paid services. Long reports are copied and pasted instead of
  being put in the link. Optional auto-send (Windows) presses Enter
  for you, only when the foreground window is a browser tab with WhatsApp Web.
- **Owner viewer (read-only)**: a separate desktop app for the gym owner's own computer that shows the
  gym's data (check-ins, member lists, staff hours, daily report) even when the gym PC is switched off.
  See [Owner viewer](#owner-viewer-read-only-works-when-the-gym-pc-is-off).
- Automatic backups (startup, periodic, on exit; last 30 kept), error log, single-instance guard.

## Requirements

- Windows, Python 3.10+
- ZKTeco K40 (or compatible) device reachable over TCP (default port 4370)

```bash
pip install -r requirements.txt
python main.py
```

## Device network setup (direct cable)

When the device is connected straight to the PC (no router), use a static IP on a **separate subnet**
(not the same one as the Wi-Fi router):

| | Device | PC (Ethernet adapter) |
|---|---|---|
| IP | `192.168.50.2` | `192.168.50.1` |
| Subnet mask | `255.255.255.0` | `255.255.255.0` |
| Gateway | `192.168.50.1` or `0.0.0.0` | *(empty)* |
| DHCP | **OFF** | — |

Leaving the gateway empty on the PC keeps internet traffic on Wi-Fi.

## Configuration

Defaults live in `config.py`. To change them without touching the code (also for the `.exe`), create a
`config.json` next to the program — see `config.example.json`
(`DEVICE_IP`, `DEVICE_PORT`, `GYM_NAME`, `CURRENCY`, `BACKUP_EVERY_HOURS`, `SYNC_*`, ...).

## Build a Windows executable

```bat
build_exe.bat
```
Produces `dist\StarGym.exe`. The database (`gym.db`), `backups/`, `app.log` and `config.json` live next to
the executable, so put it in its own folder (e.g. `C:\StarGym`).

## Owner viewer (read-only, works when the gym PC is off)

The owner gets a separate read-only desktop app. It never touches the main program: the gym PC uploads an
**encrypted** snapshot of `gym.db` to a private cloud bucket (Supabase Storage), and the viewer on the owner's
PC downloads and displays it.

```
Gym PC                          Cloud (Supabase Storage)          Owner PC
StarGym.exe + gym.db  ──►  SyncAgent.exe ──► [encrypted snapshot] ──► OwnerViewer.exe
                           (every minute)                            (pulls every minute)
```

- **`SyncAgent.exe`** (gym PC, next to `gym.db`): opens `gym.db` read-only, uploads an encrypted copy when it
  changed, and a small heartbeat (`status.json`) so the viewer knows whether the gym PC is on.
- **`OwnerViewer.exe`** (owner PC): tabs for check-ins, members (search, filters, details and payment
  history), staff (today status and 30-day history) and the daily report for any date; optional men / women
  filter. When the gym PC is off it shows the last synced data with the time of the last sync; with no
  internet it shows the last downloaded copy. It never writes: the snapshot is opened with SQLite `mode=ro`.

### Setup

1. Create a free **Supabase** project and a **private** Storage bucket named `gym-sync`.
2. From *Project Settings → API*, copy the project URL and the **secret key** (`sb_secret_...`).
   Never use the publishable key, and never share or commit the secret key.
3. Put the settings in `config.json` **on both PCs** (same values; the passphrase must match):

```json
{
  "SYNC_URL": "https://xxxxxxxx.supabase.co",
  "SYNC_KEY": "sb_secret_...",
  "SYNC_BUCKET": "gym-sync",
  "SYNC_PASSPHRASE": "a long passphrase of your choice",
  "GYM_NAME": "Star Gym",
  "CURRENCY": "دينار"
}
```

4. Build both programs from the project folder (needs `pip install cryptography`):

```bat
build_sync_tools.bat
```

5. Gym PC: copy `dist\SyncAgent.exe` next to `StarGym.exe` / `gym.db`, add the `SYNC_*` settings to its
   `config.json`, run it (no window; see `sync_agent.log`) and put a shortcut in `shell:startup` to start
   it with Windows.
6. Owner PC: copy `dist\OwnerViewer.exe` and `config.json` to any folder and run it. It needs neither Python
   nor `gym.db`.

To try it without building: `python sync_agent.py` then `python owner_viewer.py`.

### Security notes

- The snapshot is encrypted (Fernet, key derived from `SYNC_PASSPHRASE` with PBKDF2) before it leaves the gym
  PC, so the cloud only stores ciphertext. Keep the passphrase safe: without it the data can't be decrypted.
- The secret key gives full access to the Supabase project: use a project dedicated to the gym and keep
  `config.json` out of Git (it is in `.gitignore`).
- The viewer has no passwords: anyone who can run it on the owner's PC (with the right `config.json`) sees
  all data.

## Forgotten password

Passwords are stored as salted PBKDF2 hashes, so they can't be read back — only replaced. The owner uses
`reset_passwords_gui.py` (build it with `build_reset_tool.bat` → `ResetPasswords.exe`) to set a new password
for the men / women section, the report, or the staff screens. It backs up `gym.db` first. Keep the tool
with the owner, not on the gym PC. `reset_passwords.py` is the console version.

## Project structure

```
main.py             entry point (logging, single instance, backups)
config.py           settings (+ optional config.json overrides)
db.py               SQLite schema and all data logic
device.py           fingerprint device thread (live capture, enrollment, jobs queue)
reports.py          daily report text + WhatsApp Web link
reset_passwords_gui.py  owner's password recovery tool
sync_common.py      cloud sync helpers (encryption, Supabase Storage upload / download)
sync_agent.py       runs on the gym PC: uploads an encrypted read-only snapshot of gym.db
owner_viewer.py     runs on the owner's PC: read-only viewer of the synced data
gui/                tkinter windows (main, register, renew, members list, staff, report, access)
assets/             app icon
build_exe.bat, build_reset_tool.bat, build_sync_tools.bat   PyInstaller build scripts
test_db.py, test_reports.py   tests (temporary databases)
```

## Tests

```bash
python test_db.py
python test_reports.py
```

The sync agent and the owner viewer are not covered by these tests.

## Notes

- Fingerprint device numbers: staff use 1–99, members use 100 and up; numbers already used on the device
  (e.g. the admin) are skipped automatically.
- The password protection is an application-level control. `gym.db` itself is **not encrypted**, so anyone
  with access to the files can open it with another tool.
- `gym.db` contains personal data: never commit it (it is in `.gitignore`).
