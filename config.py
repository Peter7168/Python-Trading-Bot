"""Loading and checking settings.json, and reading MT5 credentials from the environment."""
import json
import os
import shutil

import paths

# Next to the .exe when packaged (copied there from the bundled defaults on first run), else the repo root
SETTINGS_PATH = paths.user_file("settings.json")
REQUIRED_SETTINGS = ["symbols", "timeframe", "pip_size"]
DEFAULTS = {
    "strategy": "two_candle",
    "volume": 0.1,
    "trailing_stop_pips": 10,
    "ai_enabled": True,
    "ai_min_score": 55,
    "max_open_positions": 3,
    "daily_loss_limit_pct": 3.0,
}


# Function to import settings from settings.json
def get_project_settings(importFilepath=SETTINGS_PATH):
    if paths.FROZEN and importFilepath == SETTINGS_PATH and not os.path.exists(importFilepath):
        shutil.copyfile(paths.resource("settings.json"), importFilepath)
    if not os.path.exists(importFilepath):
        raise FileNotFoundError(f"Settings file not found: {importFilepath}")
    with open(importFilepath, "r") as f:
        project_settings = json.load(f)
    validate_settings(project_settings)
    return {**DEFAULTS, **project_settings}


# Function to check settings contain everything the bot needs
def validate_settings(project_settings):
    missing = [key for key in REQUIRED_SETTINGS if key not in project_settings]
    if missing:
        raise ValueError(f"settings.json is missing: {', '.join(missing)}")
    if not isinstance(project_settings["symbols"], list) or not project_settings["symbols"]:
        raise ValueError("settings.json 'symbols' must be a non-empty list")
    if project_settings["pip_size"] <= 0:
        raise ValueError("settings.json 'pip_size' must be greater than 0")
    score = project_settings.get("ai_min_score", DEFAULTS["ai_min_score"])
    if not 0 <= score <= 100:
        raise ValueError("settings.json 'ai_min_score' must be between 0 and 100")


# Function to get MT5 login details. Environment variables take priority over settings.json so that
# credentials never need to be committed to the repository.
def get_credentials(project_settings):
    return {
        "username": os.environ.get("MT5_LOGIN") or project_settings.get("username", ""),
        "password": os.environ.get("MT5_PASSWORD") or project_settings.get("password", ""),
        "server": os.environ.get("MT5_SERVER") or project_settings.get("server", ""),
        "path": os.environ.get("MT5_PATH") or project_settings.get("mt5Pathway", ""),
    }
