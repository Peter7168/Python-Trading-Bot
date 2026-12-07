# PyInstaller build for TradingDesk.exe (run on Windows):
#   pip install -r requirements.txt pyinstaller
#   pyinstaller --noconfirm --clean packaging/TradingDesk.spec
# The single-file exe ends up in dist/TradingDesk.exe.
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

a = Analysis(
    [os.path.join(ROOT, "dashboard.py")],
    pathex=[ROOT],
    datas=[
        (os.path.join(ROOT, "web", "static"), os.path.join("web", "static")),
        (os.path.join(ROOT, "ai", "default_model.json"), "ai"),
        (os.path.join(ROOT, "settings.json"), "."),
    ],
    hiddenimports=["web.app", "MetaTrader5"],
    excludes=["tkinter", "matplotlib", "scipy", "sklearn", "pytest", "IPython", "notebook"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name="TradingDesk",
    icon=os.path.join(ROOT, "packaging", "icon.ico"),
    console=True,       # the console window shows the address and stops the app when closed
    upx=False,
    runtime_tmpdir=None,
)
