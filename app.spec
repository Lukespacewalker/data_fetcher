from pathlib import Path

root = Path(SPECPATH)
templates = [
    (str(root / "templates" / name), "templates")
    for name in ("OMCheckupTemplate.xlsx", "OMCheckupTemplate_old.xlsx")
]


a = Analysis(
    [str(root / "app.py")],
    pathex=[],
    binaries=[],
    datas=templates,
    hiddenimports=["mysql.connector", "mysql.connector.locales.eng.client_error"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="data-fetcher",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(root / "icons" / "data-fetcher.ico"),
)

coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="data-fetcher")
