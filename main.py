"""Run the trading bot from the command line (use dashboard.py for the web interface).

    python main.py                         # strategy and symbol from settings.json, MetaTrader 5
    python main.py --strategy rsi_reversion
    python main.py --paper                 # simulated prices, no MT5 needed
    python main.py --no-ai                 # take every signal without AI scoring
"""
import argparse
import time

import config
from ai import load_scorer
from engine import TradingEngine, MT5Broker, PaperBroker
from strategies import STRATEGIES, get_strategy

# Kept so older imports of main.get_project_settings / main.get_credentials keep working
get_project_settings = config.get_project_settings
get_credentials = config.get_credentials


def build_engine(settings, strategy_key=None, paper=False, ai_enabled=None, symbol=None):
    symbol = symbol or settings["symbols"][0]
    broker = (PaperBroker(timeframe=settings["timeframe"]) if paper
              else MT5Broker.from_environment(settings))
    return TradingEngine(
        broker=broker,
        strategy=get_strategy(strategy_key or settings["strategy"]),
        scorer=load_scorer(),
        symbol=symbol,
        timeframe=settings["timeframe"],
        pip_size=settings["pip_size"],
        volume=settings["volume"],
        ai_enabled=settings["ai_enabled"] if ai_enabled is None else ai_enabled,
        min_score=settings["ai_min_score"],
        trailing_stop_pips=settings["trailing_stop_pips"],
        max_open_positions=settings["max_open_positions"],
        daily_loss_limit_pct=settings["daily_loss_limit_pct"],
    )


def main():
    parser = argparse.ArgumentParser(description="MT5 trading bot")
    parser.add_argument("--strategy", choices=list(STRATEGIES))
    parser.add_argument("--symbol")
    parser.add_argument("--paper", action="store_true", help="Trade simulated prices instead of MT5")
    parser.add_argument("--no-ai", action="store_true", help="Take every signal without AI scoring")
    args = parser.parse_args()

    settings = config.get_project_settings()
    engine = build_engine(settings, args.strategy, args.paper, False if args.no_ai else None, args.symbol)
    engine.start()
    shown = 0
    try:
        while engine.running:
            events = list(engine.events)
            for event in reversed(events[:len(events) - shown] if len(events) > shown else []):
                print(f"{event['time']}  {event['kind']:<6}  {event['message']}")
            shown = len(events)
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        engine.stop()


if __name__ == '__main__':
    main()
