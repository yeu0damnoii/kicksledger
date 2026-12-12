"""Create a user who can log in, or set a new password for an existing one.

    .venv/bin/python scripts/create_user.py huy

The password is typed at a prompt (never on the command line, where it would
end up in shell history). Runs as the database owner, because the API's own
role app_rw is not allowed to write password hashes.
"""

import getpass
import os
import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.auth import hash_password  # noqa: E402

DATABASE_URL = os.environ.get("DATABASE_URL", "dbname=kicksledger")
MIN_LENGTH = 10


def main():
    if len(sys.argv) != 2:
        sys.exit("Usage: python scripts/create_user.py <username>")
    username = sys.argv[1].strip().lower()

    password = getpass.getpass("Password: ")
    if len(password) < MIN_LENGTH:
        sys.exit(f"Password must be at least {MIN_LENGTH} characters.")
    if getpass.getpass("Again: ") != password:
        sys.exit("Passwords do not match.")

    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute(
            """
            INSERT INTO users (username, password_hash) VALUES (%s, %s)
            ON CONFLICT (username) DO UPDATE SET password_hash = EXCLUDED.password_hash
            """,
            (username, hash_password(password)),
        )
        # A new password logs out every old session of this user
        conn.execute(
            "DELETE FROM sessions WHERE user_id = (SELECT user_id FROM users WHERE username = %s)",
            (username,),
        )
    print(f"User {username} is ready.")


if __name__ == "__main__":
    main()
