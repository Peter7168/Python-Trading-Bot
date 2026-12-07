import MetaTrader5

POSITION_TYPE_BUY = MetaTrader5.POSITION_TYPE_BUY
POSITION_TYPE_SELL = MetaTrader5.POSITION_TYPE_SELL


# Function to start Meta Trader 5 (MT5)
def start_mt5(username, password, server, path):
    # Ensure that all variables are the correct type
    uname = int(username) # Username must be an int
    pword = str(password) # Password must be a string
    trading_server = str(server) # Server must be a string
    filepath = str(path) # Filepath must be a string

    # Only pass a path if a real one was given, otherwise let MT5 find the installed terminal
    init_args = {"login": uname, "password": pword, "server": trading_server}
    if filepath and filepath != "path to mt5.exe":
        init_args["path"] = filepath

    # Attempt to start MT5
    if MetaTrader5.initialize(**init_args):
        print("Trading Bot Starting")
        # Login to MT5
        if MetaTrader5.login(login=uname, password=pword, server=trading_server):
            print("Trading Bot Logged in and Ready to Go!")
            return True
        else:
            raise PermissionError(f"MT5 login failed: {MetaTrader5.last_error()}")
    else:
        raise ConnectionError(f"MT5 initialization failed: {MetaTrader5.last_error()}")


# Function to initialize a symbol on MT5
def initialize_symbols(symbol_array):
    # Get a list of all symbols supported in MT5
    all_symbols = MetaTrader5.symbols_get()
    # Create an array to store all the symbols
    symbol_names = []
    # Add the retrieved symbols to the array
    for symbol in all_symbols:
        symbol_names.append(symbol.name)

    # Check each symbol in symbol_array to ensure it exists
    for provided_symbol in symbol_array:
        if provided_symbol in symbol_names:
            # If it exists, enable
            if MetaTrader5.symbol_select(provided_symbol, True):
                print(f"Symbol {provided_symbol} enabled")
            else:
                raise ValueError(f"Could not enable symbol {provided_symbol}: {MetaTrader5.last_error()}")
        else:
            raise ValueError(f"Symbol {provided_symbol} is not available on this MT5 server")

    # Return true when all symbols enabled
    return True


# Function to get how many decimal places a symbol is priced in (e.g. 3 for USDJPY, 5 for EURUSD)
def get_symbol_digits(symbol):
    info = MetaTrader5.symbol_info(symbol)
    if info is None:
        raise ValueError(f"Unknown symbol: {symbol}")
    return info.digits


# Function to check whether an order_send result was successful
def order_succeeded(order_result):
    return order_result is not None and order_result.retcode == MetaTrader5.TRADE_RETCODE_DONE


# Function to place a trade on MT5. order_type is BUY_STOP, SELL_STOP (pending) or BUY, SELL (market)
def place_order(order_type, symbol, volume, price, stop_loss, take_profit, comment):
    # Round prices to the number of digits the symbol uses
    digits = get_symbol_digits(symbol)
    if order_type in ("BUY", "SELL"):
        # Market orders fill at the current ask (buy) or bid (sell)
        tick = MetaTrader5.symbol_info_tick(symbol)
        if tick is None:
            raise RuntimeError(f"No price for {symbol}: {MetaTrader5.last_error()}")
        price = tick.ask if order_type == "BUY" else tick.bid
        action = MetaTrader5.TRADE_ACTION_DEAL
        filling = MetaTrader5.ORDER_FILLING_IOC
        mt5_type = MetaTrader5.ORDER_TYPE_BUY if order_type == "BUY" else MetaTrader5.ORDER_TYPE_SELL
    elif order_type in ("BUY_STOP", "SELL_STOP"):
        action = MetaTrader5.TRADE_ACTION_PENDING
        filling = MetaTrader5.ORDER_FILLING_RETURN
        mt5_type = MetaTrader5.ORDER_TYPE_BUY_STOP if order_type == "BUY_STOP" else MetaTrader5.ORDER_TYPE_SELL_STOP
    else:
        raise ValueError(f"Unknown order type: {order_type}")
    # Create the request
    request = {
        "action": action,
        "symbol": symbol,
        "volume": volume,
        "type": mt5_type,
        "price": round(price, digits),
        "sl": round(stop_loss, digits),
        "tp": round(take_profit, digits),
        "type_filling": filling,
        "type_time": MetaTrader5.ORDER_TIME_GTC,
        "comment": comment
    }
    # Send the order to MT5
    order_result = MetaTrader5.order_send(request)
    # Notify based on return outcomes
    if order_succeeded(order_result):
        print(f"Order for {symbol} successful")
    else:
        print(f"Error placing order. Details: {order_result}, last error: {MetaTrader5.last_error()}")
    return order_result


