"""Broker connections the trading engine can use.

MT5Broker trades a real (or demo) MetaTrader 5 account through mt5_interface.
PaperBroker simulates prices and fills in memory, so the bot and dashboard can be tried anywhere,
including on macOS and Linux where the MetaTrader5 package is not available.
"""
import itertools
import math
import random
import time
from types import SimpleNamespace

import pandas

from engine.risk import BUY, SELL

TIMEFRAME_SECONDS = {"M1": 60, "M2": 120, "M3": 180, "M4": 240, "M5": 300, "M6": 360, "M10": 600, "M12": 720,
                     "M15": 900, "M20": 1200, "M30": 1800, "H1": 3600, "H2": 7200, "H3": 10800, "H4": 14400,
                     "H6": 21600, "H8": 28800, "H12": 43200, "D1": 86400, "W1": 604800, "MN1": 2592000}


class MT5Broker:
    name = "mt5"
    label = "MetaTrader 5"

    def __init__(self, login, password, server, path=""):
        self.login, self.password, self.server, self.path = login, password, server, path

    @classmethod
    def from_environment(cls, settings=None):
        import config
        credentials = config.get_credentials(settings or {})
        if not credentials["username"] or not credentials["password"]:
            raise RuntimeError("Set MT5_LOGIN and MT5_PASSWORD (see README) to connect to MetaTrader 5")
        return cls(credentials["username"], credentials["password"], credentials["server"], credentials["path"])

    def connect(self, symbols):
        import mt5_interface
        self._mt5 = mt5_interface
        mt5_interface.start_mt5(self.login, self.password, self.server, self.path)
        mt5_interface.initialize_symbols(symbols)

    def get_candles(self, symbol, timeframe, count):
        rates = self._mt5.query_historic_data(symbol, timeframe, count)
        return pandas.DataFrame(rates)[["time", "open", "high", "low", "close"]]

    def place_order(self, signal, symbol, volume, comment):
        result = self._mt5.place_order(signal.order_type, symbol, volume, signal.entry, signal.stop_loss,
                                       signal.take_profit, comment)
        ok = self._mt5.order_succeeded(result)
        return {"ok": ok, "ticket": getattr(result, "order", None),
                "message": "Order placed" if ok else f"MT5 rejected the order: {getattr(result, 'comment', result)}"}

    def cancel_pending(self, symbol):
        for ticket in self._mt5.get_open_orders(symbol):
            self._mt5.cancel_order(ticket)

    def get_positions(self, symbol=None):
        return list(self._mt5.get_open_positions(symbol))

    def get_pending(self, symbol=None):
        import MetaTrader5
        orders = MetaTrader5.orders_get(symbol=symbol) if symbol else MetaTrader5.orders_get()
        return [{"ticket": o.ticket, "direction": "BUY" if o.type in (MetaTrader5.ORDER_TYPE_BUY_STOP,
                 getattr(MetaTrader5, "ORDER_TYPE_BUY_LIMIT", -1)) else "SELL",
                 "entry": o.price_open, "sl": o.sl, "tp": o.tp} for o in orders or []]

    def modify_position(self, position, stop_loss, take_profit):
        return self._mt5.modify_position(position.ticket, position.symbol, stop_loss, take_profit)

    def account_info(self):
        return self._mt5.get_account_info()

    def shutdown(self):
        self._mt5.shutdown()


