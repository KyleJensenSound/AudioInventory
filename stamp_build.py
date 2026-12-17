#!/usr/bin/env python3
"""Give this build its own build number (the date and time it was built).

The build scripts run this before PyInstaller. It rewrites inventory/_build.py and writes
installer/version_info.txt, the version details Windows shows under the .exe's Properties.
Run it by hand too if you want a new number when running from the source files."""
import os
import re
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
stamp = datetime.now().strftime("%Y%m%d.%H%M")
with open(os.path.join(ROOT, "inventory", "_build.py"), "w", encoding="utf-8") as f:
    f.write('"""Written by stamp_build.py; do not edit by hand."""\n')
    f.write(f'BUILD = "{stamp}"\n')

with open(os.path.join(ROOT, "inventory", "__init__.py"), encoding="utf-8") as f:
    version = re.search(r'__version__\s*=\s*"([^"]+)"', f.read()).group(1)
nums = tuple((list(map(int, re.findall(r"\d+", version))) + [0, 0, 0, 0])[:4])
with open(os.path.join(ROOT, "installer", "version_info.txt"), "w", encoding="utf-8") as f:
    f.write(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={nums}, prodvers={nums}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Kyle Jensen Sound Design'),
      StringStruct('FileDescription', 'Audio Inventory'),
      StringStruct('FileVersion', '{version} (build {stamp})'),
      StringStruct('InternalName', 'AudioInventory'),
      StringStruct('LegalCopyright', 'Copyright (c) 2026 Kyle Jensen Sound Design, All Rights Reserved'),
      StringStruct('OriginalFilename', 'AudioInventory.exe'),
      StringStruct('ProductName', 'Audio Inventory'),
      StringStruct('ProductVersion', '{version}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
""")
print(f"Version {version}, build number {stamp}")
