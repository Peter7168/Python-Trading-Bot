"""The trading loop: watch for new candles, ask the strategy for a signal, let the AI score it, and
place the order only if it clears the minimum score. Runs in a background thread so the web UI can
start and stop it."""
import threading
import time
from collections import deque
from datetime import datetime, timezone

from engine.risk import BUY, trailing_stop_update


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class TradingEngine:
    def __init__(self, broker, strategy, scorer, symbol, timeframe, pip_size, volume=0.1, ai_enabled=True,
                 min_score=55.0, trailing_stop_pips=10, poll_seconds=0.5):
        self.broker, self.strategy, self.scorer = broker, strategy, scorer
        self.symbol, self.timeframe, self.pip_size = symbol, timeframe, pip_size
        self.volume, self.ai_enabled, self.min_score = volume, ai_enabled, float(min_score)
        self.trailing_stop_pips, self.poll_seconds = trailing_stop_pips, poll_seconds
        self.events = deque(maxlen=200)
        self.signals = deque(maxlen=50)
        self.last_candle_time = None
        self.started_at = None
        self.error = None
        self.stats = {"signals": 0, "approved": 0, "rejected": 0, "orders": 0}
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    @property
    def candles_needed(self):
        needed = self.strategy.candles_needed
        if self.ai_enabled:
            needed = max(needed, self.scorer.candles_needed)
        return max(needed, 2)

    # ---- lifecycle -----------------------------------------------------------------------------
    def start(self):
        if self.running:
            return
        self.broker.connect([self.symbol])
        self.started_at = _now()
        self.error = None
        self._stop.clear()
        self.log("info", f"Started {self.strategy.name} on {self.symbol} {self.timeframe} ({self.broker.label})")
        self._thread = threading.Thread(target=self._run, name="trading-engine", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=5)
        self._thread = None
        self.log("info", "Stopped")
        try:
            self.broker.shutdown()
        except Exception as exc:   # Shutting down must never raise into the UI
            self.log("error", f"Shutdown problem: {exc}")

    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def _run(self):
        while not self._stop.is_set():
            try:
                self.run_once()
            except Exception as exc:
                self.error = str(exc)
                self.log("error", f"{type(exc).__name__}: {exc}")
                self._stop.wait(5)
            self._stop.wait(self.poll_seconds)

    # ---- one polling step ------------------------------------------------------------------------
    def run_once(self):
        candles = self.broker.get_candles(self.symbol, self.timeframe, self.candles_needed + 1)
        forming_time = candles["time"].iloc[-1]
        if forming_time != self.last_candle_time:
            self.last_candle_time = forming_time
            self.on_new_candle(candles.iloc[:-1].reset_index(drop=True))
        else:
            self.manage_positions()

    def on_new_candle(self, completed):
        # Pending stop orders are only valid for one candle
        self.broker.cancel_pending(self.symbol)
        signal = self.strategy.generate_signal(completed, self.pip_size)
        if signal is None:
            return None
        self.stats["signals"] += 1
        result = None
        if self.ai_enabled:
            result = self.scorer.score(completed.tail(self.scorer.candles_needed), signal, self.min_score)
        take = result is None or result.approved
        record = {
            "time": _now(),
            "symbol": self.symbol,
            "strategy": self.strategy.name,
            "signal": {k: (round(v, 5) if isinstance(v, float) else v) for k, v in signal.to_dict().items()},
            "ai": result.to_dict() if result else None,
            "decision": "taken" if take else "skipped",
            "order": None,
        }
        if take:
            self.stats["approved"] += 1
            order = self.broker.place_order(signal, self.symbol, self.volume, self._comment(result))
            record["order"] = order
            if order["ok"]:
                self.stats["orders"] += 1
            score_text = f" (AI {result.score:.0f})" if result else ""
            side = "Buy" if signal.is_buy else "Sell"
            kind = f"{side} stop" if signal.order_type.endswith("_STOP") else f"Market {side.lower()}"
            self.log("order" if order["ok"] else "error",
                     f"{kind} at {signal.entry:.5g}{score_text}: {order['message']}")
        else:
            self.stats["rejected"] += 1
            self.log("signal", f"Skipped {signal.direction.lower()} signal, AI score {result.score:.0f} is below "
                               f"{self.min_score:.0f}")
        with self._lock:
            self.signals.appendleft(record)
        return record

    def manage_positions(self):
        for position in self.broker.get_positions(self.symbol):
            update = trailing_stop_update(position, self.trailing_stop_pips, self.pip_size, min_step=self.pip_size)
            if update:
                if self.broker.modify_position(position, *update):
                    self.log("info", f"Trailed stop on #{position.ticket} to {update[0]:.5g}")

    # ---- reporting -------------------------------------------------------------------------------
    def _comment(self, result):
        tag = self.strategy.key[:12]
        return f"{tag} AI{result.score:.0f}" if result else tag

    def log(self, kind, message):
        with self._lock:
            self.events.appendleft({"time": _now(), "kind": kind, "message": message})

    def status(self):
        positions = []
        try:
            for p in self.broker.get_positions(self.symbol) if self.started_at else []:
                positions.append({"ticket": p.ticket, "symbol": p.symbol,
                                  "direction": "BUY" if p.type == BUY else "SELL", "volume": p.volume,
                                  "open": p.price_open, "current": p.price_current, "sl": p.sl, "tp": p.tp,
                                  "profit": round(p.profit, 2)})
            account = self.broker.account_info() if self.started_at else None
        except Exception as exc:
            account, self.error = None, str(exc)
        with self._lock:
            return {
                "running": self.running,
                "broker": self.broker.name,
                "broker_label": self.broker.label,
                "strategy": self.strategy.info(),
                "symbol": self.symbol,
                "timeframe": self.timeframe,
                "volume": self.volume,
                "ai_enabled": self.ai_enabled,
                "min_score": self.min_score,
                "started_at": self.started_at,
                "error": self.error,
                "stats": dict(self.stats),
                "account": account,
                "positions": positions,
                "signals": list(self.signals),
                "events": list(self.events)[:60],
                "closed_trades": list(getattr(self.broker, "closed", []))[-20:][::-1],
            }
