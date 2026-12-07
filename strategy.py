import mt5_interface
import pandas
import numpy


def strategy_one(symbol, timeframe, pip_size, volume=0.1):
    # Retrieve the required data from get_and_transform_mt5_data
    data_df = get_and_transform_mt5_data(symbol=symbol, timeframe=timeframe, number_of_candles=2, pip_size=pip_size)
    print(data_df)
    # Pass this to make_decision
    decision = make_decision(data_df)
    print(decision)
    # Pass the decision and dataframe to create_new_order
    create_new_order(decision_outcome=decision, candle_dataframe=data_df, pip_size=pip_size, symbol=symbol,
                     volume=volume)
    return "Completed"


# Function to query last two candles in MetaTrader 5 based upon timeframe
def get_and_transform_mt5_data(symbol, timeframe, number_of_candles, pip_size):
    # Retrieve the raw data from MT5 platform
    raw_data = mt5_interface.query_historic_data(symbol, timeframe, number_of_candles)
    # Transform raw data into Pandas DataFrame
    df_data = pandas.DataFrame(raw_data)
    # Convert the time in seconds into a human readable datetime format
    df_data['time'] = pandas.to_datetime(df_data['time'], unit='s')
    # Calculate if red or green
    df_data['RedOrGreen'] = numpy.where((df_data['open'] < df_data['close']), 'Green', 'Red')
    # Calculate trade_high (high price + 1 pip)
    df_data['trade_high'] = df_data['high'] + pip_size
    # Calculate trade_low (low price - 1 pip)
    df_data['trade_low'] = df_data['low'] - pip_size
    # Calculate the number of pips between trade_high and trade_low
    df_data['pip_distance'] = (df_data['trade_high'] - df_data['trade_low'])/pip_size
    # Return the data frame to the user
    return df_data


# Function to make decisions based on presented dataframe
def make_decision(candle_dataframe):
    first_colour = candle_dataframe.iloc[0]['RedOrGreen']
    second_colour = candle_dataframe.iloc[1]['RedOrGreen']
    # Only trade when both candles are the same colour
    if first_colour != second_colour:
        return "DoNothing"
    if first_colour == "Green":
        return "Green"
    if first_colour == "Red":
        return "Red"
    # Default outcome in case of unforseen error
    return "DoNothing"


# Function to create a new order based upon previous analysis
def create_new_order(decision_outcome, candle_dataframe, pip_size, symbol, volume=0.1):
    # Use the most recent completed candle
    first_row = candle_dataframe.iloc[1]
    # Do nothing if outcome is "DoNothing
    if decision_outcome == "DoNothing":
        return
    elif decision_outcome == "Green":
        # Calculate the order stop_loss (trade_low of previous candle)
        stop_loss = first_row['trade_low']
        # Calculate the order buy_stop (trade_high of previous candle)
        buy_stop = first_row['trade_high']
        # Calculate the order take_profit (2 times the pip distance, added to the buy_stop)
        num_pips = first_row["pip_distance"] * 2 * pip_size  # Convert pip_distance back into price
        take_profit = buy_stop + num_pips
        # Add in an order comment
        comment = "Green Order"
        # Send order to place_order function in mt5_interface.py
        mt5_interface.place_order("BUY_STOP", symbol, volume, buy_stop, stop_loss, take_profit, comment)
        return
    elif decision_outcome == "Red":
        # Calculate the order stop_loss (trade_high of previous candle)
        stop_loss = first_row['trade_high']
        # Calculate the order sell_stop (trade_low of previous candle)
        sell_stop = first_row['trade_low']
        # Calculate the order take_profit (2 times the pip distance, subtracted from the sell_stop)
        num_pips = first_row["pip_distance"] * 2 * pip_size  # Convert pip_distance back into price
        take_profit = sell_stop - num_pips
        # Add in an order comment
        comment = "Red Order"
        # Send order to place_order function in mt5_interface.py
        mt5_interface.place_order("SELL_STOP", symbol, volume, sell_stop, stop_loss, take_profit, comment)
        return


# Function to update trailing stop if needed
def update_trailing_stop(position, trailing_stop_pips, pip_size):
    # Convert trailing_stop_pips into a price distance
    trailing_distance = trailing_stop_pips * pip_size
    current_stop_loss = position.sl
    current_take_profit = position.tp
    current_price = position.price_current
    # Positions without a stop loss or take profit are not managed by this strategy
    if current_stop_loss == 0 or current_take_profit == 0:
        return
    if position.type == mt5_interface.POSITION_TYPE_BUY:
        # Long position: stop loss trails below the current price and only moves up
        new_stop_loss = current_price - trailing_distance
        if new_stop_loss <= current_stop_loss:
            return
    elif position.type == mt5_interface.POSITION_TYPE_SELL:
        # Short position: stop loss trails above the current price and only moves down
        new_stop_loss = current_price + trailing_distance
        if new_stop_loss >= current_stop_loss:
            return
    else:
        return
    # Move the take profit by the same amount as the stop loss
    new_take_profit = current_take_profit + (new_stop_loss - current_stop_loss)
    print(f"Update Stop Loss for {position.symbol}: {current_stop_loss} -> {new_stop_loss}")
    mt5_interface.modify_position(order_number=position.ticket, symbol=position.symbol,
                                  new_stop_loss=new_stop_loss, new_take_profit=new_take_profit)
