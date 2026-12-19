"""Tkinter desktop interface (Windows and macOS)."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import tkinter as tk
from datetime import datetime
from tkinter import ttk, filedialog, messagebox, simpledialog
from tkinter import font as tkfont

from . import db as dbm
from . import labels as lab
from . import printing
from . import fonts
from . import updater
from . import autostart
from .config import app_data_dir, load_config, save_config
from .db import InventoryDB, is_true, is_overdue, short_date, person_display

APP_NAME = "Audio Inventory"
from . import COPYRIGHT, FOOTER, VERSION_TEXT
IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform.startswith("win")
MOD = "Command" if IS_MAC else "Control"
MOD_LABEL = "Cmd" if IS_MAC else "Ctrl"
# The app's text font: Lexend, which ships with the app (fonts.register() makes it available to
# this process). The other names are only used if that fails.
UI_FONT_CHOICES = ("Lexend", "Century Gothic", "CenturyGothic", "URW Gothic", "TeX Gyre Adventor", "Futura")
PREVIEW_FONT = "Lexend"   # label previews use the font the labels print in
UI_FONT = "TkDefaultFont"
UI_NAMED_FONTS = ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont",
                  "TkSmallCaptionFont", "TkIconFont", "TkTooltipFont")


def apply_ui_font(root: tk.Misc) -> str:
    """Switch every standard Tk font to Lexend (or the nearest installed); returns the family."""
    global UI_FONT, PREVIEW_FONT
    try:
        installed = {f.lower(): f for f in tkfont.families(root)}
    except tk.TclError:                       # the system's font engine failed: keep Tk's own default
        return UI_FONT
    family = next((installed[c.lower()] for c in UI_FONT_CHOICES if c.lower() in installed), None)
    if family and family.lower() != "lexend":
        PREVIEW_FONT = "Arial" if IS_WIN else "Helvetica"
    if family:
        for name in UI_NAMED_FONTS:
            try:
                tkfont.nametofont(name, root).configure(family=family)
            except tk.TclError:
                pass
    try:
        UI_FONT = family or tkfont.nametofont("TkDefaultFont", root).actual("family")
    except tk.TclError:
        UI_FONT = family or "TkDefaultFont"
    return UI_FONT


# --------------------------------------------------------------- app config

def open_file(path: str):
    """Open a file with the system's default application."""
    if IS_WIN:
        os.startfile(path)  # type: ignore[attr-defined]
    elif IS_MAC:
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


# --------------------------------------------------------------- helpers

class SortableTree(ttk.Treeview):
    """Treeview with clickable column headers for sorting."""

    def __init__(self, master, columns, headings, widths, **kw):
        super().__init__(master, columns=columns, show="headings", **kw)
        self._sort = (None, False)
        for c, h, w in zip(columns, headings, widths):
            self.heading(c, text=h, command=lambda c=c: self.sort_by(c))
            self.column(c, width=w, minwidth=40, stretch=w >= 150)

    def sort_by(self, col, toggle=True):
        last, rev = self._sort
        rev = (not rev) if (toggle and last == col) else (rev if not toggle else False)
        items = [(self.set(k, col), k) for k in self.get_children("")]

        def key(v):
            s = v[0]
            d = dbm.parse_date(s) if "/" in s or "-" in s else None
            if d:
                return (1, d.timestamp(), "")
            try:
                return (0, float(s), "")
            except ValueError:
                return (2, 0, s.lower())
        items.sort(key=key, reverse=rev)
        for i, (_, k) in enumerate(items):
            self.move(k, "", i)
        self._sort = (col, rev)
        for c in self["columns"]:
            t = self.heading(c, "text").rstrip(" ▲▼")
            self.heading(c, text=t + ((" ▼" if rev else " ▲") if c == col else ""))

    def resort(self):
        if self._sort[0]:
            self.sort_by(self._sort[0], toggle=False)


def scrolled(parent, widget_factory):
    frame = ttk.Frame(parent)
    w = widget_factory(frame)
    ys = ttk.Scrollbar(frame, orient="vertical", command=w.yview)
    xs = ttk.Scrollbar(frame, orient="horizontal", command=w.xview)
    w.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
    w.grid(row=0, column=0, sticky="nsew")
    ys.grid(row=0, column=1, sticky="ns")
    xs.grid(row=1, column=0, sticky="ew")
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    return frame, w


