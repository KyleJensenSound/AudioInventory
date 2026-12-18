#!/usr/bin/env python3
"""Start Audio Inventory.

    AudioInventory.py [database.db] [--minimized]   desktop app (--minimized: start in the taskbar / Dock)
    AudioInventory.py --serve [--port 8080] [--password X] [--name audioinventory] [--db database.db]
                                                    web server only, no window
"""
import argparse
import sys

if sys.version_info < (3, 8):
    sys.exit("Audio Inventory needs Python 3.8 or newer.")


def main():
    ap = argparse.ArgumentParser(description="Audio equipment inventory")
    ap.add_argument("database", nargs="?", help="database file to open")
    ap.add_argument("--serve", action="store_true", help="run only the web server (no window)")
    ap.add_argument("--port", type=int, help="web server port (default: saved setting or 8080)")
    ap.add_argument("--password", help="password web users must enter (default: saved setting)")
    ap.add_argument("--name", help="network name: <name>.local (default: saved setting or audioinventory)")
    ap.add_argument("--no-https", action="store_true", help="plain HTTP only (camera scanning needs HTTPS)")
    ap.add_argument("--db", help="database file (same as the positional argument)")
    ap.add_argument("--minimized", action="store_true", help="start with the window minimized (used at log-in)")
    # parse_known_args: macOS can add its own arguments (such as -psn_...) when it starts an app
    args, _unknown = ap.parse_known_args()
    db_path = args.db or args.database
    if args.serve:
        from inventory.config import load_config, default_db_path
        from inventory.webserver import serve_forever
        cfg = load_config()
        serve_forever(db_path or default_db_path(), args.port or int(cfg.get("web_port", 8080)),
                      args.password if args.password is not None else cfg.get("web_password", ""),
                      name=args.name if args.name is not None else cfg.get("web_name", "audioinventory"),
                      https=not args.no_https and cfg.get("web_https", True))
        return
    try:
        import tkinter  # noqa: F401
    except ImportError:
        sys.exit("Tkinter is missing. On macOS with Homebrew run: brew install python-tk\n"
                 "(Or run the web server only: AudioInventory.py --serve)")
    from inventory.gui import main as gui_main
    gui_main([db_path] if db_path else [], minimized=args.minimized)


if __name__ == "__main__":
    main()
