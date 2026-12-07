# Automated Python Trading Bot

**Overview**

This Python trading bot integrates with MetaTrader 5 API to automate trading decisions based on real-time forex data.

**Features**

- **Real-time Data**: Fetches real-time forex data using MetaTrader 5 API.
- **Automated Decisions**: Processes data and makes trading decisions automatically, based off multiple adjustable parameters and conditions.
- **Customizable Strategies**: Supports multiple trading strategies and indicators.

**Setup**

MT5 login details are read from environment variables so they never need to be committed:

```
set MT5_LOGIN=12345678
set MT5_PASSWORD=your-password
set MT5_SERVER=MetaQuotes-Demo
set MT5_PATH=C:\Program Files\MetaTrader 5\terminal64.exe   (optional)
```

If a variable is not set, the matching value in `settings.json` is used instead. Do not put a real password in `settings.json`.

Lot size (`volume`) and trailing stop distance (`trailing_stop_pips`) are set in `settings.json`.

**Tests**

```
pip install -r requirements.txt
python -m pytest tests
```

The tests use a fake MetaTrader5 module, so they run without the MT5 terminal (and on macOS/Linux).
