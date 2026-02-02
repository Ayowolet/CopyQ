# -*- mode: python ; coding: utf-8 -*-
#
# PyInstaller spec file for CopyQ-NG
#
# Usage:
#   poetry run pyinstaller packaging/pyinstaller/copyqng.spec
#
# The spec is designed to be run from the repository root so that relative
# paths to source and data files resolve correctly.
# ---------------------------------------------------------------------------

import sys
from pathlib import Path

# Resolve the project root (two levels up from this spec file's location)
SPEC_DIR   = Path(__file__).resolve().parent
ROOT_DIR   = SPEC_DIR.parent.parent          # <repo>/
SRC_DIR    = ROOT_DIR / "src"
CONFIG_DIR = ROOT_DIR / "config"
THEMES_DIR = ROOT_DIR / "themes"

# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------
a = Analysis(
    scripts=[str(SRC_DIR / "copyqng" / "__main__.py")],
    pathex=[str(SRC_DIR)],
    binaries=[],
    datas=[
        # Application configuration
        (str(CONFIG_DIR / "default.yaml"), "config"),
        # UI theme stylesheets  –  glob every .qss in the themes/ directory
        *[(str(p), "themes") for p in THEMES_DIR.glob("*.qss")],
    ],
    hiddenimports=[
        # ── Qt / PyQt6 ──────────────────────────────────────────────────
        "PyQt6",
        "PyQt6.QtCore",
        "PyQt6.QtGui",
        "PyQt6.QtWidgets",
        # ── Database ────────────────────────────────────────────────────
        "sqlalchemy",
        "sqlalchemy.dialects.sqlite",
        "aiosqlite",
        # ── Logging ─────────────────────────────────────────────────────
        "structlog",
        # ── DI container ────────────────────────────────────────────────
        "dependency_injector",
        "dependency_injector.containers",
        "dependency_injector.providers",
        # ── Search ──────────────────────────────────────────────────────
        "whoosh",
        "whoosh.index",
        "whoosh.fields",
        "whoosh.qparser",
        # ── Clipboard / input ───────────────────────────────────────────
        "pyperclip",
        "pynput",
        "pynput.keyboard",
        "pynput.mouse",
        # ── Keyring / secrets ───────────────────────────────────────────
        "keyring",
        "keyring.backends.SecretService",
        "keyring.backends.macOS",
        "keyring.backends.Windows",
        # ── Cryptography ────────────────────────────────────────────────
        "cryptography",
        "cryptography.fernet",
        "cryptography.hazmat.primitives.ciphers.aead",
        # ── Image / PDF ─────────────────────────────────────────────────
        "PIL",
        "PIL.Image",
        "fitz",                   # PyMuPDF – PDF rendering
        # ── Syntax highlighting ─────────────────────────────────────────
        "pygments",
        "pygments.lexers",
        "pygments.formatters",
        # ── Markup / config ─────────────────────────────────────────────
        "markdown",
        "yaml",                   # PyYAML
        # ── CLI ─────────────────────────────────────────────────────────
        "typer",
        "click",
        # ── Networking / AI ─────────────────────────────────────────────
        "httpx",
        # ── Fuzzy matching / serialisation ──────────────────────────────
        "rapidfuzz",
        "rapidfuzz.fuzz",
        "rapidfuzz.process",
        "msgpack",
        # ── System utilities ────────────────────────────────────────────
        "psutil",
        # ── Git integration ─────────────────────────────────────────────
        "git",                    # GitPython
        "git.repo",
    ],
    excludes=[
        "tkinter",
        "unittest",
        "_tkinter",
    ],
    norecursedirs=[".git", "__pycache__", ".mypy_cache", ".pytest_cache"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    collect_data_files=[
        "pygments",               # grammar / style data
        "PyQt6",
    ],
)

# ---------------------------------------------------------------------------
# PYZ archive (pure-Python modules)
# ---------------------------------------------------------------------------
pyz = PYZ(a.pure, a.zipped_data, debug=False)

# ---------------------------------------------------------------------------
# Executable definition
# ---------------------------------------------------------------------------
# Platform-specific icon paths
if sys.platform == "darwin":
    _icon = str(ROOT_DIR / "assets" / "icons" / "copyqng.icns")
elif sys.platform == "win32":
    _icon = str(ROOT_DIR / "assets" / "icons" / "copyqng.ico")
else:                                                          # Linux / other
    _icon = str(ROOT_DIR / "assets" / "icons" / "copyqng.png")

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name="CopyQ-NG" if sys.platform == "win32" else "copyq-ng",
    debug=False,
    bootloader_argv=["-u"],       # unbuffered stdout/stderr
    strip=False,
    upx=True,
    upx_exclude=["libQt6*.so", "Qt6*.dll"],
    runtime_tmpl=None,
    console=False,                # GUI application – no console window
    icon=_icon,
    # ── Windows-specific metadata ──
    version=None,                 # Populate with a windows_version_info block if needed
    # ── macOS-specific metadata ──
    uris=None,
    entitlements_file=str(ROOT_DIR / "packaging" / "macos" / "entitlements.plist")
    if sys.platform == "darwin" else None,
)

# ---------------------------------------------------------------------------
# One-file bundle (COLLECT is skipped for --onefile)
# ---------------------------------------------------------------------------
# If you switch to --onedir mode, uncomment the COLLECT block below and
# comment out the single-EXE block that follows.
#
# coll = COLLECT(
#     exe,
#     a.binaries,
#     a.zipfiles,
#     a.datas,
#     strip=False,
#     upx=True,
#     upx_exclude=["libQt6*.so"],
#     name="CopyQ-NG",
# )

# macOS .app bundle (only active on darwin)
if sys.platform == "darwin":
    app = BUNDLE(
        exe,
        name="CopyQ-NG.app",
        icon=_icon,
        info_plist={
            "CFBundleDisplayName":      "CopyQ-NG",
            "CFBundleExecutable":       "copyq-ng",
            "CFBundleIdentifier":       "com.copyqng.app",
            "CFBundleName":             "CopyQ-NG",
            "CFBundlePackageType":      "APPL",
            "CFBundleShortVersionString": "0.1.0",
            "CFBundleVersion":          "1",
            "LSMinimumOSVersion":       "13.0",
            "NSHighResolutionInfoPlist": True,
        },
        entitlements_file=str(ROOT_DIR / "packaging" / "macos" / "entitlements.plist"),
    )