# Function to cancel an order
def cancel_order(order_number):
    # Create the request
    request = {
        "action": MetaTrader5.TRADE_ACTION_REMOVE,
        "order": order_number,
        "comment": "Order Removed"
    }
    # Send order to MT5
    order_result = MetaTrader5.order_send(request)
    return order_result


# Function to modify an open position
def modify_position(order_number, symbol, new_stop_loss, new_take_profit):
    digits = get_symbol_digits(symbol)
    # Create the request
    request = {
        "action": MetaTrader5.TRADE_ACTION_SLTP,
        "symbol": symbol,
        "sl": round(new_stop_loss, digits),
        "tp": round(new_take_profit, digits),
        "position": order_number
    }
    # Send order to MT5
    order_result = MetaTrader5.order_send(request)
    return order_succeeded(order_result)


# Function to convert a timeframe string in MetaTrader 5 friendly format
def set_query_timeframe(timeframe):
    # Implement a Pseudo Switch statement. Note that Python 3.10 implements match / case but have kept it this way for
    # backwards integration
    if timeframe == "M1":
        return MetaTrader5.TIMEFRAME_M1
    elif timeframe == "M2":
        return MetaTrader5.TIMEFRAME_M2
    elif timeframe == "M3":
        return MetaTrader5.TIMEFRAME_M3
    elif timeframe == "M4":
        return MetaTrader5.TIMEFRAME_M4
    elif timeframe == "M5":
        return MetaTrader5.TIMEFRAME_M5
    elif timeframe == "M6":
        return MetaTrader5.TIMEFRAME_M6
    elif timeframe == "M10":
        return MetaTrader5.TIMEFRAME_M10
    elif timeframe == "M12":
        return MetaTrader5.TIMEFRAME_M12
    elif timeframe == "M15":
        return MetaTrader5.TIMEFRAME_M15
    elif timeframe == "M20":
        return MetaTrader5.TIMEFRAME_M20
    elif timeframe == "M30":
        return MetaTrader5.TIMEFRAME_M30
    elif timeframe == "H1":
        return MetaTrader5.TIMEFRAME_H1
    elif timeframe == "H2":
        return MetaTrader5.TIMEFRAME_H2
    elif timeframe == "H3":
        return MetaTrader5.TIMEFRAME_H3
    elif timeframe == "H4":
        return MetaTrader5.TIMEFRAME_H4
    elif timeframe == "H6":
        return MetaTrader5.TIMEFRAME_H6
    elif timeframe == "H8":
        return MetaTrader5.TIMEFRAME_H8
    elif timeframe == "H12":
        return MetaTrader5.TIMEFRAME_H12
    elif timeframe == "D1":
        return MetaTrader5.TIMEFRAME_D1
    elif timeframe == "W1":
        return MetaTrader5.TIMEFRAME_W1
    elif timeframe == "MN1":
        return MetaTrader5.TIMEFRAME_MN1


# Function to query previous candlestick data from MT5
def query_historic_data(symbol, timeframe, number_of_candles):
    # Convert the timeframe into an MT5 friendly format
    mt5_timeframe = set_query_timeframe(timeframe)
    if mt5_timeframe is None:
        raise ValueError(f"Unsupported timeframe: {timeframe}")
    # Retrieve data from MT5 (oldest candle first, newest candle last)
    rates = MetaTrader5.copy_rates_from_pos(symbol, mt5_timeframe, 0, number_of_candles)
    if rates is None or len(rates) == 0:
        raise RuntimeError(f"No candle data for {symbol}: {MetaTrader5.last_error()}")
    return rates


# Function to retrieve all open orders from MT5, optionally for one symbol
def get_open_orders(symbol=None):
    orders = MetaTrader5.orders_get(symbol=symbol) if symbol else MetaTrader5.orders_get()
    if orders is None:
        return []
    return [order.ticket for order in orders]


# Function to retrieve all open positions, optionally for one symbol
def get_open_positions(symbol=None):
    # Get position objects
    positions = MetaTrader5.positions_get(symbol=symbol) if symbol else MetaTrader5.positions_get()
    # Return position objects
    return positions if positions is not None else []

# Function to get account balance and equity
def get_account_info():
    info = MetaTrader5.account_info()
    if info is None:
        return None
    return {"balance": info.balance, "equity": info.equity, "profit": info.profit, "currency": info.currency}


# Function to close the connection to MT5
def shutdown():
    MetaTrader5.shutdown()
