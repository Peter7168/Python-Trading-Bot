"""Start the Trading Desk web UI (this is also what TradingDesk.exe runs).

    python dashboard.py              # opens http://127.0.0.1:8050 (or the next free port)
    python dashboard.py --port 9000 --no-browser
"""
import argparse
import logging
import os
import socket
import sys
import threading
import webbrowser


def find_port(preferred):
    """Use the preferred port if it's free, otherwise let the OS pick one."""
    for port in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return sock.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("No free port available")


def main():
    parser = argparse.ArgumentParser(description="Trading Desk web UI")
    parser.add_argument("--port", type=int, default=8050)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    if os.name == "nt":
        os.system("title Trading Desk")
    from web.app import create_app   # imported here so the banner shows quickly in the .exe
    port = find_port(args.port)
    url = f"http://127.0.0.1:{port}"
    print("\n  Trading Desk is running")
    print(f"  Open {url} in your browser if it doesn't open by itself.")
    print("  Close this window (or press Ctrl+C) to stop the app and the bot.\n")
    if not args.no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    logging.getLogger("werkzeug").setLevel(logging.WARNING)   # keep the console readable
    # Bound to localhost only: the UI can place real trades, so it must not be reachable from the network
    try:
        create_app().run(host="127.0.0.1", port=port, debug=False, threaded=True)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