class PaperBroker:
    """Simulated market for trying the bot without risking money.

    Prices follow a random walk with drifting trends. One candle closes every `seconds_per_candle`
    real seconds, so a demo run produces signals quickly.
    """
    name = "paper"
    label = "Paper trading"

    def __init__(self, start_price=150.0, seconds_per_candle=6, tick_seconds=0.25, volatility=0.00022,
                 balance=10_000.0, contract_size=1_000, history=300, timeframe="M30", seed=None):
        self.random = random.Random(seed)
        self.start_price, self.volatility = start_price, volatility
        self.seconds_per_candle, self.tick_seconds = seconds_per_candle, tick_seconds
        self.balance, self.contract_size, self.history = balance, contract_size, history
        self.timeframe = timeframe
        self.markets, self.pending, self.positions, self.closed = {}, {}, {}, []
        self.tickets = itertools.count(1001)
        self.clock = time.monotonic

    # ---- market simulation ---------------------------------------------------------------------
    def connect(self, symbols):
        for symbol in symbols:
            self._market(symbol)

    def _market(self, symbol):
        if symbol not in self.markets:
            step = TIMEFRAME_SECONDS.get(self.timeframe, 1800)
            start = int(time.time()) // step * step - self.history * step
            market = SimpleNamespace(price=self.start_price, drift=0.0, candles=[], step=step,
                                     next_time=start, last_tick=self.clock(), ticks_in_candle=0)
            self.markets[symbol] = market
            for _ in range(self.history):
                self._open_candle(market)
                for _ in range(int(self.seconds_per_candle / self.tick_seconds)):
                    self._tick(market)
            self._open_candle(market)
        return self.markets[symbol]

    def _open_candle(self, market):
        market.candles.append({"time": market.next_time, "open": market.price, "high": market.price,
                               "low": market.price, "close": market.price})
        market.next_time += market.step
        market.ticks_in_candle = 0

    def _tick(self, market):
        if self.random.random() < 0.01:
            market.drift = self.random.gauss(0, self.volatility * 0.06)
        market.price *= math.exp(market.drift + self.random.gauss(0, self.volatility))
        candle = market.candles[-1]
        candle["close"] = market.price
        candle["high"] = max(candle["high"], market.price)
        candle["low"] = min(candle["low"], market.price)
        market.ticks_in_candle += 1

    def _advance(self, symbol):
        market = self._market(symbol)
        ticks = min(int((self.clock() - market.last_tick) / self.tick_seconds), 2000)
        ticks_per_candle = int(self.seconds_per_candle / self.tick_seconds)
        for _ in range(ticks):
            if market.ticks_in_candle >= ticks_per_candle:
                self._open_candle(market)
            self._tick(market)
            self._check_orders(symbol, market.price)
        market.last_tick += ticks * self.tick_seconds
        return market

    # ---- orders ----------------------------------------------------------------------------------
    def _check_orders(self, symbol, price):
        for ticket, order in list(self.pending.items()):
            if order["symbol"] != symbol:
                continue
            signal = order["signal"]
            if (signal.is_buy and price >= signal.entry) or (not signal.is_buy and price <= signal.entry):
                del self.pending[ticket]
                self._open_position(ticket, order, signal.entry)
        for ticket, position in list(self.positions.items()):
            if position.symbol != symbol:
                continue
            position.price_current = price
            position.profit = self._profit(position, price)
            buy = position.type == BUY
            if (buy and price <= position.sl) or (not buy and price >= position.sl):
                self._close(ticket, position.sl, "Stop loss")
            elif (buy and price >= position.tp) or (not buy and price <= position.tp):
                self._close(ticket, position.tp, "Take profit")

    def _open_position(self, ticket, order, price):
        signal = order["signal"]
        self.positions[ticket] = SimpleNamespace(
            ticket=ticket, symbol=order["symbol"], type=BUY if signal.is_buy else SELL, volume=order["volume"],
            price_open=price, price_current=price, sl=signal.stop_loss, tp=signal.take_profit, profit=0.0,
            comment=order["comment"], time=int(time.time()))

    def _profit(self, position, price):
        move = price - position.price_open if position.type == BUY else position.price_open - price
        return move * position.volume * self.contract_size

    def _close(self, ticket, price, reason):
        position = self.positions.pop(ticket)
        profit = self._profit(position, price)
        self.balance += profit
        self.closed.append({"ticket": ticket, "symbol": position.symbol,
                            "direction": "BUY" if position.type == BUY else "SELL", "open": position.price_open,
                            "close": float(price), "profit": round(float(profit), 2), "reason": reason, "time": int(time.time())})

    # ---- broker interface ------------------------------------------------------------------------
    def get_candles(self, symbol, timeframe, count):
        market = self._advance(symbol)
        return pandas.DataFrame(market.candles[-count:])

    def place_order(self, signal, symbol, volume, comment):
        ticket = next(self.tickets)
        order = {"signal": signal, "symbol": symbol, "volume": volume, "comment": comment}
        if signal.order_type in ("BUY", "SELL"):
            self._open_position(ticket, order, self._market(symbol).price)
            return {"ok": True, "ticket": ticket, "message": "Filled at market"}
        self.pending[ticket] = order
        return {"ok": True, "ticket": ticket, "message": "Stop order placed"}

    def cancel_pending(self, symbol):
        for ticket in [t for t, o in self.pending.items() if o["symbol"] == symbol]:
            del self.pending[ticket]

    def get_positions(self, symbol=None):
        return [p for p in self.positions.values() if symbol is None or p.symbol == symbol]

    def get_pending(self, symbol=None):
        return [{"ticket": t, "direction": o["signal"].direction, "entry": float(o["signal"].entry),
                 "sl": float(o["signal"].stop_loss), "tp": float(o["signal"].take_profit)}
                for t, o in self.pending.items() if symbol is None or o["symbol"] == symbol]

    def modify_position(self, position, stop_loss, take_profit):
        position.sl, position.tp = stop_loss, take_profit
        return True

    def account_info(self):
        floating = sum(p.profit for p in self.positions.values())
        return {"balance": round(float(self.balance), 2), "equity": round(float(self.balance + floating), 2),
                "profit": round(float(floating), 2), "currency": "USD"}

    def shutdown(self):
        pass