class Dialog(tk.Toplevel):
    def __init__(self, master, title):
        super().__init__(master)
        self.title(title)
        self.transient(master.winfo_toplevel())
        self.result = None
        self.bind("<Escape>", lambda e: self.destroy())

    def show(self):
        self.update_idletasks()
        top = self.master.winfo_toplevel()
        x = top.winfo_rootx() + max(0, (top.winfo_width() - self.winfo_reqwidth()) // 2)
        y = top.winfo_rooty() + max(0, (top.winfo_height() - self.winfo_reqheight()) // 3)
        self.geometry(f"+{x}+{y}")
        self.grab_set()
        self.wait_window()
        return self.result


# --------------------------------------------------------------- folders

NO_TARGET = object()   # drop target meaning "not a folder"
NO_FOLDER_LABEL = "(no folder)"


def folder_choices(db: InventoryDB, kind: str) -> list[tuple[str, int]]:
    """[(path, id)] of the asset or people folders, sorted by path, e.g. ("Shows/Sister Act", 4)."""
    return sorted(((path, fid) for fid, path in db.folder_paths(kind).items()), key=lambda t: t[0].lower())


class FolderCombo(ttk.Combobox):
    """Read-only drop-down of folder paths. get_folder() returns an id or None."""

    def __init__(self, master, db: InventoryDB, kind: str, folder_id=None, **kw):
        self.choices = folder_choices(db, kind)
        super().__init__(master, values=[NO_FOLDER_LABEL] + [p for p, _ in self.choices], state="readonly", **kw)
        path = dict((i, p) for p, i in self.choices).get(folder_id)
        self.set(path or NO_FOLDER_LABEL)

    def get_folder(self):
        return dict(self.choices).get(self.get())


class FolderPane(ttk.Frame):
    """Folder tree shown beside the asset and people lists.

    The Assets tab shows only asset folders and the People tab only people
    folders; each tab has its own tree. Selecting a folder shows what is inside it
    and in its subfolders. Drag rows from the list onto a folder to file them;
    drag a folder onto another to nest it.
    """

    def __init__(self, master, app, kind: str, on_select):
        super().__init__(master)
        self.app, self.kind, self.on_select = app, kind, on_select
        self._last = "all"
        self._known: set = set()
        self._drag = {}
        noun = "assets" if kind == "asset" else "people"
        self.noun = noun
        ttk.Label(self, text="Folders", font=(UI_FONT, 10, "bold")).pack(anchor="w")
        frame = ttk.Frame(self)
        frame.pack(fill="both", expand=True, pady=(4, 4))
        self.tree = ttk.Treeview(frame, show="tree", selectmode="browse")
        ys = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ys.set)
        self.tree.pack(side="left", fill="both", expand=True)
        ys.pack(side="right", fill="y")
        self.tree.column("#0", width=180)
        self.tree.tag_configure("special", foreground="#555")
        self.tree.tag_configure("drop", background="#cfe3ff")
        btns = ttk.Frame(self)
        btns.pack(fill="x")
        ttk.Button(btns, text="New folder", command=self.new_folder).pack(side="left", fill="x", expand=True)
        ttk.Button(btns, text="Subfolder", command=self.new_subfolder).pack(side="left", fill="x", expand=True)
        btns2 = ttk.Frame(self)
        btns2.pack(fill="x", pady=(4, 0))
        ttk.Button(btns2, text="Rename", command=self.rename).pack(side="left", fill="x", expand=True)
        ttk.Button(btns2, text="Delete", command=self.delete).pack(side="left", fill="x", expand=True)
        ttk.Label(self, text=f"Drag {noun} onto a folder to file them.", foreground="#666",
                  wraplength=200).pack(anchor="w", pady=(6, 0))
        self.tree.bind("<<TreeviewSelect>>", self._selected)
        self.tree.bind("<ButtonPress-1>", self._press, add="+")
        self.tree.bind("<B1-Motion>", self._motion, add="+")
        self.tree.bind("<ButtonRelease-1>", self._release, add="+")
        self.tree.bind("<F2>", lambda e: self.rename())
        self.menu = tk.Menu(self, tearoff=0)
        self.menu.add_command(label="New folder…", command=self.new_folder)
        self.menu.add_command(label="New subfolder…", command=self.new_subfolder)
        self.menu.add_command(label="Rename…", command=self.rename)
        self.menu.add_command(label="Move to top level", command=self.to_top)
        self.menu.add_separator()
        self.menu.add_command(label="Delete folder…", command=self.delete)
        self.tree.bind("<Button-2>" if IS_MAC else "<Button-3>", self._popup)
        if IS_MAC:
            self.tree.bind("<Control-Button-1>", self._popup)

    # state --------------------------------------------------------------
    def selected(self):
        """None = everything, "unfiled", or a folder id."""
        sel = self.tree.selection()
        iid = sel[0] if sel else "all"
        if iid == "all":
            return None
        if iid == "unfiled":
            return "unfiled"
        return int(iid[1:])

    def selected_folder_id(self):
        f = self.selected()
        return f if isinstance(f, int) else None

    def select_folder(self, fid):
        iid = f"f{fid}" if fid else "all"
        if self.tree.exists(iid):
            self.tree.selection_set(iid)
            self.tree.see(iid)

    def _selected(self, _e=None):
        cur = self.tree.selection()[0] if self.tree.selection() else "all"
        if cur != self._last:
            self._last = cur
            self.on_select()

    def refresh(self):
        db = self.app.db
        opened = {i for i in self._all_iids() if self.tree.item(i, "open")}
        sel = self.tree.selection()[0] if self.tree.selection() else "all"
        self.tree.delete(*self.tree.get_children())
        counts = db.folder_counts(self.kind)
        folders = db.folders(self.kind)
        children: dict = {}
        for f in folders:
            children.setdefault(f["parent_id"], []).append(f)

        def total(fid):
            return counts.get(fid, 0) + sum(total(c["id"]) for c in children.get(fid, []))

        everyone = db.asset_count() if self.kind == "asset" else len(db.all_people())
        self.tree.insert("", "end", iid="all", text=f"All {self.noun}  ({everyone})", tags=("special",))
        self.tree.insert("", "end", iid="unfiled", text=f"Not in a folder  ({counts.get(None, 0)})", tags=("special",))

        def add(parent_iid, parent_id):
            for f in children.get(parent_id, []):
                iid = f"f{f['id']}"
                self.tree.insert(parent_iid, "end", iid=iid, text=f"{f['name']}  ({total(f['id'])})",
                                 open=iid in opened or iid not in self._known)
                add(iid, f["id"])
        add("", None)
        self._known = set(self._all_iids())
        if not self.tree.exists(sel):
            sel = "all"
        self.tree.selection_set(sel)
        self._last = sel

    def _all_iids(self, parent=""):
        for i in self.tree.get_children(parent):
            yield i
            yield from self._all_iids(i)

    # folder commands ----------------------------------------------------
    def _ask_name(self, title, prompt, initial=""):
        name = simpledialog.askstring(title, prompt, initialvalue=initial, parent=self)
        return name.strip() if name and name.strip() else None

    def _create(self, parent_id):
        where = f" inside “{self.app.db.folder_path(parent_id)}”" if parent_id else ""
        name = self._ask_name("New folder", f"Folder name{where}:")
        if not name:
            return
        try:
            fid = self.app.db.create_folder(name, parent_id, kind=self.kind)
        except ValueError as e:
            messagebox.showerror("New folder", str(e), parent=self)
            return
        self.app.refresh_folders()
        self.select_folder(fid)

    def new_folder(self):
        self._create(None)

    def new_subfolder(self):
        fid = self.selected_folder_id()
        if not fid:
            messagebox.showinfo("New subfolder", "Select the folder to put the new subfolder in.", parent=self)
            return
        self._create(fid)

    def rename(self):
        fid = self.selected_folder_id()
        if not fid:
            return
        f = self.app.db.get_folder(fid)
        name = self._ask_name("Rename folder", "New name:", f["name"])
        if not name or name == f["name"]:
            return
        try:
            self.app.db.rename_folder(fid, name)
        except ValueError as e:
            messagebox.showerror("Rename folder", str(e), parent=self)
            return
        self.app.refresh_all()

    def to_top(self):
        fid = self.selected_folder_id()
        if fid:
            self._move_folder(fid, None)

    def delete(self):
        fid = self.selected_folder_id()
        if not fid:
            return
        db = self.app.db
        ids = db.folder_descendants(fid)
        inside = (f"{len(db.search_assets(folder=fid))} asset(s)" if self.kind == "asset"
                  else f"{len(db.all_people(fid))} person/people")
        sub = f" and its {len(ids) - 1} subfolder(s)" if len(ids) > 1 else ""
        if not messagebox.askyesno(
                "Delete folder",
                f"Delete “{db.folder_path(fid)}”{sub}?\n\n"
                f"The {inside} inside are NOT deleted; "
                f"they just won't be in a folder any more.", parent=self, icon="warning"):
            return
        db.delete_folder(fid)
        self.app.refresh_all()

    def _move_folder(self, fid, new_parent):
        try:
            self.app.db.move_folder(fid, new_parent)
        except ValueError as e:
            messagebox.showerror("Move folder", str(e), parent=self)
            return
        self.app.refresh_all()   # lists too: the folder being viewed may now contain more items

    def _popup(self, e):
        row = self.tree.identify_row(e.y)
        if row:
            self.tree.selection_set(row)
        self.menu.tk_popup(e.x_root, e.y_root)

    # drag and drop --------------------------------------------------------
    def target_at(self, x_root, y_root):
        """Folder id, None (= "Not in a folder") or NO_TARGET for a screen point."""
        if self.winfo_containing(x_root, y_root) is not self.tree:
            return NO_TARGET
        row = self.tree.identify_row(y_root - self.tree.winfo_rooty())
        if row == "unfiled":
            return None
        if row.startswith("f"):
            return int(row[1:])
        return NO_TARGET

    def hover(self, x_root=None, y_root=None):
        for i in self._all_iids():
            tags = [t for t in self.tree.item(i, "tags") if t != "drop"]
            self.tree.item(i, tags=tags)
        if x_root is None:
            return
        t = self.target_at(x_root, y_root)
        if t is not NO_TARGET:
            iid = "unfiled" if t is None else f"f{t}"
            self.tree.item(iid, tags=list(self.tree.item(iid, "tags")) + ["drop"])

    def _press(self, e):
        row = self.tree.identify_row(e.y)
        self._drag = {"row": row, "x": e.x_root, "y": e.y_root, "moving": False} if row.startswith("f") else {}

    def _motion(self, e):
        d = self._drag
        if not d:
            return
        if not d["moving"] and abs(e.x_root - d["x"]) + abs(e.y_root - d["y"]) > 8:
            d["moving"] = True
        if d["moving"]:
            self.hover(e.x_root, e.y_root)

    def _release(self, e):
        d, self._drag = self._drag, {}
        if not d or not d.get("moving"):
            return
        self.hover()
        src = int(d["row"][1:])
        row = self.tree.identify_row(e.y)
        if row == d["row"]:
            return
        if row.startswith("f"):
            self._move_folder(src, int(row[1:]))
        elif row in ("all", "unfiled"):
            self._move_folder(src, None)

    def file_items(self, ids, target):
        """Put items of this pane's kind into target (folder id or None)."""
        if not ids:
            return
        self.app.db.set_folder(self.kind, ids, target)
        where = f"“{self.app.db.folder_path(target)}”" if target else "no folder"
        self.app.status(f"Moved {len(ids)} {self.noun if len(ids) != 1 else self.kind} to {where}")
        self.app.refresh_all()


def enable_item_drag(tree: ttk.Treeview, pane: FolderPane):
    """Let rows of a list be dragged onto a folder in pane (keeps multi-selection)."""
    state: dict = {}
    mods = 0x0001 | 0x0004 | (0x0008 if IS_MAC else 0)   # shift, control, command

    def press(e):
        state.clear()
        if tree.identify_region(e.x, e.y) not in ("cell", "tree"):
            return
        row = tree.identify_row(e.y)
        if not row:
            return
        state.update(row=row, x=e.x_root, y=e.y_root, moving=False, defer=False)
        if row in tree.selection() and len(tree.selection()) > 1 and not (e.state & mods):
            state["defer"] = True     # keep the multi-selection in case this becomes a drag
            return "break"

    def motion(e):
        if not state.get("row"):
            return
        if not state["moving"] and abs(e.x_root - state["x"]) + abs(e.y_root - state["y"]) > 8:
            state["moving"] = True
            tree.configure(cursor="hand2")
        if state["moving"]:
            pane.hover(e.x_root, e.y_root)

    def release(e):
        if not state.get("row"):
            return
        tree.configure(cursor="")
        if state["moving"]:
            pane.hover()
            target = pane.target_at(e.x_root, e.y_root)
            if target is not NO_TARGET:
                pane.file_items([int(i) for i in tree.selection()], target)
        elif state["defer"]:
            tree.selection_set(state["row"])
            tree.focus(state["row"])
        state.clear()

    tree.bind("<ButtonPress-1>", press, add="+")
    tree.bind("<B1-Motion>", motion, add="+")
    tree.bind("<ButtonRelease-1>", release, add="+")
    tree.bind(f"<{MOD}-a>", lambda e: (tree.selection_set(tree.get_children()), "break")[1])


class FolderPicker(Dialog):
    """Choose a folder to move items into. result = {"folder": id or None}."""

    def __init__(self, master, db: InventoryDB, kind: str, count: int, noun: str, current=None):
        super().__init__(master, f"Move {count} {noun} to folder")
        self.db, self.kind = db, kind
        f = ttk.Frame(self, padding=10)
        f.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(f, show="tree", selectmode="browse", height=14)
        self.tree.column("#0", width=300)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda e: self.ok())
        self.tree.bind("<Return>", lambda e: self.ok())
        b = ttk.Frame(f)
        b.pack(fill="x", pady=(8, 0))
        ttk.Button(b, text="New folder…", command=self.new).pack(side="left")
        ttk.Button(b, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(b, text="Move", command=self.ok, default="active").pack(side="right", padx=6)
        self.fill(current)

    def fill(self, select=None):
        self.tree.delete(*self.tree.get_children())
        self.tree.insert("", "end", iid="none", text="(no folder: remove from folder)")
        children: dict = {}
        for fo in self.db.folders(self.kind):
            children.setdefault(fo["parent_id"], []).append(fo)

        def add(piid, pid):
            for fo in children.get(pid, []):
                iid = f"f{fo['id']}"
                self.tree.insert(piid, "end", iid=iid, text=fo["name"], open=True)
                add(iid, fo["id"])
        add("", None)
        iid = f"f{select}" if select else "none"
        if self.tree.exists(iid):
            self.tree.selection_set(iid)
            self.tree.see(iid)
        self.tree.focus_set()

    def new(self):
        sel = self.tree.selection()
        parent = int(sel[0][1:]) if sel and sel[0].startswith("f") else None
        where = f" inside “{self.db.folder_path(parent)}”" if parent else ""
        name = simpledialog.askstring("New folder", f"Folder name{where}:", parent=self)
        if not name or not name.strip():
            return
        try:
            fid = self.db.create_folder(name, parent, kind=self.kind)
        except ValueError as e:
            messagebox.showerror("New folder", str(e), parent=self)
            return
        self.fill(fid)

    def ok(self):
        sel = self.tree.selection()
        if not sel:
            return
        self.result = {"folder": None if sel[0] == "none" else int(sel[0][1:])}
        self.destroy()


# --------------------------------------------------------------- asset editor

ASSET_FORM = [
    ("Details", [
        ("ASSETNAME", "Item name *", "entry"), ("ASSETBARCODE", "Asset number / barcode", "entry"),
        ("BRAND", "Brand", "entry"), ("MANUFACTURER", "Manufacturer", "entry"), ("MODEL", "Model", "entry"),
        ("SERIALNUMBER", "Serial number", "entry"), ("ASSETTYPE", "Asset type", "lookup:type"),
        ("LOCATION", "Location", "lookup:location"), ("STATUS", "Status", "lookup:status"),
        ("CONDITION", "Condition", "lookup:condition"), ("NOTES", "Notes", "text"),
    ]),
    ("Purchase & value", [
        ("VENDOR", "Vendor", "lookup:vendor"), ("DATEPURCHASED", "Date purchased", "entry"),
        ("PURCHASEPRICE", "Purchase price", "entry"), ("PURCHASEORDERNUMBER", "PO number", "entry"),
        ("ACCOUNTCODE", "Account code", "entry"), ("CURRENTVALUE", "Current value", "entry"),
        ("SCRAPVALUE", "Scrap value", "entry"), ("DEPRECIATIONMETHOD", "Depreciation method", "entry"),
        ("RECOVERYPERIOD", "Recovery period (years)", "entry"), ("DATEINSERVICE", "Date in service", "entry"),
        ("DATEWARRANTYEXPIRES", "Warranty expires", "entry"),
    ]),
    ("Service & audit", [
        ("NEXTSERVICEDUEDATE", "Next service due", "entry"), ("SERVICEAGREEMENT_ID", "Service agreement ID", "entry"),
        ("INCLUDEINAUDIT", "Include in audit", "bool"), ("LASTAUDITDATE", "Last audit date", "entry"),
        ("DATEAUDITED", "Date audited", "entry"),
    ]),
    ("Other IDs", [
        ("PARENTASSET_ID", "Parent asset ID", "entry"), ("DEPARTMENT_ID", "Department ID", "entry"),
        ("OWNER_PERSONNELGROUP_ID", "Owner group ID", "entry"), ("OWNER_PERSONNEL_ID", "Owner personnel ID", "entry"),
        ("AUTOBARCODE", "Auto barcode", "readonly"),
    ]),
    ("Custody (read-only)", [
        ("ISCHECKEDOUT", "Checked out", "readonly"), ("CUSTODIAN", "Custodian", "readonly"),
        ("PERSONNELBARCODE", "Custodian barcode", "readonly"), ("CHECKOUTDATE", "Checkout date", "readonly"),
        ("DUEDATE", "Due date", "readonly"), ("ASSETID", "Asset ID", "readonly"),
        ("DATECREATED", "Created", "readonly"), ("DATEUPDATED", "Updated", "readonly"),
    ]),
]


class AssetDialog(Dialog):
    def __init__(self, master, db: InventoryDB, asset: dict | None, copy=False, folder_id=None):
        title = "New asset" if (asset is None or copy) else f"Edit {asset.get('ASSETBARCODE', '')}"
        super().__init__(master, title)
        self.db = db
        self.original = dict(asset or {})
        rec = dict(asset or {})
        if asset and asset.get("ASSETID"):
            folder_id = db.folder_of("asset", asset["ASSETID"])
        top = ttk.Frame(self, padding=(10, 10, 10, 0))
        top.pack(fill="x")
        ttk.Label(top, text="Folder").pack(side="left", padx=(0, 8))
        self.folder = FolderCombo(top, db, "asset", folder_id, width=40)
        self.folder.pack(side="left")
        if copy:
            for k in ["ASSETID", "ASSETBARCODE", "SERIALNUMBER", "DATECREATED", "DATEUPDATED", "AUTOBARCODE",
                      "CHECKOUTDATE"] + dbm.CUSTODY_COLUMNS + ["ISCHECKEDOUT", "DUEDATE"]:
                rec.pop(k, None)
        self.is_new = not rec.get("ASSETID")
        if self.is_new:
            rec.setdefault("ASSETBARCODE", db.next_barcode())
            rec.setdefault("INCLUDEINAUDIT", "true")
            rec.setdefault("DEPRECIATIONMETHOD", "Straight Line")
            rec.setdefault("RECOVERYPERIOD", "5")
        self.vars: dict[str, tk.Variable] = {}
        self.texts: dict[str, tk.Text] = {}
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=10, pady=(10, 0))
        first = None
        for tab, fields in ASSET_FORM:
            f = ttk.Frame(nb, padding=10)
            nb.add(f, text=tab)
            f.columnconfigure(1, weight=1)
            for r, (col, label, kind) in enumerate(fields):
                ttk.Label(f, text=label).grid(row=r, column=0, sticky="nw", pady=3, padx=(0, 8))
                val = rec.get(col, "") or ""
                if kind == "text":
                    t = tk.Text(f, width=46, height=4, wrap="word", font="TkDefaultFont")
                    t.insert("1.0", val)
                    t.grid(row=r, column=1, sticky="nsew", pady=3)
                    f.rowconfigure(r, weight=1)
                    self.texts[col] = t
                    continue
                if kind == "bool":
                    v = tk.BooleanVar(value=is_true(val))
                    ttk.Checkbutton(f, variable=v).grid(row=r, column=1, sticky="w", pady=3)
                    self.vars[col] = v
                    continue
                v = tk.StringVar(value=val)
                self.vars[col] = v
                if kind.startswith("lookup:"):
                    w = ttk.Combobox(f, textvariable=v, values=[""] + db.lookup_names(kind.split(":")[1]), width=44)
                elif kind == "readonly":
                    w = ttk.Entry(f, textvariable=v, width=46, state="readonly")
                else:
                    w = ttk.Entry(f, textvariable=v, width=46)
                w.grid(row=r, column=1, sticky="ew", pady=3)
                if first is None and kind == "entry":
                    first = w
        btns = ttk.Frame(self, padding=10)
        btns.pack(fill="x")
        ttk.Label(btns, text="Dates: M/D/YYYY.  New lookup values (types, locations…) are added automatically.",
                  foreground="#666").pack(side="left")
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(btns, text="Save", command=self.save, default="active").pack(side="right", padx=6)
        self.bind(f"<{MOD}-s>", lambda e: self.save())
        if first:
            first.focus_set()

    def save(self):
        rec = {}
        for col, v in self.vars.items():
            if col in ("ISCHECKEDOUT", "CUSTODIAN", "PERSONNELBARCODE", "CHECKOUTDATE", "DUEDATE",
                       "DATECREATED", "DATEUPDATED", "AUTOBARCODE"):
                continue
            val = v.get()
            if isinstance(v, tk.BooleanVar):
                val = "true" if val else "false"
            rec[col] = str(val).strip()
        for col, t in self.texts.items():
            rec[col] = t.get("1.0", "end").strip()
        if not rec.get("ASSETNAME"):
            messagebox.showerror("Missing name", "Please enter an item name.", parent=self)
            return
        if not self.is_new:
            rec["ASSETID"] = self.original["ASSETID"]
        else:
            rec.pop("ASSETID", None)
            if rec.get("ASSETBARCODE") == self.db.next_barcode():
                rec["AUTOBARCODE"] = "Yes"
        rec["DATEUPDATED"] = dbm.now_str()
        try:
            self.result = self.db.save_asset(rec, commit=False)
            self.db.set_folder("asset", [self.result], self.folder.get_folder(), commit=False)
            self.db.conn.commit()
        except ValueError as e:
            self.db.conn.rollback()
            messagebox.showerror("Cannot save", str(e), parent=self)
            return
        self.destroy()


# --------------------------------------------------------------- people editor

