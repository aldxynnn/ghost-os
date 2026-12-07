# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec: bundles the GhostOS FastAPI runtime into `ghost-os-backend.exe` (onedir).

Build from the repository root:
    backend\\.venv\\Scripts\\python -m PyInstaller backend\\packaging\\ghost-os-backend.spec \\
        --noconfirm --distpath backend\\dist --workpath backend\\build
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

SPEC_DIR = Path(SPECPATH).resolve()  # noqa: F821 - injected by PyInstaller
BACKEND_DIR = SPEC_DIR.parent
SRC_DIR = BACKEND_DIR / "src"

hiddenimports = []
for package in ("ghost_os", "uvicorn", "websockets", "httptools", "anyio", "h11"):
    hiddenimports += collect_submodules(package)
hiddenimports += ["uiautomation", "comtypes", "comtypes.client", "comtypes.stream"]

datas = collect_data_files("uiautomation")
binaries = collect_dynamic_libs("uiautomation")

a = Analysis(  # noqa: F821
    [str(SPEC_DIR / "sidecar_entry.py")],
    pathex=[str(SRC_DIR)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "_tkinter",
        "unittest",
        "pydoc_data",
        "pytest",
        "ruff",
        "IPython",
        "matplotlib",
        "numpy",
        "watchfiles",
    ],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ghost-os-backend",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version=str(SPEC_DIR / "version_info.txt"),
)

coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="ghost-os-backend",
)
