"""Start the trading desk web UI.

    python dashboard.py              # http://127.0.0.1:8050
    python dashboard.py --port 9000 --no-browser
"""
import argparse
import threading
import webbrowser

from web.app import create_app


def main():
    parser = argparse.ArgumentParser(description="Trading desk web UI")
    parser.add_argument("--port", type=int, default=8050)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}"
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    print(f"Trading desk running at {url} (Ctrl+C to stop)")
    # Bound to localhost only: the UI can place real trades, so it should not be reachable from the network
    create_app().run(host="127.0.0.1", port=args.port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
