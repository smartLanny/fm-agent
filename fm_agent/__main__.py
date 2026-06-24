"""fm-agent CLI."""

import argparse


def main():
    parser = argparse.ArgumentParser(prog="fm-agent", description="Apple Foundation Models API proxy")
    sub = parser.add_subparsers(dest="command")

    p_serve = sub.add_parser("serve", help="Start API server")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=11434)
    p_serve.add_argument("--model", default="system", choices=["system", "pcc"])

    args = parser.parse_args()

    if args.command == "serve":
        from .server import serve
        serve(host=args.host, port=args.port, model=args.model)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
