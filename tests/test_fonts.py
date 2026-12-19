import os
import sys
import unittest
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from inventory import fonts, labels  # noqa: E402


class BundledFontTest(unittest.TestCase):
    def test_files_and_license_are_bundled(self):
        for w in fonts.FILES:
            self.assertTrue(os.path.isfile(fonts.path(w)), fonts.path(w))
        self.assertTrue(os.path.isfile(os.path.join(fonts.FONT_DIR, "OFL.txt")))

    def test_metrics(self):
        m = fonts.metrics(400)
        self.assertEqual(m.postscript_name, "Lexend-Regular")
        self.assertEqual(fonts.metrics(700).postscript_name, "Lexend-Bold")
        self.assertEqual(m.units_per_em, 1000)
        # every character a label PDF can show has a glyph
        for ch in bytes(range(32, 256)).decode("cp1252", "ignore").replace("\x7f", ""):
            self.assertIn(ord(ch), m.cmap, repr(ch))
        self.assertGreater(m.width("W"), m.width("i"))
        self.assertGreater(labels.text_width_mm("Mixer", 9, True), labels.text_width_mm("Mixer", 9, False))

    def test_label_pdf_embeds_lexend(self):
        s = labels.LabelSettings()
        pdf = labels.labels_to_pdf([labels.build_label("A-1", "Shure SM58 Microphone", s)])
        self.assertIn(b"/BaseFont /Lexend-Regular", pdf)
        self.assertIn(b"/BaseFont /Lexend-Bold", pdf)
        self.assertIn(b"/FontFile2", pdf)
        self.assertNotIn(b"Helvetica", pdf)
        start = pdf.index(b"stream\n", pdf.index(b"/Length1")) + 7
        length = int(pdf[pdf.index(b"/Length ", pdf.index(b"/Length1") - 40) + 8:].split()[0])
        self.assertEqual(zlib.decompress(pdf[start:start + length]), fonts.data(400))
        # a barcode-only label needs no fonts
        s.show_name = s.show_number = False
        self.assertNotIn(b"FontFile2", labels.labels_to_pdf([labels.build_label("A-1", "x", s)]))

    def test_web_server_serves_the_fonts(self):
        from inventory import webserver
        body, ctype = webserver.STATIC["/fonts/Lexend-Regular.ttf"]
        self.assertEqual(ctype, "font/ttf")
        self.assertEqual(body, fonts.data(400))
        self.assertIn("/fonts/Lexend-Bold.ttf", webserver.STATIC)

    def test_tk_finds_lexend(self):
        try:
            import tkinter as tk
            from tkinter import font as tkfont
        except ImportError:
            self.skipTest("no tkinter")
        self.assertTrue(fonts.register())
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        try:
            self.assertIn("lexend", {f.lower() for f in tkfont.families(root)})
            self.assertEqual(tkfont.Font(root, family="Lexend", size=12).actual("family").lower(), "lexend")
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