class PersonDialog(Dialog):
    FIELDS = [("FIRSTNAME", "First name (or group / show name)"), ("LASTNAME", "Last name"),
              ("PERSONNELBARCODE", "Personnel barcode"), ("EMAIL", "Email"), ("PHONE", "Phone"),
              ("DEPARTMENT", "Department"), ("NOTES", "Notes")]

    def __init__(self, master, db: InventoryDB, person: dict | None, folder_id=None):
        super().__init__(master, "New person" if not person or not person.get("PERSONNEL_ID") else "Edit person")
        self.db = db
        self.person = person or {}
        if self.person.get("PERSONNEL_ID"):
            folder_id = db.folder_of("person", self.person["PERSONNEL_ID"])
        f = ttk.Frame(self, padding=12)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1)
        self.vars = {}
        for r, (col, label) in enumerate(self.FIELDS):
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", pady=3, padx=(0, 8))
            v = tk.StringVar(value=self.person.get(col, ""))
            e = ttk.Entry(f, textvariable=v, width=40)
            e.grid(row=r, column=1, sticky="ew", pady=3)
            self.vars[col] = v
            if r == 0:
                e.focus_set()
        n = len(self.FIELDS)
        ttk.Label(f, text="Folder").grid(row=n, column=0, sticky="w", pady=3, padx=(0, 8))
        self.folder = FolderCombo(f, db, "person", folder_id, width=38)
        self.folder.grid(row=n, column=1, sticky="ew", pady=3)
        ttk.Label(f, text="Leave the barcode blank to assign one automatically (PSN#######).",
                  foreground="#666").grid(row=n + 1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        b = ttk.Frame(self, padding=(12, 0, 12, 12))
        b.pack(fill="x")
        ttk.Button(b, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(b, text="Save", command=self.save, default="active").pack(side="right", padx=6)
        self.bind("<Return>", lambda e: self.save())

    def save(self):
        rec = {k: v.get() for k, v in self.vars.items()}
        if self.person.get("PERSONNEL_ID"):
            rec["PERSONNEL_ID"] = self.person["PERSONNEL_ID"]
        try:
            self.result = self.db.save_person(rec, commit=False)
            self.db.set_folder("person", [self.result], self.folder.get_folder(), commit=False)
            self.db.conn.commit()
        except ValueError as e:
            self.db.conn.rollback()
            messagebox.showerror("Cannot save", str(e), parent=self)
            return
        self.destroy()


class PersonPicker(Dialog):
    """Choose a person (type to filter, or scan their barcode)."""

    def __init__(self, master, db: InventoryDB, title="Choose person"):
        super().__init__(master, title)
        self.db = db
        f = ttk.Frame(self, padding=10)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="Search or scan personnel barcode:").pack(anchor="w")
        self.q = tk.StringVar()
        e = ttk.Entry(f, textvariable=self.q, width=40)
        e.pack(fill="x", pady=4)
        e.focus_set()
        self.list = tk.Listbox(f, height=14, activestyle="dotbox", exportselection=False)
        self.list.pack(fill="both", expand=True)
        b = ttk.Frame(f)
        b.pack(fill="x", pady=(8, 0))
        ttk.Button(b, text="New person…", command=self.new).pack(side="left")
        ttk.Button(b, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(b, text="Choose", command=self.choose).pack(side="right", padx=6)
        self.q.trace_add("write", lambda *a: self.refresh())
        e.bind("<Return>", lambda ev: self.choose())
        e.bind("<Down>", lambda ev: (self.list.focus_set(), self.list.selection_set(0)))
        self.list.bind("<Double-Button-1>", lambda ev: self.choose())
        self.list.bind("<Return>", lambda ev: self.choose())
        self.refresh()

    def refresh(self):
        q = self.q.get().strip().lower()
        self.people = [p for p in self.db.all_people()
                       if not q or q in f"{p['FIRSTNAME']} {p['LASTNAME']} {p['PERSONNELBARCODE']} {p['EMAIL']}".lower()]
        self.list.delete(0, "end")
        for p in self.people:
            self.list.insert("end", f"{person_display(p['FIRSTNAME'], p['LASTNAME'])}   [{p['PERSONNELBARCODE']}]")
        if self.people:
            self.list.selection_set(0)

    def choose(self):
        exact = self.db.find_person(self.q.get())
        if exact:
            self.result = exact
        else:
            sel = self.list.curselection()
            if not sel:
                return
            self.result = self.people[sel[0]]
        self.destroy()

    def new(self):
        pid = PersonDialog(self, self.db, {"FIRSTNAME": self.q.get()}).show()
        if pid:
            self.result = self.db.get_person(pid)
            self.destroy()


# --------------------------------------------------------------- labels

class LabelDialog(Dialog):
    """Preview and print P-Touch labels for a list of (number, name) pairs."""

    def __init__(self, master, db: InventoryDB, items: list[tuple[str, str]], what="asset"):
        super().__init__(master, f"Print {len(items)} label(s)")
        self.db = db
        self.items = items
        self.what = what
        self.idx = 0
        self.s = lab.LabelSettings.from_dict(db.get_meta("label_settings", {}))
        root = ttk.Frame(self, padding=10)
        root.pack(fill="both", expand=True)

        pv = ttk.LabelFrame(root, text="Preview (actual proportions)", padding=8)
        pv.pack(fill="x")
        self.canvas = tk.Canvas(pv, height=150, width=640, background="#d9d9d9", highlightthickness=0)
        self.canvas.pack(fill="x")
        nav = ttk.Frame(pv)
        nav.pack(fill="x", pady=(6, 0))
        ttk.Button(nav, text="◀", width=3, command=lambda: self.step(-1)).pack(side="left")
        ttk.Button(nav, text="▶", width=3, command=lambda: self.step(1)).pack(side="left", padx=4)
        self.info = ttk.Label(nav, text="")
        self.info.pack(side="left", padx=8)

        opt = ttk.LabelFrame(root, text="Label settings", padding=8)
        opt.pack(fill="x", pady=8)
        self.v = {}

        def row(r, c, label, widget):
            ttk.Label(opt, text=label).grid(row=r, column=c, sticky="w", padx=(0 if c == 0 else 16, 6), pady=3)
            widget.grid(row=r, column=c + 1, sticky="w", pady=3)

        self.v["tape_mm"] = tk.StringVar(value=f"{self.s.tape_mm:g}")
        cb = ttk.Combobox(opt, textvariable=self.v["tape_mm"], values=["6", "9", "12", "18", "24"], width=6, state="readonly")
        cb.bind("<<ComboboxSelected>>", self.tape_changed)
        row(0, 0, "Tape width (mm)", cb)
        self.v["print_height_mm"] = tk.StringVar(value=f"{self.s.print_height_mm:g}")
        row(0, 2, "Printable height (mm)", ttk.Spinbox(opt, textvariable=self.v["print_height_mm"], from_=3, to=24,
                                                       increment=0.5, width=6, command=self.redraw))
        self.v["layout"] = tk.StringVar(value=self.s.layout)
        lf = ttk.Frame(opt)
        ttk.Radiobutton(lf, text="Barcode + text beside", value="side", variable=self.v["layout"],
                        command=self.redraw).pack(side="left")
        ttk.Radiobutton(lf, text="Text under barcode", value="stacked", variable=self.v["layout"],
                        command=self.redraw).pack(side="left", padx=8)
        row(1, 0, "Layout", lf)
        self.v["module_mm"] = tk.StringVar(value=f"{self.s.module_mm:g}")
        row(1, 2, "Bar width (mm)", ttk.Combobox(opt, textvariable=self.v["module_mm"], width=6,
                                                values=["0.212", "0.254", "0.282", "0.353", "0.423"]))
        self.v["name_pt"] = tk.StringVar(value=f"{self.s.name_pt:g}")
        row(2, 0, "Name size (pt)", ttk.Spinbox(opt, textvariable=self.v["name_pt"], from_=5, to=24, increment=0.5,
                                                width=6, command=self.redraw))
        self.v["number_pt"] = tk.StringVar(value=f"{self.s.number_pt:g}")
        row(2, 2, "Number size (pt)", ttk.Spinbox(opt, textvariable=self.v["number_pt"], from_=5, to=24,
                                                  increment=0.5, width=6, command=self.redraw))
        self.v["max_text_mm"] = tk.StringVar(value=f"{self.s.max_text_mm:g}")
        row(3, 0, "Max text length (mm)", ttk.Spinbox(opt, textvariable=self.v["max_text_mm"], from_=10, to=150,
                                                      increment=5, width=6, command=self.redraw))
        self.v["margin_mm"] = tk.StringVar(value=f"{self.s.margin_mm:g}")
        row(3, 2, "End margins (mm)", ttk.Spinbox(opt, textvariable=self.v["margin_mm"], from_=0, to=30,
                                                  increment=0.5, width=6, command=self.redraw))
        chk = ttk.Frame(opt)
        for key, text in (("show_barcode", "Barcode"), ("show_name", "Item name"), ("show_number", "Asset number")):
            self.v[key] = tk.BooleanVar(value=getattr(self.s, key))
            ttk.Checkbutton(chk, text=text, variable=self.v[key], command=self.redraw).pack(side="left", padx=(0, 10))
        row(4, 0, "Show", chk)
        for key, var in self.v.items():
            if isinstance(var, tk.StringVar) and key not in ("layout",):
                var.trace_add("write", lambda *a: self.after_idle(self.redraw))
        ttk.Label(opt, text="0.282 mm = 2 dots on 180-dpi P-Touch printers (PT-D, PT-P700/P710/P750 series); "
                            "use 0.212 on 360-dpi models for shorter labels.",
                  foreground="#666", wraplength=600).grid(row=5, column=0, columnspan=4, sticky="w", pady=(4, 0))

        # printer: labels go straight to the driver with the tape size set, no print dialog
        pf = ttk.LabelFrame(root, text="Printer", padding=8)
        pf.pack(fill="x", pady=(0, 8))
        pf.columnconfigure(1, weight=1)
        prefs = db.get_meta("label_printer", {}) or {}
        self.printer = tk.StringVar()
        self.media = tk.StringVar()
        self.flip = tk.BooleanVar(value=bool(prefs.get("flip")))
        self.media_map: dict = {}
        self._saved_media = prefs.get("media")
        ttk.Label(pf, text="Printer").grid(row=0, column=0, sticky="w", padx=(0, 6), pady=3)
        self.pcb = ttk.Combobox(pf, textvariable=self.printer, state="readonly", width=40)
        self.pcb.grid(row=0, column=1, sticky="ew", pady=3)
        self.pcb.bind("<<ComboboxSelected>>", lambda e: self.load_media())
        ttk.Button(pf, text="↻", width=3, command=self.load_printers).grid(row=0, column=2, padx=(6, 0))
        ttk.Label(pf, text="Tape size (driver)").grid(row=1, column=0, sticky="w", padx=(0, 6), pady=3)
        self.mcb = ttk.Combobox(pf, textvariable=self.media, state="readonly", width=40)
        self.mcb.grid(row=1, column=1, sticky="ew", pady=3)
        ttk.Checkbutton(pf, text="Flip 180°", variable=self.flip).grid(row=1, column=2, padx=(6, 0))
        ttk.Button(pf, text="Driver details…", command=self.driver_details).grid(row=2, column=2, padx=(6, 0),
                                                                                  pady=(4, 0), sticky="e")
        self.pmsg = ttk.Label(pf, text="", foreground="#666", wraplength=620)
        self.pmsg.grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))

        b = ttk.Frame(root)
        b.pack(fill="x")
        ttk.Button(b, text="Close", command=self.close).pack(side="right")
        ttk.Button(b, text="Print", command=self.print_direct, default="active").pack(side="right", padx=6)
        ttk.Button(b, text="Save PDF…", command=self.save_pdf).pack(side="left")
        ttk.Button(b, text="Open PDF", command=self.open_pdf).pack(side="left", padx=6)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.redraw()
        self._saved_printer = prefs.get("printer")
        self.after(50, self.load_printers)

    def tape_changed(self, _e=None):
        try:
            t = int(float(self.v["tape_mm"].get()))
            self.v["print_height_mm"].set(f"{lab.TAPE_PRINT_HEIGHT.get(t, t * 0.7):g}")
        except ValueError:
            pass
        self._saved_media = None          # tape changed: match the driver's size again
        self.load_media()
        self.redraw()

    def settings(self) -> lab.LabelSettings:
        d = {}
        for k, var in self.v.items():
            d[k] = var.get()
        s = lab.LabelSettings.from_dict(d)
        s.module_mm = min(max(s.module_mm, 0.1), 1.0)
        s.print_height_mm = min(max(s.print_height_mm, 2.0), s.tape_mm)
        s.name_pt = min(max(s.name_pt, 4), 40)
        s.number_pt = min(max(s.number_pt, 4), 40)
        return s

    def step(self, d):
        self.idx = (self.idx + d) % len(self.items)
        self.redraw()

    def build(self, s, item):
        return lab.build_label(item[0], item[1], s)

    def redraw(self):
        try:
            s = self.settings()
            L = self.build(s, self.items[self.idx])
        except Exception as e:  # bad numbers mid-typing
            self.info.configure(text=f"⚠ {e}")
            return
        c = self.canvas
        c.delete("all")
        cw = max(c.winfo_width(), 600)
        scale = min((cw - 40) / L.width_mm, 110 / L.height_mm)
        ox = (cw - L.width_mm * scale) / 2
        oy = (150 - L.height_mm * scale) / 2
        c.create_rectangle(ox, oy, ox + L.width_mm * scale, oy + L.height_mm * scale, fill="white", outline="#888")
        top = (L.height_mm - s.print_height_mm) / 2
        c.create_rectangle(ox, oy + top * scale, ox + L.width_mm * scale, oy + (top + s.print_height_mm) * scale,
                           outline="#9cf", dash=(2, 3))
        for (x, y, w, h) in L.rects:
            c.create_rectangle(ox + x * scale, oy + y * scale, ox + (x + w) * scale, oy + (y + h) * scale,
                               fill="black", width=0)
        for (x, base, size, bold, txt) in L.texts:
            px = max(1, int(round(size * lab.MM_PER_PT * scale)))
            font = (PREVIEW_FONT, -px, "bold" if bold else "normal")
            # Always give an explicit colour: without one, Tk uses the system text colour,
            # which is white in macOS Dark Mode (and some Windows themes) and vanishes on the label.
            c.create_text(ox + x * scale, oy + base * scale, text=txt, anchor="sw", font=font, fill="black")
        self.info.configure(text=f"Label {self.idx + 1} of {len(self.items)} — "
                                 f"{L.width_mm:.1f} mm long × {L.height_mm:g} mm tape")

    # printer ----------------------------------------------------------------
    AUTO = "Automatic (match tape width)"

    def load_printers(self):
        names, default = printing.list_printers()
        self.pcb["values"] = names
        if not names:
            self.printer.set("")
            self.pmsg.configure(text="No printers found. Install the Brother P-Touch driver, or use Open PDF.")
            return
        want = self._saved_printer if self._saved_printer in names else None
        if not want:
            want = next((n for n in names if re.search(r"brother|p-?touch|\bpt-", n, re.I)), None) or default
        self.printer.set(want or names[0])
        self.load_media()

    def load_media(self):
        name = self.printer.get()
        self.media_map = {}
        self.mcb["values"] = [self.AUTO]
        self.media.set(self.AUTO)
        if not name:
            return
        try:
            info = printing.printer_info(name)
        except Exception as e:
            self.pmsg.configure(text=f"Could not read the driver's sizes: {e}")
            return
        self.media_map = {m.label: m.key for m in info.media}
        self.mcb["values"] = [self.AUTO] + list(self.media_map)
        tape = self.settings().tape_mm
        saved = next((lbl for lbl, k in self.media_map.items() if k == self._saved_media), None)
        if saved:
            self.media.set(saved)
        match = printing.pick_media(info.media, tape)
        if info.custom:
            note = f"The driver takes custom sizes: each label is sent as {tape:g} mm tape at its exact length."
        elif match:
            note = f"Automatic will use the driver's “{match.label}” size for {tape:g} mm tape."
        else:
            note = (f"⚠ The driver lists no size for {tape:g} mm tape. Is this the P-Touch printer? "
                    f"Choose the tape size by hand if it has a different name.")
        self.pmsg.configure(text=note)

    def driver_details(self):
        name = self.printer.get()
        if not name:
            return
        s = self.settings()
        L = self.build(s, self.items[self.idx])
        self.config(cursor="watch")
        self.update_idletasks()
        try:
            text = printing.diagnostics(name, s.tape_mm, L.width_mm, self.media_map.get(self.media.get()))
        except Exception as e:
            text = f"Could not read printer details: {e!r}"
        finally:
            self.config(cursor="")
        d = Dialog(self, "Printer driver details")
        t = tk.Text(d, width=100, height=24, wrap="none", font=(UI_FONT, 10))
        t.insert("1.0", text)
        t.configure(state="disabled")
        t.pack(fill="both", expand=True, padx=10, pady=10)
        b = ttk.Frame(d, padding=(10, 0, 10, 10))
        b.pack(fill="x")

        def copy():
            d.clipboard_clear()
            d.clipboard_append(text)
            msg.configure(text="Copied. Paste it into your message.")
        ttk.Button(b, text="Copy to clipboard", command=copy).pack(side="left")
        msg = ttk.Label(b, text="Nothing is printed by this window.", foreground="#666")
        msg.pack(side="left", padx=8)
        ttk.Button(b, text="Close", command=d.destroy).pack(side="right")
        d.show()

    def print_direct(self):
        name = self.printer.get()
        if not name:
            messagebox.showerror("Print", "Choose a printer first.", parent=self)
            return
        s = self.settings()
        self.db.set_meta("label_settings", s.to_dict())
        key = self.media_map.get(self.media.get())
        self.db.set_meta("label_printer", {"printer": name, "media": key, "flip": self.flip.get()})
        self.config(cursor="watch")
        self.update_idletasks()
        try:
            msg = printing.print_labels(name, key, [self.build(s, it) for it in self.items], s,
                                        flip=self.flip.get(), title=f"{len(self.items)} label(s)")
        except Exception as e:
            messagebox.showerror("Print", f"Printing failed:\n\n{e}", parent=self)
            return
        finally:
            self.config(cursor="")
        self.pmsg.configure(text="✓ " + msg)

    def make_pdf(self) -> bytes:
        s = self.settings()
        self.db.set_meta("label_settings", s.to_dict())
        return lab.labels_to_pdf([self.build(s, it) for it in self.items])

    def open_pdf(self):
        try:
            data = self.make_pdf()
        except Exception as e:
            messagebox.showerror("Label error", str(e), parent=self)
            return
        fd, path = tempfile.mkstemp(prefix="labels-", suffix=".pdf")
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        open_file(path)

    def save_pdf(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".pdf", filetypes=[("PDF", "*.pdf")],
                                            initialfile=f"{self.what}-labels.pdf")
        if not path:
            return
        try:
            with open(path, "wb") as f:
                f.write(self.make_pdf())
        except Exception as e:
            messagebox.showerror("Label error", str(e), parent=self)

    def close(self):
        try:
            self.db.set_meta("label_settings", self.settings().to_dict())
        except Exception:
            pass
        self.destroy()


