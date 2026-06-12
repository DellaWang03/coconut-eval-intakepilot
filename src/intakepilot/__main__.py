from __future__ import annotations

import argparse


def main() -> None:
    parser = argparse.ArgumentParser(description="IntakePilot desktop archive planner.")
    parser.add_argument("--cli", action="store_true", help="Run legacy CLI summary")
    parser.add_argument("inbox", nargs="?", help="Inbox folder (CLI mode)")
    parser.add_argument("clients_csv", nargs="?", help="Clients CSV (CLI mode)")
    args = parser.parse_args()

    if args.cli:
        if not args.inbox or not args.clients_csv:
            parser.error("CLI mode requires inbox and clients_csv arguments")
        from .planner import scan_inbox, summarize_by_client

        records = scan_inbox(args.inbox, args.clients_csv)
        summary = summarize_by_client(records)
        print("client_code,total,ready,conflict,expired,unknown_client,bad_name")
        for row in summary:
            print(
                f"{row['client_code']},{row['total']},"
                f"{row['ready']},{row['conflict']},{row['expired']},"
                f"{row['unknown_client']},{row['bad_name']}"
            )
    else:
        from .gui import run

        run()


if __name__ == "__main__":
    main()
