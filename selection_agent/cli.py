import argparse
import getpass
import json
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .admin import configure_user, create_user
from .config import Settings
from .db import Database, migrate
from .models import User

DEMO_PASSWORD = "DEMO_ONLY_Local_Test_123"


def main():
    parser = argparse.ArgumentParser(description="Local maintenance; credentials are never accepted as command arguments")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate")
    commands.add_parser("seed-demo")
    commands.add_parser('ai-preflight')
    worker = commands.add_parser('worker')
    worker.add_argument('--once', action='store_true')
    ai_worker=commands.add_parser('ai-worker')
    ai_worker.add_argument('--once',action='store_true')
    samples = commands.add_parser('write-samples')
    samples.add_argument('directory', type=Path)
    samples.add_argument('--skus', type=int, default=1)
    samples.add_argument('--days', type=int, default=30)
    export = commands.add_parser("export-openapi")
    export.add_argument("--check", action="store_true")
    for name in ("create-user", "configure-user"):
        sub = commands.add_parser(name)
        sub.add_argument("username")
        sub.add_argument("--role", choices=["selector", "supervisor"], required=True)
        sub.add_argument("--scopes", nargs="+", choices=["formal", "test"], required=True)
        sub.add_argument("--test-owner", action="store_true")
        if name == "configure-user":
            sub.add_argument("--disabled", action="store_true")
    args = parser.parse_args()
    settings = Settings.from_env()
    if args.command=='ai-preflight':
        from .ai_provider import glm_preflight
        print(json.dumps(glm_preflight(settings),ensure_ascii=False,indent=2))
        return
    if args.command == 'write-samples':
        from .samples import write_samples
        if args.directory.exists() and any(args.directory.iterdir()):
            parser.exit(2, 'Sample destination must be empty; existing files are preserved\n')
        if not 1 <= args.skus <= 101 or not 30 <= args.days <= 90:
            parser.exit(2, 'Sample limits: 1..101 SKU, 30..90 days\n')
        write_samples(args.directory, args.skus, args.days)
        return
    if args.command == 'worker':
        from .worker import serve
        serve(settings, once=args.once)
        return
    if args.command=='ai-worker':
        from .ai_worker import serve_ai
        serve_ai(settings,once=args.once)
        return
    if args.command == "export-openapi":
        from .app import create_app
        content = json.dumps(create_app(settings).openapi(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        destination = Path(__file__).resolve().parent.parent / "openapi.json"
        if args.check:
            if not destination.exists() or destination.read_text(encoding="utf-8") != content:
                raise SystemExit("OpenAPI contract is stale; regenerate and review it")
        else:
            destination.write_text(content, encoding="utf-8", newline="\n")
        return
    try:
        if args.command == "migrate":
            migrate(settings)
        elif args.command == "create-user":
            password = getpass.getpass("Password (not echoed): ")
            if password != getpass.getpass("Confirm password: "):
                raise ValueError("Passwords do not match")
            create_user(Database(settings), args.username, password, args.role, args.scopes, args.test_owner)
        elif args.command == "configure-user":
            configure_user(Database(settings), args.username, args.role, args.scopes,
                           args.test_owner, args.disabled)
        else:
            migrate(settings)
            database = Database(settings)
            with Session(database.engine) as session:
                if session.scalar(select(func.count()).select_from(User)):
                    raise ValueError("Demo seeding requires an empty database; existing accounts are preserved")
            for username, role, owner in (("demo_selector", "selector", False),
                                           ("demo_supervisor", "supervisor", False),
                                           ("demo_owner", "selector", True)):
                create_user(database, username, DEMO_PASSWORD, role, ["test"], owner)
        print("Maintenance completed. No credentials printed.")
    except ValueError as exc:
        parser.exit(2, f"{exc}\n")


if __name__ == "__main__":
    main()