# --------------------------------------------------------------- tabs

ASSET_LIST_COLS = [("ASSETBARCODE", "Asset #", 95), ("ASSETNAME", "Item name", 220), ("BRAND", "Brand", 100),
                   ("MODEL", "Model", 130), ("ASSETTYPE", "Type", 140), ("LOCATION", "Location", 120),
                   ("STATUS", "Status", 95), ("CONDITION", "Condition", 75), ("CUSTODIAN", "Checked out to", 150),
                   ("DUE", "Due", 80), ("FOLDER", "Folder", 130), ("SERIALNUMBER", "Serial", 110)]


class AssetsTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=8)
        self.app = app
        split = ttk.PanedWindow(self, orient="horizontal")
        split.pack(fill="both", expand=True)
        self.folders = FolderPane(split, app, "asset", lambda: self.refresh(keep_selection=False))
        main = ttk.Frame(split, padding=(8, 0, 0, 0))
        split.add(self.folders, weight=0)
        split.add(main, weight=1)
        bar = ttk.Frame(main)
        bar.pack(fill="x")
        ttk.Label(bar, text="Search").pack(side="left")
        self.q = tk.StringVar()
        self.search_entry = ttk.Entry(bar, textvariable=self.q, width=40)
        self.search_entry.pack(side="left", padx=(4, 10))
        ttk.Button(bar, text="Clear filters", command=self.clear_filters).pack(side="left")
        bar = ttk.Frame(main)
        bar.pack(fill="x", pady=(6, 0))
        self.filters = {}
        for key, label in (("type", "Type"), ("location", "Location"), ("status", "Status")):
            ttk.Label(bar, text=label).pack(side="left")
            v = tk.StringVar(value="All")
            cb = ttk.Combobox(bar, textvariable=v, width=16, state="readonly")
            cb.pack(side="left", padx=(4, 10))
            cb.bind("<<ComboboxSelected>>", lambda e: self.refresh())
            self.filters[key] = (v, cb)
        ttk.Label(bar, text="Custody").pack(side="left")
        self.custody = tk.StringVar(value="All")
        cb = ttk.Combobox(bar, textvariable=self.custody, width=12, state="readonly",
                          values=["All", "Available", "Checked out", "Overdue"])
        cb.pack(side="left", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        self._after = None
        self.q.trace_add("write", lambda *a: self._debounce())

        frame, self.tree = scrolled(main, lambda m: SortableTree(
            m, [c for c, _, _ in ASSET_LIST_COLS], [h for _, h, _ in ASSET_LIST_COLS],
            [w for _, _, w in ASSET_LIST_COLS], selectmode="extended"))
        frame.pack(fill="both", expand=True, pady=8)
        self.tree.tag_configure("out", foreground="#1a55b0")
        self.tree.tag_configure("overdue", foreground="#c0262d")
        self.tree.bind("<Double-1>", lambda e: self.edit())
        self.tree.bind("<Return>", lambda e: self.edit())
        self.tree.bind("<Delete>", lambda e: self.delete())
        self.tree.bind("<BackSpace>", lambda e: self.delete() if IS_MAC else None)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.update_count())
        self.tree.bind("<Button-2>" if IS_MAC else "<Button-3>", self.popup)
        if IS_MAC:
            self.tree.bind("<Control-Button-1>", self.popup)
        enable_item_drag(self.tree, self.folders)

        btns = ttk.Frame(main)
        btns.pack(fill="x")
        for text, cmd in (("New…", self.new), ("Edit…", self.edit), ("Delete", self.delete),
                          ("Move to folder…", self.move_to_folder),
                          ("Print labels…", self.print_labels), ("Check out…", self.check_out),
                          ("Check in", self.check_in)):
            ttk.Button(btns, text=text, command=cmd).pack(side="left", padx=(0, 6))
        self.count = ttk.Label(btns, text="")
        self.count.pack(side="right")

        self.menu = tk.Menu(self, tearoff=0)
        for text, cmd in (("Edit…", self.edit), ("Duplicate…", self.duplicate), ("Print labels…", self.print_labels),
                          ("Check out…", self.check_out), ("Check in", self.check_in), (None, None),
                          ("Move to folder…", self.move_to_folder), ("Remove from folder", self.unfile),
                          ("Bulk edit…", self.bulk_edit), ("Delete", self.delete)):
            if text is None:
                self.menu.add_separator()
            else:
                self.menu.add_command(label=text, command=cmd)

    def popup(self, e):
        row = self.tree.identify_row(e.y)
        if row and row not in self.tree.selection():
            self.tree.selection_set(row)
        self.menu.tk_popup(e.x_root, e.y_root)

    def _debounce(self):
        if self._after:
            self.after_cancel(self._after)
        self._after = self.after(200, self.refresh)

    def clear_filters(self):
        self.q.set("")
        for v, _ in self.filters.values():
            v.set("All")
        self.custody.set("All")
        self.refresh()

    def load_filters(self):
        for key, (v, cb) in self.filters.items():
            cb["values"] = ["All"] + self.app.db.lookup_names(key)
            if v.get() not in cb["values"]:
                v.set("All")

    def current_rows(self) -> list[dict]:
        f = {k: (v.get() if v.get() != "All" else "") for k, (v, _) in self.filters.items()}
        c = self.custody.get()
        return self.app.db.search_assets(self.q.get(), f["type"], f["location"], f["status"],
                                         "" if c == "All" else c, folder=self.folders.selected())

    def refresh(self, keep_selection=True):
        self._after = None
        sel = set(self.tree.selection()) if keep_selection else set()
        self.tree.delete(*self.tree.get_children())
        self.rows = self.current_rows()
        where = self.app.db.folder_map("asset")
        for r in self.rows:
            vals = []
            for c, _, _ in ASSET_LIST_COLS:
                if c == "FOLDER":
                    vals.append(where.get(r["ASSETID"], ""))
                elif c == "DUE":
                    vals.append(short_date(r["DUEDATE"]) if is_true(r["ISCHECKEDOUT"]) else "")
                elif c == "CUSTODIAN":
                    vals.append(r["CUSTODIAN"] if is_true(r["ISCHECKEDOUT"]) else "")
                else:
                    vals.append(r.get(c, ""))
            tag = ("overdue",) if is_overdue(r) else (("out",) if is_true(r["ISCHECKEDOUT"]) else ())
            iid = str(r["ASSETID"])
            self.tree.insert("", "end", iid=iid, values=vals, tags=tag)
        keep = [i for i in sel if self.tree.exists(i)]
        if keep:
            self.tree.selection_set(keep)
        self.tree.resort()
        self.update_count()

    def update_count(self):
        n = len(self.tree.selection())
        total = self.app.db.asset_count()
        shown = len(self.tree.get_children())
        self.count.configure(text=f"{shown} shown of {total}" + (f" · {n} selected" if n else ""))

    def selected_ids(self, need=True) -> list[int]:
        ids = [int(i) for i in self.tree.selection()]
        if need and not ids:
            messagebox.showinfo(APP_NAME, "Select one or more assets first.", parent=self)
        return ids

    def select(self, ids):
        ids = [str(i) for i in ids if self.tree.exists(str(i))]
        if ids:
            self.tree.selection_set(ids)
            self.tree.see(ids[0])

    def new(self):
        aid = AssetDialog(self, self.app.db, None, folder_id=self.folders.selected_folder_id()).show()
        if aid:
            self.app.refresh_all()
            self.select([aid])

    def edit(self):
        ids = self.selected_ids()
        if not ids:
            return
        aid = AssetDialog(self, self.app.db, self.app.db.get_asset(ids[0])).show()
        if aid:
            self.app.refresh_all()

    def duplicate(self):
        ids = self.selected_ids()
        if not ids:
            return
        aid = AssetDialog(self, self.app.db, self.app.db.get_asset(ids[0]), copy=True).show()
        if aid:
            self.app.refresh_all()
            self.select([aid])

    def delete(self):
        ids = self.selected_ids()
        if not ids:
            return
        if not messagebox.askyesno("Delete assets", f"Permanently delete {len(ids)} asset(s) and their checkout "
                                   f"history?", parent=self, icon="warning"):
            return
        self.app.db.delete_assets(ids)
        self.app.refresh_all()

    def move_to_folder(self):
        ids = self.selected_ids()
        if not ids:
            return
        res = FolderPicker(self, self.app.db, "asset", len(ids), "asset(s)",
                           self.app.db.folder_of("asset", ids[0])).show()
        if res:
            self.folders.file_items(ids, res["folder"])

    def unfile(self):
        ids = self.selected_ids()
        if ids:
            self.folders.file_items(ids, None)

    def bulk_edit(self):
        ids = self.selected_ids()
        if ids:
            if BulkEditDialog(self, self.app.db, ids).show():
                self.app.refresh_all()

    def print_labels(self):
        ids = self.selected_ids()
        if not ids:
            return
        items = []
        for i in ids:
            a = self.app.db.get_asset(i)
            items.append((a["ASSETBARCODE"], a["ASSETNAME"]))
        items.sort()
        LabelDialog(self, self.app.db, items).show()

    def check_out(self):
        ids = self.selected_ids()
        if not ids:
            return
        out = [self.app.db.get_asset(i) for i in ids]
        busy = [a for a in out if is_true(a["ISCHECKEDOUT"])]
        if busy:
            messagebox.showwarning(APP_NAME, "Already checked out:\n" + "\n".join(
                f"{a['ASSETBARCODE']}  {a['ASSETNAME']} → {a['CUSTODIAN']}" for a in busy[:15]) +
                "\n\nCheck them in first.", parent=self)
            return
        res = CheckoutDialog(self, self.app.db, len(ids)).show()
        if not res:
            return
        person, due, notes = res
        try:
            for i in ids:
                self.app.db.check_out(i, person["PERSONNEL_ID"], due, notes, commit=False)
            self.app.db.conn.commit()
        except ValueError as e:
            self.app.db.conn.rollback()
            messagebox.showerror("Check out", str(e), parent=self)
            return
        self.app.status(f"Checked out {len(ids)} item(s) to {person_display(person['FIRSTNAME'], person['LASTNAME'])}")
        self.app.refresh_all()

    def check_in(self):
        ids = self.selected_ids()
        if not ids:
            return
        n = 0
        for i in ids:
            a = self.app.db.get_asset(i)
            if is_true(a["ISCHECKEDOUT"]):
                self.app.db.check_in(i, commit=False)
                n += 1
        self.app.db.conn.commit()
        self.app.status(f"Checked in {n} item(s)" + (f"; {len(ids) - n} were not checked out" if n < len(ids) else ""))
        self.app.refresh_all()


