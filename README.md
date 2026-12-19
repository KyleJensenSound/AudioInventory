# Audio Inventory

A desktop app for Windows and macOS that tracks audio equipment, checks gear out to people, prints
barcode labels sized for 12 mm Brother P-Touch tape, and imports and exports CSV files. It can also
act as a web server, so other computers, tablets and phones on the same network can use it in a browser.

The app is written in Python using only the standard library: Tkinter for the window, SQLite for the
database, and its own Code 128 and PDF code. Nothing else needs to be installed.

## Download and install

**Get the installers from the [Releases page](https://github.com/KyleJensenSound/AudioInventory/releases/latest).**
Under *Assets*, download the one for your computer:

| Computer | Download |
|---|---|
| Windows PC with an Intel or AMD processor (most PCs) | `AudioInventory-Setup-<version>-x64.exe` |
| Windows PC with an ARM processor (Snapdragon, Surface Pro X, ARM Copilot+ laptops) | `AudioInventory-Setup-<version>-arm64.exe` |
| Mac with Apple silicon (M1 or later) or an Intel processor, macOS 11 or later | `AudioInventory-<version>.dmg` |
| Debian 12+, Ubuntu 22.04+, Linux Mint 21+ and relatives, 64-bit PC | `audioinventory_<version>_amd64.deb` |
| Debian, Ubuntu or Raspberry Pi OS on 64-bit ARM (e.g. Raspberry Pi 4 or 5) | `audioinventory_<version>_arm64.deb` |
| Arch Linux, Manjaro, EndeavourOS, 64-bit PC | `audioinventory-<version>-1-x86_64.pkg.tar.zst` |

Not sure which Windows you have? Open *Settings > System > About* and look at *System type*:
"x64-based" or "ARM-based".

* **Windows:** run the downloaded installer and follow the steps. If Windows SmartScreen says it
  protected your PC, click **More info > Run anyway** (the installer isn't code-signed).
* **Mac:** open the .dmg and drag **Audio Inventory** onto **Applications**. The first time, right-click
  the app in Applications and choose **Open**, then **Open** again (it isn't signed by Apple).
* **Debian / Ubuntu / Mint / Raspberry Pi OS:** open the .deb with your software installer, or in the
  folder you downloaded it to run `sudo apt install ./audioinventory_<version>_amd64.deb` (or `_arm64.deb`).
* **Arch / Manjaro:** in the folder you downloaded it to run
  `sudo pacman -U audioinventory-<version>-1-x86_64.pkg.tar.zst`.

On Linux the program appears in your applications menu as **Audio Inventory**, and `audioinventory`
starts it from a terminal (`audioinventory --serve` runs only the web server, with no window). It
is installed in `/opt/audioinventory`; your database is in `~/.local/share/AudioInventory`.
Remove it with `sudo apt remove audioinventory` or `sudo pacman -R audioinventory`; your database
stays.

Installing a newer version over an older one keeps your inventory database and settings.
Python is not needed when you use the installers.

## Starting it when you log in

Tick **File → Start Audio Inventory when I log in** and the program opens by itself each time you
log in to the computer. Tick **…minimized** as well to have it wait in the taskbar or Dock instead of
opening its window, which is handy when the computer runs the web server for others (see
*Server → Web server settings → Start the web server when Audio Inventory opens*). Untick it to stop.

It's a per-user setting stored by the operating system: a *Run* entry in the registry on Windows,
a launch agent in `~/Library/LaunchAgents` on a Mac, and `~/.config/autostart/audioinventory.desktop`
on Linux (GNOME, KDE, Xfce, Cinnamon and others). On Windows, it also shows up in *Task Manager →
Startup apps*, where it can be turned off too. A Mac may show a notification that a "background item" was added;
that is this setting.

## What the Windows installer does

* installs for all users in `Program Files\Audio Inventory` (or, if you choose, just for you
  without admin rights);
* adds Start menu and (optionally) desktop shortcuts;
* optionally adds the Windows Firewall rule so phones and tablets can reach the web server;
* appears in *Settings > Apps* for uninstalling. Uninstalling removes the program and its firewall
  rule but **keeps your database and settings** (in `%APPDATA%\AudioInventory`).

## Updates

Audio Inventory checks this GitHub repository for new versions. When one is available it shows
what's new and offers **Update now**, **Remind me later** or **Skip this version**. **Update now**
downloads the installer for your computer, backs up your database, closes the program, installs the
update and starts the program again.

Choose how it works under **Help → Update settings…**:

* **Check for new versions:** every time the program starts, every 30 days (the default), or never.
  **Help → Check for updates…** checks right away whatever this is set to.
* **Install automatically:** new versions download in the background and install the next time the
  program starts, without asking. The status bar says when one is waiting.

Details:

* Before every update the database is copied to the `backups` folder next to the settings
  (`%APPDATA%\AudioInventory\backups` on Windows, `~/Library/Application Support/AudioInventory/backups`
  on a Mac).
* **Windows:** the installer shows its progress and may ask for administrator permission if the
  program was installed for all users. **Mac:** the new app replaces the old one where it is, usually
  in Applications. If the program can't write there, the new disk image opens instead; drag the app
  onto Applications and choose *Replace*.
* Downloads come only from this repository's releases and are checked against the file sizes and
  checksums GitHub lists for them.
* Run from the Python source files, the program can check for updates but not install them: it
  offers the release page instead.

## Running it from the source code (developers)

Python 3 is needed (from https://www.python.org/downloads/; on Windows tick *"Add python.exe to
PATH"*). In the project folder run `py AudioInventory.py` on Windows or `python3 AudioInventory.py`
on a Mac. Homebrew's Python on a Mac also needs `brew install python-tk`.

The footer shows the version and build number, for example *Version 1.1.0 (build 20261216.2119)*.
Each installer build gets a new build number automatically: the date and time it was built, written
by `stamp_build.py`. The app icon is in `icons/`; to redraw it, change and run
`tools/make_icon.py` (needs `pip install pillow`).

## Building the installers and publishing a release

The GitHub Actions workflow builds six installers and attaches them to a release on the
[Releases page](https://github.com/KyleJensenSound/AudioInventory/releases):

* Windows x64 and Windows ARM64, each built natively on its own kind of Windows;
* one Mac .dmg whose app runs natively on both Apple silicon and Intel Macs (universal), built with
  python.org's Python;
* Linux .deb packages for 64-bit PCs and 64-bit ARM, built in an Ubuntu 22.04 container so they run
  on that and anything newer (`installer/linux/build_linux.sh`);
* an Arch Linux package made from the same 64-bit PC build (`installer/linux/arch/PKGBUILD`).

Each Linux package is installed and started (web server and window) in a clean system as part of
the build.

To publish a new version:

1. Change `__version__` in `inventory/__init__.py` (for example to `1.2.0`) and push the change.
2. Either push a matching tag (`git tag v1.2.0` then `git push origin v1.2.0`), or on GitHub open
   **Actions > Build installers > Run workflow**.

To test the build without publishing anything, untick *Publish the installers as a release* in the
**Run workflow** box. The installers are then only kept as the run's artifacts.

Once a release is published, copies of the program that check for updates will find it and offer it.

The release is named after the version (`v1.2.0`). Running the workflow again for the same version
replaces that release's installers. The tag must match `__version__`, or the release step stops.

**Security warnings:** the installers aren't signed with a paid certificate, so the first launch
on another computer shows a warning:

* Windows SmartScreen: click **More info > Run anyway**.
* Mac: right-click the app > **Open** > **Open** (or *System Settings > Privacy & Security >
  Open Anyway*).

To get rid of these, the Windows installer needs a code-signing certificate and the Mac app needs
an Apple Developer ID (99 USD/year) plus notarization.

## First steps

1. **File → Import assets CSV…** and choose your asset export (for example `Assets1.csv`).
   * Asset types, locations, statuses and conditions are taken from the file.
   * Custodians in the file (`FIRSTNAME`, `LASTNAME`, `PERSONNELBARCODE`) become entries in the
     People list. Items marked `ISCHECKEDOUT = true` stay checked out to those people.
   * If assets already exist, you can **merge** (rows are matched by ASSETID, then by
     ASSETBARCODE) or **replace** everything.
2. **File → Export all assets CSV…** writes the same 48 columns in the same order, plus a `FOLDER`
   column you can turn off. The file can go back into your other system or into Excel.

## Features

| Tab | What it does |
|---|---|
| **Assets** | Search across name, number, brand, model, serial and notes. Filter by type, location, status, or custody (available / checked out / overdue). Click a column header to sort. Double-click a row to edit every field from the CSV. You can also duplicate items, bulk-edit a field (for example move 20 items to a new location), and print labels. Right-click a row for the same actions. Overdue items are shown in red and checked-out items in blue. |
| **Check out / in** | Built for a USB barcode scanner, which types the code and presses Enter. To check out, scan the person's badge (or type a name), scan each item, then press **Check out**. A due date is optional; `+7` means one week from today. To check in, scan an item and it is returned immediately. |
| **People** | Add, edit or delete people, or groups such as a show or a venue. Selecting a person shows the items they hold, which you can check in from there. You can also print ID barcode labels for people. |
| **History** | Every check-out and return. You can export it as CSV. |

### Folders

The **Assets** and **People** tabs both have a folder list on the left, and each tab has its own
folders: asset folders appear only on the Assets tab, and people folders only on the People tab.
Folders on the two tabs can share a name, so *Shows / 01 Sister Act* can exist on both tabs, one
holding the show's gear and the other its crew.

* **Create** a folder with **New folder**. Select a folder and choose **Subfolder** to put a folder
  inside it. You can nest folders as deep as you like.
* **File** items by dragging selected rows onto a folder, or with **Move to folder…** (a button
  and a right-click menu item). Dragging onto *Not in a folder* removes items from their folder.
  You can also pick the folder in the edit dialog. New items go into the folder you are viewing.
* **Reorganize** folders by dragging one folder onto another to nest it. Right-click a folder to
  rename it, delete it, or move it back to the top level.
* **View** a folder by clicking it. The list then shows what is in that folder and in all its
  subfolders. The numbers next to each folder are item counts. Press Ctrl/Cmd+A to select
  everything in the list, then print labels or check it all out at once.
* **Delete** a folder and the items inside it are kept; they just become *Not in a folder*.
* Each asset or person is in at most one folder.

Databases from earlier versions, when both tabs shared one set of folders, are converted the first
time this version opens them. A folder that held only assets becomes an asset folder, and one that
held only people becomes a people folder. A folder that held both is split into an asset folder and
a people folder with the same name. Empty folders appear on both tabs; delete any you don't need.

**CSV and folders:** exports add a `FOLDER` column after the standard columns, holding a path such
as `Shows/01 Sister Act`. Importing a file with that column puts items back into those folders and
creates any folders that are missing. If another system rejects the extra column, untick
**File → Include FOLDER column in exports**. The export then has exactly the original 48 columns.

Other menu commands:

* **Inventory → Edit lists**: rename or remove asset types, locations, statuses, conditions and vendors.
* **File → New / Open / Back up database**: the default database is
  `%APPDATA%\AudioInventory\inventory.db` on Windows and
  `~/Library/Application Support/AudioInventory/inventory.db` on a Mac.
* Shortcuts: Ctrl/Cmd+F to search, Ctrl/Cmd+N for a new asset, Ctrl/Cmd+P to print labels.

## Printing P-Touch labels

Select assets and choose **Print labels…**. Check the preview, then click **Print**.

**Print** sends the labels straight to the Brother driver and tells it the tape size for every
label. You don't need to set the tape in the driver's own settings first:

* **Windows:** the app picks the driver's paper entry that matches your tape width (for example
  "12mm") and sets landscape orientation and each label's exact length.
* **Mac:** the app uses the matching size from the driver's list. If the driver accepts custom
  sizes, each label is sent at its exact length.

The **Printer** box chooses the P-Touch. A Brother printer is selected automatically, and the app
remembers your choice. **Tape size (driver)** is set to *Automatic*, which matches the tape width
chosen above. If your driver names its tape sizes differently, pick the right one by hand. The line
underneath shows what will be sent. Changing **Tape width** updates both the layout and the driver
size. Tick **Flip 180°** if labels come out upside down.

**Open PDF** and **Save PDF…** are still there for P-touch Editor or other software. If you print
the PDF from a viewer, you need to set the printer to 12 mm tape, landscape and 100 % / Actual
size yourself.

Each label shows a Code 128 barcode of the asset number, the item name in bold, and the asset
number. Label settings are saved between sessions:

* **Bar width**: 0.282 mm is exactly 2 printer dots on 180-dpi models (PT-D series,
  PT-P700/P710BT/P750W). On 360-dpi models, 0.212 mm gives shorter labels.
* **Printable height**: 8.5 mm by default for 12 mm tape. If the tops of the bars are cut off,
  lower it.
* **Layout**: either barcode with text beside it, or text under the barcode.
* Other tape widths (6, 9, 18 and 24 mm) are also available.

## Using it from a web browser (web server)

The computer running Audio Inventory can share the inventory with other devices on the same network.
They open it in an ordinary web browser; nothing has to be installed on them.

1. On the main computer, choose **Server → Web server settings…**.
2. Pick a **port**, for example 8080 (any free number from 1024 to 65535). Setting a **password** is
   recommended: without one, anyone on the network who opens the page can change the inventory.
3. Click **Start server**. The window shows the address, normally `http://audioinventory.local:8080/`,
   followed by the computer's IP address (such as `http://192.168.1.20:8080/`) as a fallback. The
   first address also appears at the bottom right of the main window. **Copy address** puts it on the
   clipboard.
4. On another device, type that address into the browser.

### The audioinventory.local name

The server announces itself on the network as **audioinventory.local**, using multicast DNS, the same
method printers and Macs use. So the address keeps working when the computer's IP address changes.
iPhones, iPads, Macs and Windows 10/11 understand .local names without any setup. Some Android
phones and older devices don't: use the IP address there.

* Change the name under **Network name** (for example `shop-inventory` for `shop-inventory.local`), or
  leave it blank to use only the IP address. Use a different name for each copy running on the same
  network. The window warns you if another device already answers to the name.
* To drop the `:8080` from the address, set the port to **80**. The address is then just
  `http://audioinventory.local/`. Port 80 must not be in use by another program.
* On Windows, the **Allow through Windows Firewall** button also allows the name announcements
  (UDP port 5353).

**If the page opens on the main computer (`http://127.0.0.1:8080/`) but times out from other
devices, Windows Firewall is blocking it.** In **Server → Web server settings…** click **Allow through
Windows Firewall** and approve the Windows prompt. This removes any block rules for the app and allows
its port on every network type. Windows treats a rebuilt .exe as a new program, so do this again after
rebuilding. The first time the server starts, Windows may also ask whether to allow the app. If you
answer there, tick both **Private** and **Public**: cancelling that question is what creates a block
rule. On a Mac, allow incoming connections if asked. Tick **Start the web server
when Audio Inventory opens** to have it start on its own each time.

### Scanning barcodes with a phone or tablet camera

On the **Check out / in** tab, the **📷 Scan** buttons open the camera:

* **Scan** next to the person field reads a badge and selects that person.
* **Scan items** under check-out adds each item you scan to the list. Press **Done**, then **Check out**.
* **Scan items** under check-in checks each item in as soon as it is scanned.
* On the **Assets** tab, **📷 Scan** finds an asset and opens it.

Each scan beeps and buzzes (green for success, red with the reason if it's already out, not found,
and so on), and you can keep scanning without touching the screen. **Light** turns on the phone's
torch where the browser allows it.

**Live scanning needs the secure address.** Browsers only allow the camera on secure (https://)
pages, so the same port also accepts `https://audioinventory.local:8080/`. The certificate is made by
your own server, not a public certificate authority, so the first time each device opens the secure
address the browser warns that the connection is not private. Choose **Advanced → Proceed** (Chrome)
or **Show Details → visit this website** (Safari). After that the camera works. On the plain
`http://` address, the scan window offers a button that switches to the secure address, and a
**Take a photo of the label** button that works without it. Turn HTTPS off in the web server settings
if you don't want it.

Tips: fill most of the frame with the label, hold the phone steady for a moment so it focuses, and
avoid glare on glossy tape.

### What the web page can do

The web page can do everything the desktop window does:

* search, sort and filter assets, and add, edit, duplicate, bulk edit and delete them;
* folders, including dragging assets and people onto folders;
* check out and check in, including the scanning station and camera scanning;
* people, history, and editing the lists;
* CSV import and export, and database backup (as a download).

**Labels** from the web page either print on the P-Touch attached to the *server* computer, using the
same direct-to-driver printing, or download as a PDF.

Changes show up everywhere: the desktop window and every open browser refresh within a few seconds.

Some things stay on the main computer: creating, opening or switching the database file is done only in
the desktop window. The web server always uses whichever database the desktop window has open.

**Running only the server, with no window.** This is handy on a spare computer:

```bash
python AudioInventory.py --serve --port 8080 --password "choose-one"
```

Add a database path to use a particular file. Without one, it uses the same database as the desktop
app. Press Ctrl+C to stop it.

Add `--name shop-inventory` to change the .local name, or `--no-https` to accept plain HTTP only.

**Security note.** Plain http:// connections are not encrypted. The https:// address is encrypted, but
it uses a self-signed certificate, so the browser can't confirm which computer it's talking to. Both
are meant for a trusted local network such as the shop or venue LAN. Don't forward the port to the
internet. If you need access from outside, use a VPN.

## Several users

The database is a single SQLite file. You can keep it on a shared or synced folder and open it with
**File → Open database…**. Only one computer should edit it at a time. The web server, described
above, is the better way for several people to work at once. Use **File → Back up
database…** regularly.

## Tests

```bash
python -m unittest discover tests
```

## License

Audio Inventory is open source under the [MIT License](LICENSE): you may use, copy, change and
share it freely, as long as the copyright and license notice stay with it.
Copyright (c) 2026 Kyle Jensen Sound Design.

All text in the app, the web page and printed labels uses the
[Lexend](https://fontsource.org/fonts/lexend) typeface, which ships inside the app, so nothing
has to be installed. Lexend is copyright 2019 The Lexend Project Authors and is used under the
[SIL Open Font License 1.1](inventory/fonts/OFL.txt).
