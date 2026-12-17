"""Audio equipment inventory: assets, people, checkouts and P-Touch barcode labels."""
__version__ = "1.1.0"      # change this for a new release

try:                       # build number: stamped by stamp_build.py each time the app is built
    from ._build import BUILD as __build__
except ImportError:
    __build__ = "dev"

COPYRIGHT = "Copyright (c) 2026 Kyle Jensen Sound Design, All Rights Reserved"
VERSION_TEXT = f"Version {__version__} (build {__build__})"
FOOTER = f"{COPYRIGHT}  ·  {VERSION_TEXT}"