class CheckoutDialog(Dialog):
    def __init__(self, master, db, count):
        super().__init__(master, f"Check out {count} item(s)")
        self.db = db
        self.person = None
        f = ttk.Frame(self, padding=12)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="Person").grid(row=0, column=0, sticky="w", pady=4)
        self.pl = ttk.Label(f, text="(none)", width=36, relief="sunken", padding=3)
        self.pl.grid(row=0, column=1, sticky="ew", pady=4)
        ttk.Button(f, text="Choose…", command=self.pick).grid(row=0, column=2, padx=(6, 0))
        ttk.Label(f, text="Due date").grid(row=1, column=0, sticky="w", pady=4)
        self.due = tk.StringVar()
        ttk.Entry(f, textvariable=self.due).grid(row=1, column=1, sticky="ew", pady=4)
        ttk.Label(f, text="M/D/YYYY, +7 for a week, or blank", foreground="#666").grid(row=1, column=2, padx=(6, 0))
        ttk.Label(f, text="Notes").grid(row=2, column=0, sticky="w", pady=4)
        self.notes = tk.StringVar()
        ttk.Entry(f, textvariable=self.notes).grid(row=2, column=1, columnspan=2, sticky="ew", pady=4)
        b = ttk.Frame(self, padding=(12, 0, 12, 12))
        b.pack(fill="x")
        ttk.Button(b, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(b, text="Check out", command=self.ok, default="active").pack(side="right", padx=6)
        self.after(50, self.pick)

    def pick(self):
        p = PersonPicker(self, self.db).show()
        if p:
            self.person = p
            self.pl.configure(text=f"{person_display(p['FIRSTNAME'], p['LASTNAME'])}  [{p['PERSONNELBARCODE']}]")

    def ok(self):
        if not self.person:
            messagebox.showerror("Check out", "Choose a person.", parent=self)
            return
        if self.due.get().strip() and not dbm.parse_date(self.due.get()):
            messagebox.showerror("Check out", "Could not read the due date. Use M/D/YYYY.", parent=self)
            return
        self.result = (self.person, self.due.get().strip(), self.notes.get().strip())
        self.destroy()


class BulkEditDialog(Dialog):
    EDITABLE = ["LOCATION", "STATUS", "CONDITION", "ASSETTYPE", "BRAND", "MANUFACTURER", "MODEL", "VENDOR",
                "NOTES", "INCLUDEINAUDIT", "DATEAUDITED", "LASTAUDITDATE", "NEXTSERVICEDUEDATE"]

    def __init__(self, master, db, ids):
        super().__init__(master, f"Bulk edit {len(ids)} asset(s)")
        self.db, self.ids = db, ids
        f = ttk.Frame(self, padding=12)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="Field").grid(row=0, column=0, sticky="w", pady=4)
        self.field = tk.StringVar(value="LOCATION")
        cb = ttk.Combobox(f, textvariable=self.field, values=self.EDITABLE, state="readonly", width=28)
        cb.grid(row=0, column=1, sticky="ew", pady=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self.update_values())
        ttk.Label(f, text="New value").grid(row=1, column=0, sticky="w", pady=4)
        self.value = tk.StringVar()
        self.vcb = ttk.Combobox(f, textvariable=self.value, width=28)
        self.vcb.grid(row=1, column=1, sticky="ew", pady=4)
        b = ttk.Frame(self, padding=(12, 0, 12, 12))
        b.pack(fill="x")
        ttk.Button(b, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(b, text="Apply", command=self.ok, default="active").pack(side="right", padx=6)
        self.update_values()

    def update_values(self):
        kind = dbm.LOOKUP_BY_NAME_COL.get(self.field.get())
        if kind:
            self.vcb["values"] = [""] + self.db.lookup_names(kind)
        elif self.field.get() == "INCLUDEINAUDIT":
            self.vcb["values"] = ["true", "false"]
        else:
            self.vcb["values"] = []

    def ok(self):
        val = self.value.get().strip()
        if not messagebox.askyesno("Bulk edit", f"Set {self.field.get()} to “{val}” on {len(self.ids)} asset(s)?",
                                   parent=self):
            return
        try:
            self.db.bulk_update(self.ids, self.field.get(), val)
        except ValueError as e:
            messagebox.showerror("Bulk edit", str(e), parent=self)
            return
        self.result = True
        self.destroy()


class PeopleTab(ttk.Frame):
    COLS = [("PERSONNEL_ID", "ID", 60), ("NAME", "Name", 200), ("PERSONNELBARCODE", "Barcode", 110),
            ("EMAIL", "Email", 180), ("PHONE", "Phone", 110), ("DEPARTMENT", "Department", 120),
            ("FOLDER", "Folder", 130), ("ITEMS_OUT", "Items out", 75)]

    def __init__(self, master, app):
        super().__init__(master, padding=8)
        self.app = app
        split = ttk.PanedWindow(self, orient="horizontal")
        split.pack(fill="both", expand=True)
        self.folders = FolderPane(split, app, "person", self.refresh)
        main = ttk.Frame(split, padding=(8, 0, 0, 0))
        split.add(self.folders, weight=0)
        split.add(main, weight=1)
        bar = ttk.Frame(main)
        bar.pack(fill="x")
        ttk.Label(bar, text="Search").pack(side="left")
        self.q = tk.StringVar()
        self.q.trace_add("write", lambda *a: self.refresh())
        ttk.Entry(bar, textvariable=self.q, width=30).pack(side="left", padx=4)
        pw = ttk.PanedWindow(main, orient="vertical")
        pw.pack(fill="both", expand=True, pady=8)
        frame, self.tree = scrolled(pw, lambda m: SortableTree(
            m, [c for c, _, _ in self.COLS], [h for _, h, _ in self.COLS], [w for _, _, w in self.COLS],
            selectmode="extended"))
        pw.add(frame, weight=3)
        self.tree.bind("<Double-1>", lambda e: self.edit())
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.show_items())
        enable_item_drag(self.tree, self.folders)
        self.pmenu = tk.Menu(self, tearoff=0)
        for text, cmd in (("Edit…", self.edit), ("Move to folder…", self.move_to_folder),
                          ("Remove from folder", self.unfile), ("Print ID labels…", self.print_labels),
                          (None, None), ("Delete", self.delete)):
            if text is None:
                self.pmenu.add_separator()
            else:
                self.pmenu.add_command(label=text, command=cmd)
        self.tree.bind("<Button-2>" if IS_MAC else "<Button-3>", self.popup)
        if IS_MAC:
            self.tree.bind("<Control-Button-1>", self.popup)
        lower = ttk.LabelFrame(pw, text="Items checked out to selected person", padding=4)
        pw.add(lower, weight=2)
        f2, self.items = scrolled(lower, lambda m: SortableTree(
            m, ["ASSETBARCODE", "ASSETNAME", "CHECKOUTDATE", "DUE"], ["Asset #", "Item", "Checked out", "Due"],
            [100, 260, 160, 100], selectmode="extended"))
        f2.pack(fill="both", expand=True)
        self.items.tag_configure("overdue", foreground="#c0262d")
        ttk.Button(lower, text="Check in selected items", command=self.check_in_items).pack(anchor="w", pady=(4, 0))
        btns = ttk.Frame(main)
        btns.pack(fill="x")
        for text, cmd in (("New…", self.new), ("Edit…", self.edit), ("Delete", self.delete),
                          ("Move to folder…", self.move_to_folder), ("Print ID labels…", self.print_labels)):
            ttk.Button(btns, text=text, command=cmd).pack(side="left", padx=(0, 6))

    def refresh(self):
        sel = set(self.tree.selection())
        self.tree.delete(*self.tree.get_children())
        q = self.q.get().lower().strip()
        where = self.app.db.folder_map("person")
        for p in self.app.db.all_people(self.folders.selected()):
            name = person_display(p["FIRSTNAME"], p["LASTNAME"])
            if q and q not in f"{name} {p['PERSONNELBARCODE']} {p['EMAIL']} {p['DEPARTMENT']}".lower():
                continue
            vals = [p["PERSONNEL_ID"], name, p["PERSONNELBARCODE"], p["EMAIL"], p["PHONE"], p["DEPARTMENT"],
                    where.get(p["PERSONNEL_ID"], ""), p["ITEMS_OUT"]]
            self.tree.insert("", "end", iid=str(p["PERSONNEL_ID"]), values=vals)
        keep = [i for i in sel if self.tree.exists(i)]
        if keep:
            self.tree.selection_set(keep)
        self.tree.resort()
        self.show_items()

    def show_items(self):
        self.items.delete(*self.items.get_children())
        sel = self.tree.selection()
        if len(sel) != 1:
            return
        for a in self.app.db.assets_held_by(sel[0]):
            self.items.insert("", "end", iid=str(a["ASSETID"]),
                              values=[a["ASSETBARCODE"], a["ASSETNAME"], a["CHECKOUTDATE"], short_date(a["DUEDATE"])],
                              tags=("overdue",) if is_overdue(a) else ())

    def check_in_items(self):
        ids = self.items.selection() or self.items.get_children()
        if not ids:
            return
        if not self.items.selection() and not messagebox.askyesno(
                "Check in", f"Check in all {len(ids)} item(s) held by this person?", parent=self):
            return
        for i in ids:
            self.app.db.check_in(int(i), commit=False)
        self.app.db.conn.commit()
        self.app.status(f"Checked in {len(ids)} item(s)")
        self.app.refresh_all()

    def sel(self):
        s = self.tree.selection()
        if not s:
            messagebox.showinfo(APP_NAME, "Select a person first.", parent=self)
        return s

    def popup(self, e):
        row = self.tree.identify_row(e.y)
        if row and row not in self.tree.selection():
            self.tree.selection_set(row)
        self.pmenu.tk_popup(e.x_root, e.y_root)

    def move_to_folder(self):
        s = self.sel()
        if not s:
            return
        ids = [int(i) for i in s]
        res = FolderPicker(self, self.app.db, "person", len(ids), "person/people",
                           self.app.db.folder_of("person", ids[0])).show()
        if res:
            self.folders.file_items(ids, res["folder"])

    def unfile(self):
        s = self.sel()
        if s:
            self.folders.file_items([int(i) for i in s], None)

    def new(self):
        if PersonDialog(self, self.app.db, None, folder_id=self.folders.selected_folder_id()).show():
            self.app.refresh_all()

    def edit(self):
        s = self.sel()
        if s and PersonDialog(self, self.app.db, self.app.db.get_person(int(s[0]))).show():
            self.app.refresh_all()

    def delete(self):
        s = self.sel()
        if not s or not messagebox.askyesno("Delete", f"Delete {len(s)} person(s)?", parent=self, icon="warning"):
            return
        try:
            for i in s:
                self.app.db.delete_person(int(i))
        except ValueError as e:
            messagebox.showerror("Delete", str(e), parent=self)
        self.app.refresh_all()

    def print_labels(self):
        s = self.sel()
        if not s:
            return
        items = []
        for i in s:
            p = self.app.db.get_person(int(i))
            items.append((p["PERSONNELBARCODE"], person_display(p["FIRSTNAME"], p["LASTNAME"])))
        LabelDialog(self, self.app.db, items, what="person").show()


