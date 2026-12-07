import json
import os
import mt5_interface
import strategy
import time


REQUIRED_SETTINGS = ["symbols", "timeframe", "pip_size"]


# Function to import settings from settings.json
def get_project_settings(importFilepath):
    # Test the filepath to sure it exists
    if not os.path.exists(importFilepath):
        raise FileNotFoundError(f"Settings file not found: {importFilepath}")
    with open(importFilepath, "r") as f:
        project_settings = json.load(f)
    validate_settings(project_settings)
    return project_settings


# Function to check settings contain everything the bot needs
def validate_settings(project_settings):
    missing = [key for key in REQUIRED_SETTINGS if key not in project_settings]
    if missing:
        raise ValueError(f"settings.json is missing: {', '.join(missing)}")
    if not isinstance(project_settings["symbols"], list) or not project_settings["symbols"]:
        raise ValueError("settings.json 'symbols' must be a non-empty list")
    if project_settings["pip_size"] <= 0:
        raise ValueError("settings.json 'pip_size' must be greater than 0")


# Function to get MT5 login details. Environment variables take priority over settings.json so that
# credentials never need to be committed to the repository.
def get_credentials(project_settings):
    return {
        "username": os.environ.get("MT5_LOGIN") or project_settings.get("username", ""),
        "password": os.environ.get("MT5_PASSWORD") or project_settings.get("password", ""),
        "server": os.environ.get("MT5_SERVER") or project_settings.get("server", ""),
        "path": os.environ.get("MT5_PATH") or project_settings.get("mt5Pathway", ""),
    }


# Main function
if __name__ == '__main__':
    # Set up the import filepath
    import_filepath = "settings.json"
    # Import project settings
    project_settings = get_project_settings(import_filepath)
    # Start MT5
    credentials = get_credentials(project_settings)
    if not credentials["username"] or not credentials["password"]:
        raise SystemExit("Set MT5_LOGIN and MT5_PASSWORD (see README) before starting the bot")
    mt5_interface.start_mt5(username=credentials["username"], password=credentials["password"],
                            server=credentials["server"], path=credentials["path"])
    # Initialize symbols
    mt5_interface.initialize_symbols(project_settings["symbols"])
    # Select symbol to run strategy on
    symbol_for_strategy = project_settings['symbols'][0]
    # Set up a previous time variable
    previous_time = 0
    # Set up a current time variable
    current_time = 0
    # Start a while loop to poll MT5
    while True:
        # Retrieve the current candle data
        candle_data = mt5_interface.query_historic_data(symbol=symbol_for_strategy,
                                                        timeframe=project_settings['timeframe'], number_of_candles=1)
        # Extract the time of the newest candle
        current_time = candle_data[-1]['time']
        # Compare against previous time
        if current_time != previous_time:
            # Notify user
            print("New Candle")
            # Update previous time
            previous_time = current_time
            # Retrieve previous orders
            orders = mt5_interface.get_open_orders()
            # Cancel orders
            for order in orders:
                mt5_interface.cancel_order(order)
            # Start strategy one on selected symbol
            strategy.strategy_one(symbol=symbol_for_strategy, timeframe=project_settings['timeframe'],
                                  pip_size=project_settings['pip_size'],
                                  volume=project_settings.get('volume', 0.1))
        else:
            # Get positions
            positions = mt5_interface.get_open_positions()
            # Pass positions to update_trailing_stop
            for position in positions:
                strategy.update_trailing_stop(position=position,
                                              trailing_stop_pips=project_settings.get('trailing_stop_pips', 10),
                                              pip_size=project_settings['pip_size'])
        time.sleep(0.1)
