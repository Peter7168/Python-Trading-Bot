# Python Trading Bot

[![Tests and Windows build](https://github.com/Peter7168/Python-Trading-Bot/actions/workflows/build.yml/badge.svg)](https://github.com/Peter7168/Python-Trading-Bot/actions/workflows/build.yml)

An automated forex trading bot for **MetaTrader 5**, with an **AI trade scorer** that rates every signal before it's placed and a **web trading desk** where you pick a strategy, start the bot and review performance.

![Trade view: strategy picker, AI filter and live AI-scored signals](docs/trade.png)

## What it does

- **Pluggable strategies.** Four strategies are included: Two-Candle Breakout, EMA Crossover, RSI Reversion and Bollinger Breakout. To add your own, write one class and register it.
- **AI trade scoring.** Before an order is sent, a model scores the setup from 0 to 100 using trend, momentum, RSI headroom, volatility, reward-to-risk and other features. Trades below your minimum score are skipped, and the UI shows what pushed each score up or down.
- **Train it on your own data.** `python -m ai.train` backtests every strategy on your history, labels each trade a win or a loss, fits the model and reports how it does on data it hasn't seen.
- **Web trading desk.** Choose a strategy, connect to MT5 (or paper trading), start and stop the bot, change the AI threshold while it runs, and watch signals, positions and activity live.
- **Performance dashboard.** Net P&L, win rate, profit factor, drawdown, trades per day, monthly results, and a side-by-side comparison of every strategy over 1 month to 3 years.
- **Paper trading.** A built-in market simulator, so you can try everything with no account, including on macOS and Linux.
- **Backtester.** Replays any strategy bar by bar with the same rules the live bot uses.

![Performance view: KPIs, equity curve, trades per day, monthly P&L and strategy comparison](docs/performance.png)

> The performance dashboard currently shows **sample data** (`web/demo_data.py`), clearly labelled in the UI, until your MT5 trade history is wired in.

## Download the demo (Windows)

Get **TradingDesk.exe** from the [latest release](https://github.com/Peter7168/Python-Trading-Bot/releases/latest) and double-click it. No Python or install is needed. Your browser opens the app; choose **Paper trading** and press **Start trading**. Because the exe isn't code-signed, Windows may warn you first: click **More info**, then **Run anyway**.

## Quick start (from source)

```bash
pip install -r requirements.txt
python dashboard.py
```

The trading desk opens at <http://127.0.0.1:8050>. Choose **Paper trading** to try it right away.

### Connecting MetaTrader 5

The `MetaTrader5` Python package only runs on **Windows** with the MT5 terminal installed. Your login is read from environment variables, so it never needs to be written into a file:

```bat
set MT5_LOGIN=12345678
set MT5_PASSWORD=your-password
set MT5_SERVER=MetaQuotes-Demo
set MT5_PATH=C:\Program Files\MetaTrader 5\terminal64.exe   (optional)
python dashboard.py
```

Then pick **MetaTrader 5** in the trade view. You can also leave the variables unset and type your account number, password and server into the trade view; the password is used for that session only and never saved. Try a demo account first.

### Running without the UI

```bash
python main.py                          # strategy and symbol from settings.json
python main.py --strategy rsi_reversion --symbol EURUSD
python main.py --paper                  # simulated prices
python main.py --no-ai                  # take every signal
```

## How a trade happens

1. When a candle closes, the selected strategy looks at the **completed** candles and may propose a trade (direction, entry, stop loss, take profit).
2. The AI scorer turns the market context and the proposed trade into features and estimates the chance of hitting the target before the stop.
3. If the score is at or above `ai_min_score`, the order is sent. Otherwise it's logged as skipped.
   Approved trades are also blocked if the open-position limit or the daily loss limit has been hit.
4. Stop orders that haven't filled are cancelled at the next candle. Open positions get a trailing stop.

## Strategies

| Key | Name | Idea | Exits |
|---|---|---|---|
| `two_candle` | Two-Candle Breakout | Two candles of the same colour: stop order 1 pip beyond the last candle | Stop past the other end of the candle, 2:1 target |
| `ma_crossover` | EMA Crossover | 9 EMA crosses the 21 EMA | 1.5 ATR stop, 3 ATR target |
| `rsi_reversion` | RSI Reversion | RSI(14) recovers from below 30 or falls back from above 70 | 1.2 ATR stop, 2 ATR target |
| `bollinger_breakout` | Bollinger Breakout | Close outside the 20, 2σ bands: stop order beyond the candle | Middle band stop, 2:1 target |

To add a strategy, subclass `strategies.base.Strategy`, implement `generate_signal(candles, pip_size)` to return a `Signal` or `None`, and add the class to `STRATEGIES` in `strategies/__init__.py`. It then shows up in the UI, the backtester and AI training.

## The AI trade scorer

The scorer is a logistic regression (`ai/model.py`) over eight features (`ai/features.py`). Each feature is adjusted for direction, so a positive value always supports the trade:

| Feature | Meaning |
|---|---|
| Trend alignment | Distance from the 50 EMA, in ATRs |
| Momentum | Move over the last 10 candles, in ATRs |
| RSI headroom | Distance from the overbought/oversold level the trade runs into |
| Volatility regime | 14-period ATR compared with 50-period ATR |
| Reward to risk | Target distance ÷ stop distance |
| Stop size | Stop distance in ATRs |
| Last candle push | How strongly the last candle closed in the trade's direction |
| Range position | Where price sits in the last 20 candles' range |

The bot ships with hand-set starting weights. To fit the model to your market:

```bash
python -m ai.train --mt5 --symbol USDJPY.a --timeframe M30 --bars 20000 --pip-size 0.01
# or from a CSV with time, open, high, low, close columns
python -m ai.train --csv EURUSD_M30.csv --pip-size 0.0001
```

Training prints hold-out accuracy, AUC, and the win rate of trades the model would approve compared with all trades. It then saves `ai/model.json`, which the bot loads automatically. Retrain when you change symbol or timeframe.

## Configuration

`settings.json` holds the defaults the UI starts with:

| Setting | Default | Meaning |
|---|---|---|
| `symbols` | `["USDJPY.a"]` | Symbols to enable; the first is traded |
| `timeframe` | `M30` | Candle timeframe (M1 to MN1) |
| `pip_size` | `0.01` | Price size of one pip (0.0001 for most non-JPY pairs) |
| `strategy` | `two_candle` | Default strategy key |
| `volume` | `0.1` | Lot size per trade |
| `trailing_stop_pips` | `10` | Trailing stop distance |
| `ai_enabled` | `true` | Score signals before trading |
| `ai_min_score` | `55` | Minimum AI score to take a trade |
| `max_open_positions` | `3` | No new trades while this many positions are open (0 = no limit) |
| `daily_loss_limit_pct` | `3.0` | No new trades once equity is this % below where it started the UTC day (0 = off) |

Leave `username` and `password` empty and use the environment variables above.

## Project layout

```
dashboard.py          Start the web UI (what TradingDesk.exe runs)
paths.py              Bundled vs user-editable file locations (source and exe)
packaging/            PyInstaller spec, icon and release notes
main.py               Command-line bot
config.py             Settings and credentials
mt5_interface.py      MetaTrader 5 calls
indicators.py         EMA, RSI, ATR, Bollinger Bands
backtest.py           Bar-by-bar backtester
strategies/           Strategy base class and the four strategies
ai/                   Features, scoring model, training CLI, starting weights
engine/               Trading loop, MT5 and paper brokers, trailing stop
web/                  Flask API, sample dashboard data, UI (HTML, CSS, SVG charts)
tests/                Unit tests (run without MT5)
```

## Building the exe

GitHub Actions (`.github/workflows/build.yml`) runs the tests on every push. It then builds `TradingDesk.exe` on Windows with PyInstaller and smoke-tests it: it starts the exe, loads the UI, and runs a paper bot. Pushing a `v*` tag attaches the exe to a GitHub release. To build locally on Windows:

```bat
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --clean packaging/TradingDesk.spec
```

## Tests

```bash
python -m pytest tests
```

The tests replace MetaTrader 5 with a fake module, so they run on any OS.

## Disclaimer

This is a personal project for learning and experimentation, not financial advice. Trading forex is risky, and the AI score is an estimate, not a guarantee. Test on a demo account before risking real money.