class StationTab(ttk.Frame):
    """Fast scan-based check out / check in (works with USB barcode scanners)."""

    def __init__(self, master, app):
        super().__init__(master, padding=8)
        self.app = app
        self.person = None
        self.cart: list[dict] = []
        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        out = ttk.LabelFrame(self, text="Check out", padding=10)
        out.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        out.columnconfigure(1, weight=1)
        ttk.Label(out, text="1. Person (scan badge or type name)").grid(row=0, column=0, columnspan=3, sticky="w")
        self.pq = tk.StringVar()
        pe = ttk.Entry(out, textvariable=self.pq)
        pe.grid(row=1, column=0, columnspan=2, sticky="ew", pady=4)
        pe.bind("<Return>", lambda e: self.set_person())
        ttk.Button(out, text="Find…", command=self.pick_person).grid(row=1, column=2, padx=(6, 0))
        self.plabel = ttk.Label(out, text="No person selected", font=(UI_FONT, 11, "bold"))
        self.plabel.grid(row=2, column=0, columnspan=3, sticky="w", pady=(0, 8))
        ttk.Label(out, text="Due date").grid(row=3, column=0, sticky="w")
        self.due = tk.StringVar()
        ttk.Entry(out, textvariable=self.due, width=14).grid(row=3, column=1, sticky="w", pady=4)
        ttk.Label(out, text="Notes").grid(row=4, column=0, sticky="w")
        self.notes = tk.StringVar()
        ttk.Entry(out, textvariable=self.notes).grid(row=4, column=1, columnspan=2, sticky="ew", pady=4)
        ttk.Label(out, text="2. Scan or type asset numbers (Enter after each)").grid(row=5, column=0, columnspan=3,
                                                                                    sticky="w", pady=(8, 0))
        self.aq = tk.StringVar()
        self.aentry = ttk.Entry(out, textvariable=self.aq)
        self.aentry.grid(row=6, column=0, columnspan=3, sticky="ew", pady=4)
        self.aentry.bind("<Return>", lambda e: self.add_to_cart())
        f, self.cartv = scrolled(out, lambda m: ttk.Treeview(m, columns=("a", "n"), show="headings", height=10))
        self.cartv.heading("a", text="Asset #")
        self.cartv.heading("n", text="Item")
        self.cartv.column("a", width=100, stretch=False)
        f.grid(row=7, column=0, columnspan=3, sticky="nsew")
        out.rowconfigure(7, weight=1)
        self.cartv.bind("<Delete>", lambda e: self.remove())
        b = ttk.Frame(out)
        b.grid(row=8, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        ttk.Button(b, text="Remove", command=self.remove).pack(side="left")
        ttk.Button(b, text="Clear", command=self.clear).pack(side="left", padx=6)
        self.go = ttk.Button(b, text="3. Check out", command=self.checkout)
        self.go.pack(side="right")
        self.msg_out = ttk.Label(out, text="", foreground="#c0262d")
        self.msg_out.grid(row=9, column=0, columnspan=3, sticky="w")

        inn = ttk.LabelFrame(self, text="Check in", padding=10)
        inn.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        inn.columnconfigure(0, weight=1)
        ttk.Label(inn, text="Scan or type asset numbers (each is checked in on Enter)").grid(row=0, column=0, sticky="w")
        self.iq = tk.StringVar()
        self.ientry = ttk.Entry(inn, textvariable=self.iq)
        self.ientry.grid(row=1, column=0, sticky="ew", pady=4)
        self.ientry.bind("<Return>", lambda e: self.checkin())
        ttk.Label(inn, text="Return notes (optional)").grid(row=2, column=0, sticky="w")
        self.inotes = tk.StringVar()
        ttk.Entry(inn, textvariable=self.inotes).grid(row=3, column=0, sticky="ew", pady=4)
        f, self.log = scrolled(inn, lambda m: ttk.Treeview(m, columns=("t", "a", "n", "p"), show="headings", height=10))
        for c, h, w in (("t", "Time", 70), ("a", "Asset #", 100), ("n", "Item", 180), ("p", "Was with", 140)):
            self.log.heading(c, text=h)
            self.log.column(c, width=w)
        f.grid(row=4, column=0, sticky="nsew", pady=(6, 0))
        inn.rowconfigure(4, weight=1)
        self.msg_in = ttk.Label(inn, text="", foreground="#c0262d")
        self.msg_in.grid(row=5, column=0, sticky="w")

    def set_person(self, p=None):
        p = p or self.app.db.find_person(self.pq.get())
        if not p:
            self.pick_person(self.pq.get())
            return
        self.person = p
        self.plabel.configure(text=f"→ {person_display(p['FIRSTNAME'], p['LASTNAME'])}  [{p['PERSONNELBARCODE']}]")
        self.pq.set("")
        self.aentry.focus_set()

    def pick_person(self, initial=""):
        d = PersonPicker(self, self.app.db)
        d.q.set(initial or "")
        p = d.show()
        if p:
            self.set_person(p)

    def add_to_cart(self):
        code = self.aq.get().strip()
        self.aq.set("")
        self.msg_out.configure(text="")
        if not code:
            return
        a = self.app.db.find_asset_by_barcode(code)
        if not a:
            self.msg_out.configure(text=f"✗ No asset with number {code}")
            self.bell()
            return
        if is_true(a["ISCHECKEDOUT"]):
            self.msg_out.configure(text=f"✗ {a['ASSETBARCODE']} is already out with {a['CUSTODIAN']}")
            self.bell()
            return
        if any(c["ASSETID"] == a["ASSETID"] for c in self.cart):
            self.msg_out.configure(text=f"{a['ASSETBARCODE']} is already in the list")
            return
        self.cart.append(a)
        self.cartv.insert("", "end", iid=str(a["ASSETID"]), values=(a["ASSETBARCODE"], a["ASSETNAME"]))
        self.go.configure(text=f"3. Check out {len(self.cart)} item(s)")

    def remove(self):
        for i in self.cartv.selection():
            self.cart = [c for c in self.cart if str(c["ASSETID"]) != i]
            self.cartv.delete(i)
        self.go.configure(text=f"3. Check out {len(self.cart)} item(s)" if self.cart else "3. Check out")

    def clear(self):
        self.cart = []
        self.cartv.delete(*self.cartv.get_children())
        self.go.configure(text="3. Check out")

    def checkout(self):
        if not self.person:
            self.msg_out.configure(text="✗ Choose a person first")
            return
        if not self.cart:
            self.msg_out.configure(text="✗ Scan at least one asset")
            return
        if self.due.get().strip() and not dbm.parse_date(self.due.get()):
            self.msg_out.configure(text="✗ Could not read the due date (use M/D/YYYY or +7)")
            return
        try:
            for a in self.cart:
                self.app.db.check_out(a["ASSETID"], self.person["PERSONNEL_ID"], self.due.get(), self.notes.get(),
                                      commit=False)
            self.app.db.conn.commit()
        except ValueError as e:
            self.app.db.conn.rollback()
            self.msg_out.configure(text=f"✗ {e}")
            return
        name = person_display(self.person["FIRSTNAME"], self.person["LASTNAME"])
        self.app.status(f"Checked out {len(self.cart)} item(s) to {name}")
        self.msg_out.configure(text=f"✓ {len(self.cart)} item(s) checked out to {name}", foreground="#1d7a33")
        self.after(4000, lambda: self.msg_out.configure(text="", foreground="#c0262d"))
        self.clear()
        self.notes.set("")
        self.app.refresh_all()

    def checkin(self):
        code = self.iq.get().strip()
        self.iq.set("")
        if not code:
            return
        a = self.app.db.find_asset_by_barcode(code)
        if not a:
            self.msg_in.configure(text=f"✗ No asset with number {code}", foreground="#c0262d")
            self.bell()
            return
        if not is_true(a["ISCHECKEDOUT"]):
            self.msg_in.configure(text=f"✗ {a['ASSETBARCODE']} was not checked out", foreground="#c0262d")
            self.bell()
            return
        self.app.db.check_in(a["ASSETID"], self.inotes.get().strip())
        self.log.insert("", 0, values=(datetime.now().strftime("%H:%M:%S"), a["ASSETBARCODE"], a["ASSETNAME"],
                                       a["CUSTODIAN"]))
        self.msg_in.configure(text=f"✓ {a['ASSETBARCODE']} checked in", foreground="#1d7a33")
        self.app.refresh_all()


class HistoryTab(ttk.Frame):
    COLS = [("ASSETBARCODE", "Asset #", 95), ("ASSETNAME", "Item", 200), ("CUSTODIAN", "Person", 160),
            ("CHECKOUTDATE", "Checked out", 150), ("DUEDATE", "Due", 90), ("CHECKINDATE", "Returned", 150),
            ("NOTES", "Notes", 220)]

    def __init__(self, master, app):
        super().__init__(master, padding=8)
        self.app = app
        bar = ttk.Frame(self)
        bar.pack(fill="x")
        ttk.Label(bar, text="Search").pack(side="left")
        self.q = tk.StringVar()
        self.q.trace_add("write", lambda *a: self.refresh())
        ttk.Entry(bar, textvariable=self.q, width=30).pack(side="left", padx=4)
        self.open_only = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="Only items still out", variable=self.open_only,
                        command=self.refresh).pack(side="left", padx=10)
        ttk.Button(bar, text="Export history CSV…", command=app.export_history).pack(side="right")
        frame, self.tree = scrolled(self, lambda m: SortableTree(
            m, [c for c, _, _ in self.COLS], [h for _, h, _ in self.COLS], [w for _, _, w in self.COLS]))
        frame.pack(fill="both", expand=True, pady=8)
        self.tree.tag_configure("open", foreground="#1a55b0")

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for h in self.app.db.history(self.open_only.get(), self.q.get()):
            vals = [h.get(c) or "" for c, _, _ in self.COLS]
            vals[4] = short_date(vals[4])
            self.tree.insert("", "end", values=vals, tags=("open",) if not h["CHECKINDATE"] else ())
        self.tree.resort()


class ListsDialog(Dialog):
    """Rename or remove asset types, locations, statuses, conditions, vendors."""

    def __init__(self, master, db):
        super().__init__(master, "Edit lists")
        self.db = db
        f = ttk.Frame(self, padding=10)
        f.pack(fill="both", expand=True)
        self.kind = tk.StringVar(value="type")
        kinds = ttk.Frame(f)
        kinds.pack(fill="x")
        for k, t in (("type", "Asset types"), ("location", "Locations"), ("status", "Statuses"),
                     ("condition", "Conditions"), ("vendor", "Vendors")):
            ttk.Radiobutton(kinds, text=t, value=k, variable=self.kind, command=self.refresh).pack(side="left", padx=4)
        self.lb = tk.Listbox(f, height=16, width=44)
        self.lb.pack(fill="both", expand=True, pady=8)
        b = ttk.Frame(f)
        b.pack(fill="x")
        ttk.Button(b, text="Add…", command=self.add).pack(side="left")
        ttk.Button(b, text="Rename…", command=self.rename).pack(side="left", padx=6)
        ttk.Button(b, text="Delete", command=self.delete).pack(side="left")
        ttk.Button(b, text="Close", command=self.destroy).pack(side="right")
        self.refresh()

    def refresh(self):
        self.lb.delete(0, "end")
        for n in self.db.lookup_names(self.kind.get()):
            self.lb.insert("end", n)

    def current(self):
        s = self.lb.curselection()
        return self.lb.get(s[0]) if s else None

    def add(self):
        n = simpledialog.askstring("Add", "New name:", parent=self)
        if n and n.strip():
            self.db.lookup_id(self.kind.get(), n)
            self.db.conn.commit()
            self.refresh()
            self.result = True

    def rename(self):
        old = self.current()
        if not old:
            return
        new = simpledialog.askstring("Rename", f"Rename “{old}” to:", initialvalue=old, parent=self)
        if new and new != old:
            try:
                self.db.rename_lookup(self.kind.get(), old, new)
            except ValueError as e:
                messagebox.showerror("Rename", str(e), parent=self)
            self.refresh()
            self.result = True

    def delete(self):
        n = self.current()
        if not n:
            return
        try:
            self.db.delete_lookup(self.kind.get(), n)
        except ValueError as e:
            messagebox.showerror("Delete", str(e), parent=self)
        self.refresh()
        self.result = True


# --------------------------------------------------------------- main window

