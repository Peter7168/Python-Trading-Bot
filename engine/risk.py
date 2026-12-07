"""Trade management rules that work the same for every broker."""

BUY, SELL = 0, 1   # Position types (same values MetaTrader 5 uses)


def trailing_stop_update(position, trailing_stop_pips, pip_size):
    """Return (new_stop_loss, new_take_profit) if the stop should trail, otherwise None.

    The stop follows price at a fixed distance and only ever moves in the trade's favour. The take
    profit moves by the same amount so the trade keeps its original target distance.
    """
    distance = trailing_stop_pips * pip_size
    if position.sl == 0 or position.tp == 0:
        return None     # Positions without a stop loss or take profit are not managed by the bot
    if position.type == BUY:
        new_stop = position.price_current - distance
        if new_stop <= position.sl:
            return None
    elif position.type == SELL:
        new_stop = position.price_current + distance
        if new_stop >= position.sl:
            return None
    else:
        return None
    return new_stop, position.tp + (new_stop - position.sl)
