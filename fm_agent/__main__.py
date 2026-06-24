"""FM Agent - CLI entry point."""

import argparse
import json
import sys
import os

# Add parent dir so fm_agent is importable
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    parser = argparse.ArgumentParser(
        prog="fm-agent",
        description="Agent framework powered by Apple Foundation Models",
    )
    sub = parser.add_subparsers(dest="command")

    # serve
    p_serve = sub.add_parser("serve", help="Start OpenAI-compatible API server")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=11434)
    p_serve.add_argument("--model", default="system", choices=["system", "pcc"])

    # chat
    p_chat = sub.add_parser("chat", help="Interactive chat with tools")
    p_chat.add_argument("--model", default="system", choices=["system", "pcc"])
    p_chat.add_argument("--max-iterations", type=int, default=10)
    p_chat.add_argument("-i", "--instructions", default=None)

    # ask
    p_ask = sub.add_parser("ask", help="Single question (one-shot agent)")
    p_ask.add_argument("question", help="Question to ask")
    p_ask.add_argument("--model", default="system", choices=["system", "pcc"])
    p_ask.add_argument("--max-iterations", type=int, default=5)

    # tools
    sub.add_parser("tools", help="List available tools")

    args = parser.parse_args()

    if args.command == "serve":
        from .server import serve
        serve(host=args.host, port=args.port, model=args.model)

    elif args.command == "chat":
        from .agent import FMAgent
        agent = FMAgent(
            model=args.model,
            max_iterations=args.max_iterations,
            system_prompt=args.instructions,
        )
        print(f"🤖 FM Agent (model: {args.model}, max_iter: {args.max_iterations})")
        print("Type 'quit' or 'exit' to stop.\n")

        while True:
            try:
                user_input = input("You> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not user_input or user_input.lower() in ("quit", "exit"):
                break

            def on_tool(name, args):
                print(f"  🔧 {name}({json.dumps(args)[:80]})")

            result = agent.run(user_input, on_tool_call=on_tool)
            print(f"\n🤖 {result['content']}")
            print(f"   [iterations: {result['iterations']}, tools: {result['tool_calls_made']}]\n")

    elif args.command == "ask":
        from .agent import FMAgent
        agent = FMAgent(model=args.model, max_iterations=args.max_iterations)
        print(f"🤔 Thinking...")
        result = agent.run(args.question)
        print(f"\n{result['content']}")
        print(f"\n[iterations: {result['iterations']}, tools: {result['tool_calls_made']}]")

    elif args.command == "tools":
        from .tools import get_tool_definitions
        tools = get_tool_definitions()
        print("Available tools:\n")
        for t in tools:
            f = t["function"]
            print(f"  📌 {f['name']}")
            print(f"     {f['description']}")
            props = f.get("parameters", {}).get("properties", {})
            for pname, pdef in props.items():
                print(f"     - {pname} ({pdef.get('type', '?')}): {pdef.get('description', '')}")
            print()

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
