#!/usr/bin/env python3
"""
U.L.T.R.O.N. Project — Desktop Launcher
Run `ultron` anywhere in Terminal to launch the full crimson neural interface.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import get_elevenlabs_api_key, get_groq_api_key, save_env_vars


def main():
    parser = argparse.ArgumentParser(description="U.L.T.R.O.N. — Desktop AI Command Center")
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--no-open", action="store_true")
    parser.add_argument("--set-groq", type=str, default=None, metavar="KEY")
    parser.add_argument("--set-elevenlabs", type=str, default=None, metavar="KEY")
    args = parser.parse_args()

    if args.set_groq:
        save_env_vars({"GROQ_API_KEY": args.set_groq.strip()})
        print("  ✔ Saved GROQ_API_KEY to ~/.ultron/.env")
        return
    if args.set_elevenlabs:
        save_env_vars({"ELEVENLABS_API_KEY": args.set_elevenlabs.strip()})
        print("  ✔ Saved ELEVENLABS_API_KEY to ~/.ultron/.env")
        return

    from web_app import run_server
    run_server(port=args.port, open_browser=not args.no_open)


if __name__ == "__main__":
    main()
