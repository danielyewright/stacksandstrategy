"""Apply migrations before starting the container's API process."""
import os
from pathlib import Path
import subprocess
import sys


def main():
    os.chdir(Path(__file__).resolve().parent)
    subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head'], check=True)
    # Replace this process so Docker can deliver shutdown signals to Uvicorn.
    os.execvp(sys.executable, [sys.executable, '-m', 'uvicorn', 'main:app',
                             '--host', '0.0.0.0', '--port', '8100',
                             '--forwarded-allow-ips', '127.0.0.1'])


if __name__ == '__main__':
    main()
