"""CLI entry point for the orchestrated multi-agent development Harness.

Usage:
    python run_harness.py https://app.clickup.com/t/<id>
    python run_harness.py <clickup-task-id> --workspace /path/to/repo
    python run_harness.py --demo
"""

import argparse
import sys

from harness.clickup import fetch_clickup_ticket
from harness.orchestrator import run_orchestrated
from harness.state import check_workspace_clean, select_workspace


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "ticket",
        nargs="?",
        help="ClickUp Ticket URL (https://app.clickup.com/t/<id>) or bare ClickUp task ID",
    )
    parser.add_argument(
        "--workspace",
        help="Path to the target git repository / output folder (prompts and saves on first run if omitted)",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=20,
        help="Max Orchestrator decisions before stopping (default: 20)",
    )
    parser.add_argument(
        "--max-eval-rejections",
        type=int,
        default=3,
        help="Max Evaluator rejections before stopping (default: 3)",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run offline with scripted providers inside an isolated demo Workspace (no API key needed)",
    )
    args = parser.parse_args(argv)

    providers = None
    orchestrator_provider = None
    approve = None
    prompt_fn = None
    ticket_id = None

    if args.demo:
        from harness.demo import demo_orchestrator, demo_providers

        ticket_text = "Demo Ticket: Build a small Python calculator module with add and subtract."
        workspace = None
        providers = demo_providers()
        orchestrator_provider = demo_orchestrator()
        approve = lambda prompt: True
        prompt_fn = lambda prompt: "y"
    else:
        if not args.ticket:
            parser.error("provide a ClickUp Ticket URL or task ID (or pass --demo)")
        fetched = fetch_clickup_ticket(args.ticket)
        ticket_id = fetched["id"]
        ticket_text = fetched["markdown"]
        workspace = select_workspace(args.workspace)
        if not check_workspace_clean(workspace):
            print("Aborted due to uncommitted changes in target Workspace.")
            return 1

    state, status = run_orchestrated(
        ticket_text,
        ticket_id=ticket_id,
        max_steps=args.max_steps,
        max_eval_rejections=args.max_eval_rejections,
        providers=providers,
        approve=approve,
        prompt_fn=prompt_fn,
        orchestrator_provider=orchestrator_provider,
        workspace=workspace,
    )
    print(f"\nRun finished: {status}")
    print(f"Run folder:   {state.dir}")
    print(f"Summary:      {state.dir / 'summary.md'}")
    print(f"Workspace:    {state.workspace}")
    return 0 if status == "approved" else 1


if __name__ == "__main__":
    sys.exit(main())
