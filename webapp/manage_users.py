# -*- coding: utf-8 -*-
"""Command-line user provisioning. Passwords are prompted, never passed as flags."""

import argparse
import getpass
import sqlite3

from database import create_user, disable_user, initialize_database, list_users
from domain.roles import ROLE_CAPABILITIES


def _parser():
    parser = argparse.ArgumentParser(description="Provision VJU-Calendar login accounts.")
    commands = parser.add_subparsers(dest="command", required=True)

    create = commands.add_parser("create-user", help="Create an account.")
    create.add_argument("--username", required=True)
    create.add_argument("--email", help="Optional VJU email (@vju.ac.vn or @st.vju.ac.vn).")
    create.add_argument("--role", required=True, choices=sorted(ROLE_CAPABILITIES))
    create.add_argument("--program", help="Required for gdct accounts; optional for dpct (limits guest lecturers to that program).")
    create.add_argument("--teacher-id", type=int, help="Required for resident accounts.")

    commands.add_parser("list-users", help="List accounts without password data.")
    disable = commands.add_parser("disable-user", help="Disable an account.")
    disable.add_argument("--username", required=True)
    return parser


def main():
    args = _parser().parse_args()
    initialize_database()

    if args.command == "create-user":
        password = getpass.getpass("Password (minimum 12 characters): ")
        confirmation = getpass.getpass("Confirm password: ")
        if password != confirmation:
            raise SystemExit("Passwords do not match.")
        try:
            user_id = create_user(
                args.username,
                password,
                args.role,
                program=args.program,
                teacher_id=args.teacher_id,
                email=args.email,
            )
        except sqlite3.IntegrityError as exc:
            raise SystemExit("That username already exists.") from exc
        print(f"Created user #{user_id}: {args.username} ({args.role}).")
        return

    if args.command == "list-users":
        for user in list_users():
            status = "active" if user["is_active"] else "disabled"
            print(
                f'{user["id"]}\t{user["username"]}\t{user["role"]}\t'
                f'{user["program"] or ""}\t{user["teacher_id"] or ""}\t{status}'
            )
        return

    if not disable_user(args.username):
        raise SystemExit(f'No user named "{args.username}" exists.')
    print(f"Disabled user: {args.username}.")


if __name__ == "__main__":
    main()
