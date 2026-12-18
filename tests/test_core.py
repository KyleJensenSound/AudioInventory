"""Run with:  python -m unittest discover tests"""
import csv
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from inventory import code128, labels, printing  # noqa: E402
from inventory.db import InventoryDB, ASSET_COLUMNS, is_true  # noqa: E402

SAMPLE = [
    {"ASSETID": "799", "ASSETGROUP_ID": "109", "LOCATION_ID": "104", "ASSETBARCODE": "AST0000103",
     "MODEL": "SLA4", "ISCHECKEDOUT": "false", "ASSETNAME": "4ch Amplifier", "BRAND": "ART",
     "ASSETTYPE": "Amplifier", "LOCATION": "Sound Shop", "STATUS_ID": "2", "STATUS": "In Storage"},
    {"ASSETID": "800", "ASSETGROUP_ID": "109", "LOCATION_ID": "103", "ASSETBARCODE": "AST0000104",
     "ISCHECKEDOUT": "true", "ASSETNAME": "8-channel Amplifier", "BRAND": "Crown", "ASSETTYPE": "Amplifier",
     "LOCATION": "DTTC", "CUSTODIAN_PERSONNEL_ID": "103", "FIRSTNAME": "Curtis", "LASTNAME": "Craig",
     "PERSONNELBARCODE": "PSN0000103", "CUSTODIAN": "Craig, Curtis", "CHECKOUTDATE": "1/15/2026 10:10:53 AM"},
]


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = InventoryDB(os.path.join(self.dir, "t.db"))
        self.csv = os.path.join(self.dir, "in.csv")
        with open(self.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=ASSET_COLUMNS)
            w.writeheader()
            for r in SAMPLE:
                w.writerow(r)

    def tearDown(self):
        self.db.close()

    def test_code128_patterns(self):
        for p in code128.PATTERNS[:-1]:
            self.assertEqual(sum(map(int, p)), 11)
        self.assertEqual(sum(map(int, code128.PATTERNS[-1])), 13)
        # B "AST0", C "00", "01", "03", checksum, stop
        self.assertEqual(code128.encode_values("AST0000103")[:7], [104, 33, 51, 52, 16, 99, 0])

    def test_round_trip(self):
        r = self.db.import_assets_csv(self.csv)
        self.assertEqual((r["added"], r["skipped"]), (2, 0))
        out = os.path.join(self.dir, "out.csv")
        self.db.export_assets_csv(out)
        with open(out, encoding="utf-8-sig") as f:
            self.assertEqual(next(csv.reader(f)), ASSET_COLUMNS + ["FOLDER"])
        self.db.export_assets_csv(out, include_folder=False)   # exact original layout
        with open(out, encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(list(rows[0].keys()), ASSET_COLUMNS)
        for src, got in zip(SAMPLE, rows):
            for k, v in src.items():
                self.assertEqual(got[k], v, k)

    def test_checkout_cycle(self):
        self.db.import_assets_csv(self.csv)
        person = self.db.find_person("PSN0000103")
        self.assertIsNotNone(person)
        a = self.db.find_asset_by_barcode("AST0000103")
        self.db.check_out(a["ASSETID"], person["PERSONNEL_ID"], "+3")
        self.assertTrue(is_true(self.db.get_asset(799)["ISCHECKEDOUT"]))
        with self.assertRaises(ValueError):
            self.db.check_out(799, person["PERSONNEL_ID"])
        self.db.check_in(799)
        self.assertEqual(self.db.get_asset(799)["CUSTODIAN"], "")
        self.assertEqual(len(self.db.history()), 2)  # imported open checkout + this one

    def test_new_asset_gets_next_barcode(self):
        self.db.import_assets_csv(self.csv)
        aid = self.db.save_asset({"ASSETNAME": "SM58"})
        self.assertEqual(self.db.get_asset(aid)["ASSETBARCODE"], "AST0000105")

    def test_folders(self):
        self.db.import_assets_csv(self.csv)
        shows = self.db.create_folder("Shows")
        sister = self.db.create_folder("Sister Act", shows)
        with self.assertRaises(ValueError):
            self.db.create_folder("sister act", shows)          # duplicate name in same parent
        self.db.set_folder("asset", [799], sister)
        person = self.db.find_person("PSN0000103")
        # asset folders and people folders are separate trees
        with self.assertRaises(ValueError):
            self.db.set_folder("person", [person["PERSONNEL_ID"]], sister)
        crew = self.db.create_folder("Shows", kind="person")    # same name is fine in the other tree
        cast = self.db.create_folder("Sister Act", crew)
        self.assertEqual(self.db.get_folder(cast)["kind"], "person")   # subfolders take the parent's kind
        with self.assertRaises(ValueError):
            self.db.create_folder("Gear", crew, kind="asset")
        with self.assertRaises(ValueError):
            self.db.move_folder(cast, shows)                    # can't nest across trees
        self.db.set_folder("person", [person["PERSONNEL_ID"]], cast)
        self.assertEqual({f["id"] for f in self.db.folders("asset")}, {shows, sister})
        self.assertEqual({f["id"] for f in self.db.folders("person")}, {crew, cast})
        self.assertEqual(self.db.folder_map("person"), {person["PERSONNEL_ID"]: "Shows/Sister Act"})
        # a parent folder shows what is in its subfolders
        self.assertEqual([a["ASSETID"] for a in self.db.search_assets(folder=shows)], [799])
        self.assertEqual([a["ASSETID"] for a in self.db.search_assets(folder="unfiled")], [800])
        self.assertEqual(len(self.db.all_people(crew)), 1)
        self.assertEqual(len(self.db.all_people(shows)), 0)
        with self.assertRaises(ValueError):
            self.db.move_folder(shows, sister)                  # no cycles
        # FOLDER column round-trips through CSV
        out = os.path.join(self.dir, "out.csv")
        self.db.export_assets_csv(out)
        with open(out, encoding="utf-8-sig") as f:
            rows = {r["ASSETID"]: r for r in csv.DictReader(f)}
        self.assertEqual(rows["799"]["FOLDER"], "Shows/Sister Act")
        other = InventoryDB(os.path.join(self.dir, "other.db"))
        other.import_assets_csv(out)
        self.assertEqual(other.folder_map("asset"), {799: "Shows/Sister Act"})
        other.close()
        # deleting a folder keeps its contents
        self.db.delete_folder(shows)
        self.db.delete_folder(crew)
        self.assertEqual(self.db.folders(), [])
        self.assertEqual(self.db.asset_count(), 2)
        self.assertEqual(len(self.db.search_assets(folder="unfiled")), 2)

    def test_old_shared_folders_are_split(self):
        """Databases from before asset and people folders were separate are upgraded on opening."""
        import sqlite3
        path = os.path.join(self.dir, "old.db")
        old = InventoryDB(path)
        old.import_assets_csv(self.csv)
        pid = old.find_person("PSN0000103")["PERSONNEL_ID"]
        old.save_person({"FIRSTNAME": "Dana", "LASTNAME": "Lee"})
        old.close()
        con = sqlite3.connect(path)          # rebuild the old layout: one shared tree, no kind column
        con.executescript("""
            DROP TABLE folders;
            CREATE TABLE folders (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
                                  parent_id INTEGER REFERENCES folders(id));
            INSERT INTO folders VALUES (1, 'Shows', NULL), (2, 'Sister Act', 1), (3, 'Spares', 1),
                                       (4, 'Crew', NULL), (5, 'Empty', NULL);
            DELETE FROM folder_items;""")
        con.execute("INSERT INTO folder_items VALUES ('asset', 799, 2), ('asset', 800, 3), "
                    "('person', ?, 2)", (pid,))
        con.execute("INSERT INTO folder_items SELECT 'person', PERSONNEL_ID, 4 FROM people WHERE PERSONNEL_ID != ?",
                    (pid,))
        con.commit()
        con.close()
        db = InventoryDB(path)
        assets = {db.folder_path(f["id"]) for f in db.folders("asset")}
        people = {db.folder_path(f["id"]) for f in db.folders("person")}
        self.assertEqual(assets, {"Shows", "Shows/Sister Act", "Shows/Spares", "Empty"})
        self.assertEqual(people, {"Shows", "Shows/Sister Act", "Crew", "Empty"})
        self.assertEqual(db.folder_map("asset"), {799: "Shows/Sister Act", 800: "Shows/Spares"})
        self.assertEqual(db.folder_map("person")[pid], "Shows/Sister Act")
        self.assertNotEqual(db.folder_of("asset", 799), db.folder_of("person", pid))
        db.close()
        db = InventoryDB(path)               # the upgrade runs once
        self.assertEqual(len(db.folders()), 8)
        db.close()

    def test_pick_media(self):
        M = printing.Media
        brother_mac = [M("9mm", "9mm", None, None), M("12mm", "12mm", None, None), M("24mm", "24mm", None, None)]
        self.assertEqual(printing.pick_media(brother_mac, 12).key, "12mm")
        self.assertEqual(printing.pick_media(brother_mac, 9).key, "9mm")
        windows = [M("1", "Letter", 215.9, 279.4), M("260", "12mm x 100mm", 12, 100), M("261", "12mm", 12, None),
                   M("262", "24mm", 24, None)]
        self.assertEqual(printing.pick_media(windows, 12).key, "261")     # continuous tape beats fixed length
        self.assertIsNone(printing.pick_media([M("1", "Letter", 215.9, 279.4)], 12))

    def test_rotated_pdf_pages(self):
        lab = labels.build_label("AST0000103", "4ch Amplifier", labels.LabelSettings())
        for rot, portrait in ((0, False), (90, True), (180, False), (270, True)):
            pdf = labels.labels_to_pdf([lab], rotate=rot).decode("latin-1")
            w, h = [float(v) for v in pdf.split("/MediaBox [0 0 ")[1].split("]")[0].split()]
            self.assertEqual(w < h, portrait, rot)

    def test_label_pdf(self):
        s = labels.LabelSettings()
        lab = labels.build_label("AST0000103", "4ch Amplifier", s)
        self.assertEqual(lab.height_mm, 12)
        for (x, y, w, h) in lab.rects:
            self.assertGreaterEqual(y, (12 - s.print_height_mm) / 2 - 1e-6)
            self.assertLessEqual(y + h, 12 - (12 - s.print_height_mm) / 2 + 1e-6)
        pdf = labels.labels_to_pdf([lab, labels.build_label("AST1", "x" * 200, s)])
        self.assertTrue(pdf.startswith(b"%PDF") and pdf.rstrip().endswith(b"%%EOF"))

    def test_firewall_command(self):
        from inventory import winfirewall
        prog = r"C:\Program Files\Audio Inventory\AudioInventory.exe"
        cmd = winfirewall.cmd_parameters(8080, prog)
        self.assertTrue(cmd.startswith('/c "') and cmd.endswith('"'))
        self.assertIn(f'program="{prog}" protocol=TCP localport=8080', cmd)
        self.assertTrue(cmd.rstrip('"').endswith("enable=yes"))  # add runs last and sets the exit code

    def test_web_page_embedded(self):
        from inventory.webpage import PAGE
        self.assertIn("<!DOCTYPE html>", PAGE[:200])
        self.assertIn("/api/", PAGE)

    def test_mdns_packets(self):
        from inventory import mdns
        q = mdns.build_query("AudioInventory.local")
        _, is_resp, questions, _ = mdns.parse(q)
        self.assertFalse(is_resp)
        self.assertEqual(questions, [("audioinventory.local", mdns.T_A)])
        _, is_resp, _, answers = mdns.parse(mdns.build_response("audioinventory.local", "192.168.1.20"))
        self.assertTrue(is_resp)
        self.assertIn(("audioinventory.local", mdns.T_A, bytes([192, 168, 1, 20])), answers)
        self.assertEqual(mdns.best_address(["10.0.0.5", "192.168.1.20"], "192.168.1.77"), "192.168.1.20")
        self.assertTrue(mdns.valid_name("shop-inventory"))
        self.assertFalse(mdns.valid_name("bad name"))

    def test_https_and_http_on_one_port(self):
        import shutil, ssl, socket, urllib.request
        from inventory.webserver import InventoryServer
        tmp = tempfile.mkdtemp()
        try:
            dbp = os.path.join(tmp, "w.db")
            InventoryDB(dbp).close()
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                port = s.getsockname()[1]
            srv = InventoryServer(dbp, port, host="127.0.0.1", name="", cert_dir=tmp)
            srv.start()
            try:
                self.assertTrue(srv.https_on, srv.https_error)
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                                     urllib.request.HTTPSHandler(context=ssl._create_unverified_context()))
                for scheme in ("http", "https"):
                    with opener.open(f"{scheme}://127.0.0.1:{port}/api/meta", timeout=10) as r:
                        self.assertEqual(r.status, 200)
                        self.assertEqual(json.loads(r.read())["https"], True)
            finally:
                srv.stop()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