class App(tk.Tk):
    def __init__(self, db_path: str | None = None, minimized: bool = False):
        fonts.register()                                # before Tk starts, so it sees the bundled Lexend
        super().__init__(className="AudioInventory")   # Linux desktops match this to the menu entry
        self.title(APP_NAME)
        self._set_icon()
        self.geometry("1280x780")
        self.minsize(900, 560)
        style = ttk.Style(self)
        if IS_WIN and "vista" in style.theme_names():
            style.theme_use("vista")
        elif not IS_MAC and "clam" in style.theme_names():
            style.theme_use("clam")
        apply_ui_font(self)
        line = tkfont.nametofont("TkDefaultFont", self).metrics("linespace")
        style.configure("Treeview", rowheight=max(22, line + 6))
        self.cfg = load_config()
        path = db_path or self.cfg.get("db_path") or os.path.join(app_data_dir(), "inventory.db")
        try:
            self.db = InventoryDB(path)
        except Exception as e:
            messagebox.showerror(APP_NAME, f"Could not open database:\n{path}\n\n{e}\n\nUsing the default database.")
            path = os.path.join(app_data_dir(), "inventory.db")
            self.db = InventoryDB(path)
        self.cfg["db_path"] = path
        save_config(self.cfg)
        self._build_menu()
        footer = ttk.Label(self, text=FOOTER, anchor="center", foreground="#666", padding=(8, 2, 8, 4),
                           font=(UI_FONT, 9))
        footer.pack(fill="x", side="bottom")
        ttk.Separator(self, orient="horizontal").pack(fill="x", side="bottom")
        sb = ttk.Frame(self)
        sb.pack(fill="x", side="bottom")
        self.webstatus = ttk.Label(sb, text="", anchor="e", padding=(8, 2), foreground="#1a55b0", cursor="hand2")
        self.webstatus.pack(side="right")
        self.webstatus.bind("<Button-1>", lambda e: self.web_settings())
        self.statusbar = ttk.Label(sb, text="", anchor="w", padding=(8, 2))
        self.statusbar.pack(side="left", fill="x", expand=True)
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True)
        self.assets = AssetsTab(self.nb, self)
        self.station = StationTab(self.nb, self)
        self.people = PeopleTab(self.nb, self)
        self.history = HistoryTab(self.nb, self)
        self.nb.add(self.assets, text="  Assets  ")
        self.nb.add(self.station, text="  Check out / in  ")
        self.nb.add(self.people, text="  People  ")
        self.nb.add(self.history, text="  History  ")
        self.refresh_all()
        self.status(f"Database: {self.db.path}")
        self.bind_all(f"<{MOD}-f>", lambda e: (self.nb.select(0), self.assets.search_entry.focus_set()))
        self.bind_all(f"<{MOD}-n>", lambda e: self.assets.new())
        self.bind_all(f"<{MOD}-p>", lambda e: self.assets.print_labels())
        self.protocol("WM_DELETE_WINDOW", self.quit_app)
        self.web = None
        self._dv = self.db.data_version()
        self.after(2000, self._poll_changes)
        if self.cfg.get("web_autostart"):
            self.after(300, lambda: self.start_web(quiet=True))
        self.after(1500, self._startup_updates)
        if minimized:
            self.iconify()                      # started at log-in: wait in the taskbar / Dock
        try:
            autostart.refresh()                 # keep a log-in entry pointing at this copy of the app
        except Exception:                       # noqa: BLE001
            pass

    def _set_icon(self):
        from . import appicon
        try:
            self._icons = [tk.PhotoImage(data=getattr(appicon, n)) for n in ("ICON_256", "ICON_64", "ICON_32", "ICON_16")]
            self.iconphoto(True, *self._icons)          # True: dialogs get it too
        except tk.TclError:
            pass                                        # very old Tk without PNG support: keep the default

    # web server ------------------------------------------------------------
    def _poll_changes(self):
        """Refresh when the web server (or anything else) changed the database."""
        try:
            v = self.db.data_version()
            if v != self._dv:
                self._dv = v
                self.refresh_all()
        except Exception:
            pass
        self.after(2000, self._poll_changes)

    def start_web(self, quiet=False) -> bool:
        from .webserver import InventoryServer
        self.stop_web()
        port = int(self.cfg.get("web_port", 8080))
        self.web = InventoryServer(self.db.path, port, self.cfg.get("web_password", ""),
                                   name=self.cfg.get("web_name", "audioinventory"),
                                   https=self.cfg.get("web_https", True))
        try:
            self.web.start()
        except OSError as e:
            self.web = None
            self.webstatus.configure(text="Web server: not running")
            messagebox.showerror("Web server", str(e), parent=self)
            return False
        urls = self.web.urls()
        self.webstatus.configure(text=f"Web: {urls[0]}")
        if not quiet:
            self.status(f"Web server running at {', '.join(urls)}")
        return True

    def stop_web(self):
        if self.web:
            self.web.stop()
            self.web = None
        self.webstatus.configure(text="")

    def web_settings(self):
        WebServerDialog(self).show()

    def _build_menu(self):
        m = tk.Menu(self)
        f = tk.Menu(m, tearoff=0)
        f.add_command(label="Import assets CSV…", command=self.import_assets)
        f.add_command(label="Export all assets CSV…", command=lambda: self.export_assets(False))
        f.add_command(label="Export shown/filtered assets CSV…", command=lambda: self.export_assets(True))
        f.add_separator()
        f.add_command(label="Import people CSV…", command=self.import_people)
        f.add_command(label="Export people CSV…", command=self.export_people)
        f.add_command(label="Export checkout history CSV…", command=self.export_history)
        self.export_folder = tk.BooleanVar(value=self.cfg.get("export_folder_column", True))
        f.add_checkbutton(label="Include FOLDER column in exports", variable=self.export_folder,
                          command=lambda: (self.cfg.__setitem__("export_folder_column", self.export_folder.get()),
                                           save_config(self.cfg)))
        f.add_separator()
        if autostart.supported():
            s = autostart.status()
            self.login_start = tk.BooleanVar(value=s["enabled"])
            self.login_min = tk.BooleanVar(value=s["minimized"])
            f.add_checkbutton(label=f"Start {APP_NAME} when I log in", variable=self.login_start,
                              command=self._set_login_start)
            f.add_checkbutton(label="    …minimized", variable=self.login_min, command=self._set_login_start,
                              state="normal" if s["enabled"] else "disabled")
            self._login_menu = (f, f.index("end"))
            f.add_separator()
        f.add_command(label="New database…", command=self.new_db)
        f.add_command(label="Open database…", command=self.open_db)
        f.add_command(label="Back up database…", command=self.backup_db)
        f.add_command(label="Show database file", command=self.show_db)
        if not IS_MAC:
            f.add_separator()
            f.add_command(label="Exit", command=self.quit_app)
        m.add_cascade(label="File", menu=f)
        a = tk.Menu(m, tearoff=0)
        a.add_command(label="New asset…", accelerator=f"{MOD_LABEL}+N", command=lambda: self.assets.new())
        a.add_command(label="Print labels for selected…", accelerator=f"{MOD_LABEL}+P",
                      command=lambda: self.assets.print_labels())
        a.add_command(label="Find…", accelerator=f"{MOD_LABEL}+F",
                      command=lambda: (self.nb.select(0), self.assets.search_entry.focus_set()))
        a.add_separator()
        a.add_command(label="New folder…", command=self._new_folder_here)
        a.add_command(label="Move selected assets to folder…", command=lambda: self.assets.move_to_folder())
        a.add_command(label="Duplicate selected asset…", command=lambda: self.assets.duplicate())
        a.add_command(label="Bulk edit selected assets…", command=lambda: self.assets.bulk_edit())
        a.add_separator()
        a.add_command(label="Edit lists (types, locations, statuses)…", command=self.edit_lists)
        m.add_cascade(label="Inventory", menu=a)
        h = tk.Menu(m, tearoff=0)
        h.add_command(label="Check for updates…", command=lambda: self.check_updates(manual=True))
        h.add_command(label="Update settings…", command=lambda: UpdateSettingsDialog(self).show())
        h.add_separator()
        h.add_command(label="About", command=lambda: messagebox.showinfo(
            APP_NAME, f"{APP_NAME}\n{VERSION_TEXT}\n{COPYRIGHT}\n\nDatabase:\n{self.db.path}\n\n{self.db.asset_count()} assets, "
                      f"{len(self.db.all_people())} people."))
        srv = tk.Menu(m, tearoff=0)
        srv.add_command(label="Web server settings…", command=lambda: self.web_settings())
        srv.add_command(label="Open web page in browser", command=lambda: self.web and __import__("webbrowser").open(
            f"http://127.0.0.1:{self.web.port}/"))
        m.add_cascade(label="Server", menu=srv)
        m.add_cascade(label="Help", menu=h)
        self.config(menu=m)

    def status(self, text):
        self.statusbar.configure(text=text)

    def _new_folder_here(self):
        """Inventory > New folder: a people folder when on the People tab, otherwise an asset folder."""
        if self.nb.select() == str(self.people):
            self.people.folders.new_folder()
        else:
            self.nb.select(self.assets)
            self.assets.folders.new_folder()

    def refresh_folders(self):
        self.assets.folders.refresh()
        self.people.folders.refresh()

    def refresh_all(self):
        self.refresh_folders()
        self.assets.load_filters()
        self.assets.refresh()
        self.people.refresh()
        self.history.refresh()

    # file operations ---------------------------------------------------
    def import_assets(self):
        path = filedialog.askopenfilename(parent=self, title="Import assets CSV",
                                          filetypes=[("CSV files", "*.csv"), ("All files", "*.*")])
        if not path:
            return
        replace = False
        if self.db.asset_count():
            ans = messagebox.askyesnocancel(
                "Import assets",
                "How should this file be imported?\n\n"
                "Yes — MERGE: update assets with matching ID / barcode, add the rest.\n"
                "No — REPLACE: delete all current assets and checkout history first.\n",
                parent=self)
            if ans is None:
                return
            replace = not ans
            if replace and not messagebox.askyesno("Replace all assets",
                                                   f"Delete all {self.db.asset_count()} current assets first?",
                                                   icon="warning", parent=self):
                return
        self._report("Import assets", lambda: self.db.import_assets_csv(path, replace=replace))

    def import_people(self):
        path = filedialog.askopenfilename(parent=self, title="Import people CSV",
                                          filetypes=[("CSV files", "*.csv"), ("All files", "*.*")])
        if path:
            self._report("Import people", lambda: self.db.import_people_csv(path))

    def _report(self, title, fn):
        self.config(cursor="watch")
        self.update_idletasks()
        try:
            r = fn()
        except Exception as e:
            messagebox.showerror(title, f"Import failed; nothing was changed.\n\n{e}", parent=self)
            return
        finally:
            self.config(cursor="")
        msg = f"Added: {r['added']}\nUpdated: {r['updated']}\nSkipped: {r['skipped']}"
        if r["unknown"]:
            msg += "\n\nIgnored columns: " + ", ".join(r["unknown"])
        if r["errors"]:
            msg += "\n\n" + "\n".join(r["errors"][:12]) + ("\n…" if len(r["errors"]) > 12 else "")
        messagebox.showinfo(title, msg, parent=self)
        self.refresh_all()

    def _save_csv(self, title, name):
        return filedialog.asksaveasfilename(parent=self, title=title, defaultextension=".csv",
                                            filetypes=[("CSV files", "*.csv")],
                                            initialfile=f"{name}-{datetime.now():%Y-%m-%d}.csv")

    def export_assets(self, filtered):
        path = self._save_csv("Export assets", "Assets")
        if path:
            n = self.db.export_assets_csv(path, self.assets.current_rows() if filtered else None,
                                          include_folder=self.export_folder.get())
            self.status(f"Exported {n} assets to {path}")

    def export_people(self):
        path = self._save_csv("Export people", "People")
        if path:
            self.status(f"Exported {self.db.export_people_csv(path, self.export_folder.get())} people to {path}")

    def export_history(self):
        path = self._save_csv("Export checkout history", "CheckoutHistory")
        if path:
            self.status(f"Exported {self.db.export_history_csv(path)} records to {path}")

    def _switch_db(self, path):
        try:
            new = InventoryDB(path)
        except Exception as e:
            messagebox.showerror(APP_NAME, f"Could not open {path}\n\n{e}", parent=self)
            return
        self.db.close()
        self.db = new
        self._dv = new.data_version()
        self.cfg["db_path"] = path
        save_config(self.cfg)
        if self.web:
            self.web.set_db_path(path)
        self.refresh_all()
        self.status(f"Database: {path}")

    def new_db(self):
        path = filedialog.asksaveasfilename(parent=self, title="New database", defaultextension=".db",
                                            filetypes=[("Inventory database", "*.db")], initialfile="inventory.db")
        if path:
            if os.path.exists(path):
                messagebox.showerror(APP_NAME, "That file already exists; use Open database instead.", parent=self)
                return
            self._switch_db(path)

    def open_db(self):
        path = filedialog.askopenfilename(parent=self, title="Open database",
                                          filetypes=[("Inventory database", "*.db"), ("All files", "*.*")])
        if path:
            self._switch_db(path)

    def backup_db(self):
        path = filedialog.asksaveasfilename(parent=self, title="Back up database", defaultextension=".db",
                                            initialfile=f"inventory-backup-{datetime.now():%Y-%m-%d}.db")
        if not path:
            return
        import sqlite3
        dst = sqlite3.connect(path)
        with dst:
            self.db.conn.backup(dst)
        dst.close()
        self.status(f"Backed up to {path}")

    def show_db(self):
        folder = os.path.dirname(os.path.abspath(self.db.path))
        if IS_MAC:
            subprocess.Popen(["open", "-R", self.db.path])
        elif IS_WIN:
            subprocess.Popen(["explorer", "/select,", os.path.normpath(self.db.path)])
        else:
            open_file(folder)

    def edit_lists(self):
        ListsDialog(self, self.db).show()
        self.refresh_all()

    # start at log-in ------------------------------------------------------
    def _set_login_start(self):
        on, minimized = self.login_start.get(), self.login_min.get()
        try:
            autostart.set_enabled(on, minimized)
        except Exception as e:                                   # noqa: BLE001
            messagebox.showerror(APP_NAME, f"Couldn't change the log-in setting ({e}).", parent=self)
        s = autostart.status()                                   # show what the system really has now
        self.login_start.set(s["enabled"])
        self.login_min.set(s["minimized"])
        menu, index = self._login_menu
        menu.entryconfigure(index, state="normal" if s["enabled"] else "disabled")
        if s["enabled"]:
            self.status(f"{APP_NAME} will start{' minimized' if s['minimized'] else ''} when you log in.")
        else:
            self.status(f"{APP_NAME} won't start when you log in.")

    # updates --------------------------------------------------------------
    def _startup_updates(self):
        was = self.cfg.pop("update_installed_from", None)
        if was and updater.is_newer(updater.__version__, was):
            self.status(f"Updated from version {was} to {updater.__version__}.")
        if not updater.pending(self.cfg):
            updater.clean_downloads()
        save_config(self.cfg)
        if updater.check_due(self.cfg):
            self.check_updates(manual=False)

    def run_in_background(self, work, done):
        """Run work() on another thread; then call done(result, error) back on the window's thread."""
        import queue
        import threading
        q: queue.Queue = queue.Queue()

        def worker():
            try:
                q.put((work(), None))
            except Exception as e:                               # noqa: BLE001
                q.put((None, e))
        threading.Thread(target=worker, daemon=True).start()

        def poll():
            try:
                result, error = q.get_nowait()
            except queue.Empty:
                self.after(150, poll)
                return
            done(result, error)
        self.after(150, poll)

    def check_updates(self, manual=False):
        """Ask GitHub for a newer version. manual: the user asked, so say what happened either way."""
        if manual:
            self.status("Checking for updates…")

        def done(rel, error):
            save_config(self.cfg)                                # remembers when we last checked
            if error:
                if manual:
                    self.status("")
                    messagebox.showerror("Check for updates", str(error), parent=self)
                return
            if not rel:
                if manual:
                    self.status("")
                    messagebox.showinfo("Check for updates",
                                        f"You have the latest version ({updater.__version__}).", parent=self)
                return
            if not manual and rel["version"] == self.cfg.get("update_skip"):
                return
            if not manual and self.cfg.get("auto_update") and updater.can_install() and rel.get("asset"):
                self._download_for_next_launch(rel)
                return
            if manual:
                self.status("")
            UpdateDialog(self, rel).show()
        self.run_in_background(lambda: updater.check(self.cfg), done)

    def _download_for_next_launch(self, rel):
        """Automatic updates: fetch the installer quietly; it is installed when the app next starts."""
        p = updater.pending(self.cfg)
        if p and p["version"] == rel["version"]:
            return

        def done(path, error):
            if error:
                return                                           # try again at the next check
            updater.set_pending(self.cfg, rel["version"], path)
            save_config(self.cfg)
            self.status(f"Version {rel['version']} is downloaded and will be installed the next time "
                        f"{APP_NAME} starts.")
        self.run_in_background(lambda: updater.download(rel), done)

    def install_update(self, rel):
        """Download (with a progress window), back up the database, start the installer and quit."""
        dlg = DownloadDialog(self, rel["version"])

        def done(path, error):
            dlg.destroy()
            if error:
                messagebox.showerror("Update", str(error), parent=self)
                return
            try:
                backup = updater.backup_database(self.db.path, rel["version"])
            except Exception as e:                               # noqa: BLE001
                if not messagebox.askyesno("Update", f"The database couldn't be backed up first ({e}).\n\n"
                                                     f"Install the update anyway?", parent=self, icon="warning"):
                    return
                backup = None
            self.cfg.pop("update_pending", None)
            self.cfg["update_installed_from"] = updater.__version__
            save_config(self.cfg)
            try:
                how = updater.start_install(path)
            except Exception as e:                               # noqa: BLE001
                self.cfg.pop("update_installed_from", None)
                save_config(self.cfg)
                messagebox.showerror("Update", f"The installer couldn't be started ({e}).", parent=self)
                return
            if how == "manual":
                messagebox.showinfo(
                    "Update", f"{APP_NAME} can't replace itself in its current folder, so the new version's "
                              f"disk image has been opened.\n\nDrag Audio Inventory onto Applications, choose "
                              f"Replace, and open it again." + (f"\n\nYour database was backed up to:\n{backup}"
                                                                if backup else ""), parent=self)
            self.quit_app()
        self.run_in_background(lambda: updater.download(rel, dlg.progress_threadsafe), done)

    def quit_app(self):
        try:
            self.stop_web()
        except Exception:
            pass
        try:
            self.db.close()
        finally:
            self.destroy()


