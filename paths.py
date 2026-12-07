"""Where the app's files live, both when run from source and when packaged as TradingDesk.exe.

- resource(...)  files that ship with the app (UI, default AI model, default settings). In the .exe
                 these are unpacked to a temporary folder by PyInstaller.
- user_file(...) files the user can edit or the app writes (settings.json, trained AI model). In the
                 .exe these sit next to TradingDesk.exe so they survive between runs.
"""
import os
import sys

FROZEN = getattr(sys, "frozen", False)
SOURCE_DIR = os.path.dirname(os.path.abspath(__file__))
BUNDLE_DIR = getattr(sys, "_MEIPASS", SOURCE_DIR)
APP_DIR = os.path.dirname(os.path.abspath(sys.executable)) if FROZEN else SOURCE_DIR


def resource(*parts):
    return os.path.join(BUNDLE_DIR, *parts)


def user_file(*parts):
    return os.path.join(APP_DIR, *parts)
