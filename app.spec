from pathlib import Path
from runpy import run_path

from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
)

root = Path(SPECPATH)
version = run_path(str(root / "modules" / "version.py"))["VERSION"]
windows_version = (*map(int, version.split(".")), 0)
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=windows_version, prodvers=windows_version),
    kids=[
        StringFileInfo([StringTable("040904B0", [
            StringStruct("FileDescription", "Data Fetcher for HosXP"),
            StringStruct("FileVersion", version),
            StringStruct("OriginalFilename", "data-fetcher.exe"),
            StringStruct("ProductName", "Data Fetcher"),
            StringStruct("ProductVersion", version),
        ])]),
        VarFileInfo([VarStruct("Translation", [1033, 1200])]),
    ],
)

templates = [
    (str(root / "templates" / name), "templates")
    for name in ("HealthInsight.xlsx", "OMCheckupTemplate.xlsx", "OMCheckupTemplate_old.xlsx")
]
app_icon = root / "icons" / "data-fetcher.ico"


a = Analysis(
    [str(root / "app.py")],
    pathex=[],
    binaries=[],
    datas=[*templates, (str(app_icon), "icons"), (str(root / "icons" / "quack-honk.png"), "icons")],
    hiddenimports=[
        "mysql.connector",
        "mysql.connector.locales.eng.client_error",
        # Connector/Python imports the password plugin negotiated with the server.
        "mysql.connector.plugins.caching_sha2_password",
        "mysql.connector.plugins.mysql_native_password",
        "mysql.connector.plugins.sha256_password",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

# Qt links against the Windows ICU API. PyInstaller can instead resolve
# ICU to a private DLL bundled by an unrelated application on PATH.
binaries = [
    entry for entry in a.binaries
    if not Path(entry[0]).name.lower().startswith(("icuuc", "icudt", "icuin"))
]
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
    icon=str(app_icon),
    version=version_info,
)

coll = COLLECT(exe, binaries, a.datas, strip=False, upx=False, name="data-fetcher")