class UpdateDialog(Dialog):
    """"A new version is available": update now, remind me later, or skip this version."""

    def __init__(self, app: "App", rel: dict):
        super().__init__(app, "Update available")
        self.app, self.rel = app, rel
        f = ttk.Frame(self, padding=16)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text=f"{APP_NAME} {rel['version']} is available.", font=(UI_FONT, 12, "bold")).pack(anchor="w")
        ttk.Label(f, text=f"You have version {updater.__version__}.").pack(anchor="w", pady=(2, 8))
        if rel.get("notes"):
            ttk.Label(f, text="What's new:").pack(anchor="w")
            notes = tk.Text(f, width=72, height=10, wrap="word", font="TkDefaultFont", relief="solid", borderwidth=1)
            notes.insert("1.0", rel["notes"])
            notes.configure(state="disabled")
            notes.pack(fill="both", expand=True, pady=(2, 8))
        installable = updater.can_install() and rel.get("asset")
        if installable:
            ttk.Label(f, text=f"{APP_NAME} will close while the update installs, then start again. "
                              f"Your database is backed up first.", wraplength=520, foreground="#555").pack(anchor="w")
            self.auto = tk.BooleanVar(value=bool(app.cfg.get("auto_update")))
            ttk.Checkbutton(f, text="Install future updates automatically (the next time the program starts)",
                            variable=self.auto).pack(anchor="w", pady=(8, 0))
        else:
            self.auto = None
            if not updater.FROZEN:
                why = ("This copy runs from the Python source files, so it can't update itself. "
                       "Download the new version from the release page.")
            elif sys.platform.startswith("linux") and rel.get("asset"):
                name = rel["asset"]["name"]
                why = (f"On Linux, updates are installed with your package manager: download {name} from the "
                       f"release page, then open it with your software installer or run\n"
                       f"{updater.linux_install_hint(name)}")
            else:
                why = "This release has no installer for this computer. Download the new version from the release page."
            ttk.Label(f, text=why, wraplength=520, foreground="#555").pack(anchor="w")
        b = ttk.Frame(f)
        b.pack(fill="x", pady=(14, 0))
        if installable:
            ttk.Button(b, text="Update now", command=self.update_now, default="active").pack(side="right")
        else:
            ttk.Button(b, text="Open release page", default="active",
                       command=lambda: (__import__("webbrowser").open(rel["page"]), self.later())).pack(side="right")
        ttk.Button(b, text="Remind me later", command=self.later).pack(side="right", padx=6)
        ttk.Button(b, text="Skip this version", command=self.skip).pack(side="right")
        ttk.Button(b, text="Update settings…", command=lambda: UpdateSettingsDialog(self).show()).pack(side="left")
        self.protocol("WM_DELETE_WINDOW", self.later)

    def _save_auto(self):
        if self.auto is not None:
            self.app.cfg["auto_update"] = bool(self.auto.get())
        save_config(self.app.cfg)

    def later(self):
        self._save_auto()
        self.destroy()

    def skip(self):
        self.app.cfg["update_skip"] = self.rel["version"]
        self._save_auto()
        self.destroy()

    def update_now(self):
        self._save_auto()
        self.destroy()
        self.app.install_update(self.rel)


class DownloadDialog(tk.Toplevel):
    """Progress bar while an update downloads."""

    def __init__(self, app: "App", version: str):
        super().__init__(app)
        self.title("Downloading update")
        self.transient(app)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", lambda: None)          # finishes or fails by itself
        f = ttk.Frame(self, padding=16)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text=f"Downloading {APP_NAME} {version}…").pack(anchor="w")
        self.bar = ttk.Progressbar(f, length=360, mode="determinate", maximum=100)
        self.bar.pack(pady=8)
        self.text = ttk.Label(f, text="")
        self.text.pack(anchor="w")
        self._latest = (0, 0)
        self.after(100, self._paint)

    def progress_threadsafe(self, done, total):
        self._latest = (done, total)                          # read by _paint on the window's thread

    def _paint(self):
        if not self.winfo_exists():
            return
        done, total = self._latest
        if total:
            self.bar["value"] = 100 * done / total
            self.text.configure(text=f"{done / 1048576:.1f} of {total / 1048576:.1f} MB")
        self.after(150, self._paint)


class UpdateSettingsDialog(Dialog):
    """How often to check for updates, and whether to install them automatically."""

    def __init__(self, master):
        super().__init__(master, "Update settings")
        self.app = master if isinstance(master, App) else master.app
        cfg = self.app.cfg
        f = ttk.Frame(self, padding=16)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="Check for new versions:", font=(UI_FONT, 10, "bold")).pack(anchor="w")
        self.freq = tk.StringVar(value=updater.frequency(cfg))
        for key in ("launch", "30days", "never"):
            ttk.Radiobutton(f, text=updater.FREQUENCIES[key], value=key, variable=self.freq).pack(anchor="w", pady=1)
        self.auto = tk.BooleanVar(value=bool(cfg.get("auto_update")))
        auto = ttk.Checkbutton(f, text="Download new versions automatically and install them the next time the "
                                       "program starts (without asking)", variable=self.auto)
        auto.pack(anchor="w", pady=(12, 0))
        if not updater.can_install():
            auto.state(["disabled"])
            ttk.Label(f, text="(Automatic installing works in the installed app on Windows and Mac.)",
                      foreground="#666").pack(anchor="w")
        last = cfg.get("update_last_check")
        when = datetime.fromtimestamp(float(last)).strftime("%Y-%m-%d %H:%M") if last else "never"
        ttk.Label(f, text=f"You have version {updater.__version__}. Last checked: {when}.",
                  foreground="#555").pack(anchor="w", pady=(12, 0))
        b = ttk.Frame(f)
        b.pack(fill="x", pady=(14, 0))
        ttk.Button(b, text="OK", command=self.ok, default="active").pack(side="right")
        ttk.Button(b, text="Cancel", command=self.destroy).pack(side="right", padx=6)
        ttk.Button(b, text="Check now", command=self.check_now).pack(side="left")

    def _save(self):
        cfg = self.app.cfg
        cfg["update_check"] = self.freq.get()
        cfg["auto_update"] = bool(self.auto.get()) and updater.can_install()
        save_config(cfg)

    def ok(self):
        self._save()
        self.result = True
        self.destroy()

    def check_now(self):
        self._save()
        self.destroy()
        self.app.check_updates(manual=True)


class WebServerDialog(Dialog):
    """Port, password and start/stop for the built-in web server."""

    def __init__(self, app: "App"):
        super().__init__(app, "Web server")
        self.app = app
        cfg = app.cfg
        f = ttk.Frame(self, padding=14)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1)
        ttk.Label(f, text="Let other computers, tablets and phones use the inventory in a web browser.\n"
                          "They need to be on the same network as this computer.",
                  justify="left").grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        ttk.Label(f, text="Port").grid(row=1, column=0, sticky="w", pady=4)
        self.port = tk.StringVar(value=str(cfg.get("web_port", 8080)))
        ttk.Spinbox(f, from_=1, to=65535, textvariable=self.port, width=8).grid(row=1, column=1, sticky="w", pady=4)
        ttk.Label(f, text="Password").grid(row=2, column=0, sticky="w", pady=4)
        self.pw = tk.StringVar(value=cfg.get("web_password", ""))
        ttk.Entry(f, textvariable=self.pw, show="•", width=28).grid(row=2, column=1, sticky="w", pady=4)
        ttk.Label(f, text="Optional, but recommended: anyone who can open the page can change the inventory.",
                  foreground="#666").grid(row=3, column=0, columnspan=3, sticky="w")
        ttk.Label(f, text="Network name").grid(row=4, column=0, sticky="w", pady=(8, 4))
        nm = ttk.Frame(f)
        nm.grid(row=4, column=1, columnspan=2, sticky="w", pady=(8, 4))
        self.name = tk.StringVar(value=cfg.get("web_name", "audioinventory"))
        ttk.Entry(nm, textvariable=self.name, width=20).pack(side="left")
        ttk.Label(nm, text=".local   (blank = use the IP address only)").pack(side="left")
        self.https = tk.BooleanVar(value=cfg.get("web_https", True))
        ttk.Checkbutton(f, text="Also accept secure https:// connections (needed for live camera scanning)",
                        variable=self.https).grid(row=5, column=0, columnspan=3, sticky="w", pady=(4, 0))
        self.auto = tk.BooleanVar(value=bool(cfg.get("web_autostart")))
        ttk.Checkbutton(f, text="Start the web server when Audio Inventory opens", variable=self.auto).grid(
            row=6, column=0, columnspan=3, sticky="w", pady=(4, 4))
        ttk.Separator(f).grid(row=7, column=0, columnspan=3, sticky="ew", pady=8)
        self.state = ttk.Label(f, text="", font=(UI_FONT, 10, "bold"))
        self.state.grid(row=8, column=0, columnspan=3, sticky="w")
        self.urls = tk.Text(f, height=10, width=60, relief="flat", background=self.cget("background"), wrap="word")
        self.urls.grid(row=9, column=0, columnspan=3, sticky="ew", pady=4)
        if sys.platform == "win32":
            ttk.Label(f, text="Works on this computer but times out from other devices? Windows Firewall is "
                              "blocking it. Click the button below once; Windows will ask for permission.",
                      foreground="#666", wraplength=440, justify="left").grid(row=10, column=0, columnspan=3,
                                                                              sticky="w")
            ttk.Button(f, text="Allow through Windows Firewall", command=self.firewall).grid(
                row=11, column=0, columnspan=3, sticky="w", pady=(6, 0))
        b = ttk.Frame(self, padding=(14, 0, 14, 14))
        b.pack(fill="x")
        self.toggle = ttk.Button(b, text="", command=self.start_stop)
        self.toggle.pack(side="left")
        ttk.Button(b, text="Copy address", command=self.copy).pack(side="left", padx=6)
        ttk.Button(b, text="Open in browser", command=self.open).pack(side="left")
        ttk.Button(b, text="Close", command=self.close).pack(side="right")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh()

    def save(self) -> bool:
        try:
            port = int(self.port.get())
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            messagebox.showerror("Web server", "The port must be a number from 1 to 65535 (for example 8080).",
                                 parent=self)
            return False
        name = self.name.get().strip().lower().removesuffix(".local")
        if name and not (len(name) <= 63 and name.isascii() and all(c.isalnum() or c == "-" for c in name)
                         and not name.startswith("-") and not name.endswith("-")):
            messagebox.showerror("Web server", "The network name may only use letters, numbers and hyphens "
                                 "(for example audioinventory or shop-inventory).", parent=self)
            return False
        self.name.set(name)
        self.app.cfg.update(web_port=port, web_password=self.pw.get(), web_autostart=self.auto.get(),
                            web_name=name, web_https=self.https.get())
        save_config(self.app.cfg)
        return True

    def refresh(self):
        web = self.app.web
        self.urls.configure(state="normal")
        self.urls.delete("1.0", "end")
        if web:
            self.state.configure(text=f"● Running on port {web.port}", foreground="#1d7a33")
            urls = web.urls()
            head = ("Open this address in a browser on another device:" if len(urls) == 1 else
                    "Open the first address in a browser on another device (if it doesn't work, try the others):")
            text = head + "\n" + "\n".join(urls)
            if web.secure_url():
                text += ("\n\nFor live camera scanning on phones and tablets, use the secure address:\n"
                         + web.secure_url() + "\n(The browser warns once that the connection is not private; "
                         "choose to continue.)")
            elif web.https_error:
                text += "\n\n" + web.https_error
            if web.name_status():
                text += "\n\n" + web.name_status()
            self.urls.insert("1.0", text)
            self.toggle.configure(text="Stop server")
        else:
            self.state.configure(text="○ Not running", foreground="#666")
            self.toggle.configure(text="Start server")
        self.urls.configure(state="disabled")

    def start_stop(self):
        if self.app.web:
            self.app.stop_web()
            self.app.status("Web server stopped")
        else:
            if not self.save():
                return
            self.app.start_web()
        self.refresh()

    def firewall(self):
        if not self.save():
            return
        from . import winfirewall
        port = self.app.cfg["web_port"]
        if not messagebox.askokcancel(
                "Windows Firewall",
                f"This lets other computers on the network reach the web server on port {port}.\n\n"
                "It removes any firewall rules that block this program, then adds an allow rule for it. "
                "Windows will ask for administrator permission.\n\nProgram:\n" + winfirewall.program_path(),
                parent=self):
            return
        self.configure(cursor="watch")
        self.update()
        try:
            ok, msg = winfirewall.allow(port)
        finally:
            self.configure(cursor="")
        (messagebox.showinfo if ok else messagebox.showerror)("Windows Firewall", msg, parent=self)

    def copy(self):
        if self.app.web:
            self.clipboard_clear()
            self.clipboard_append(self.app.web.urls()[0])

    def open(self):
        if self.app.web:
            import webbrowser
            webbrowser.open(f"http://127.0.0.1:{self.app.web.port}/")

    def close(self):
        keys = ("web_port", "web_password", "web_name", "web_https")
        old = tuple(self.app.cfg.get(k) for k in keys)
        if not self.save():
            return
        if self.app.web and old != tuple(self.app.cfg.get(k) for k in keys):
            if messagebox.askyesno("Web server", "Restart the web server with the new settings now?",
                                   parent=self):
                self.app.start_web()
        self.destroy()


def main(argv=None, minimized=False):
    argv = argv if argv is not None else sys.argv[1:]
    if sys.platform == "win32":
        # Show our own icon in the taskbar, not Python's, when running from the source files
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("KyleJensenSoundDesign.AudioInventory")
        except Exception:
            pass
    cfg = load_config()
    db_path = argv[0] if argv else cfg.get("db_path") or os.path.join(app_data_dir(), "inventory.db")
    if updater.install_pending_at_launch(cfg, db_path, save_config):
        return                                  # the installer takes over and starts the new version
    app = App(argv[0] if argv else None, minimized=minimized)
    app.mainloop()
