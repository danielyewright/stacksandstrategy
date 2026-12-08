"""Local launcher preflight; report failures without exposing database credentials."""
import os
import sys


def main():
    try:
        import certifi
        import tzdata
        import fastapi
        import psycopg2
        import uvicorn
    except ImportError as failure:
        print(f"Missing API dependency: {failure.name}")
        print(f'Install API dependencies: "{sys.executable}" -m pip install -r api/requirements.txt')
        return 2

    try:
        connection = psycopg2.connect(os.environ["DATABASE_URL"], connect_timeout=5)
        connection.close()
    except (psycopg2.Error, KeyError, ValueError):
        print("Cannot connect to PostgreSQL. Start your native PostgreSQL service and check DATABASE_URL in .env (host, port, database, username and password).")
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
