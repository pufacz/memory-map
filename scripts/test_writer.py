"""Start the Copilot CLI test profile from the repository root."""

import os
import shutil
import subprocess
import sys

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit('Usage: python scripts/test_writer.py "test request"')
    command = [
        shutil.which("copilot") or "copilot",
        "--agent=test-writer",
        "--disable-builtin-mcps",
        "--no-ask-user",
        "--allow-tool=write(api/tests/**),write(media/tests/**),write(web/tests/**)",
        "--allow-tool=shell(make e2e),shell(uv run --directory api pytest),shell(uv run --directory media pytest),shell(npm --prefix web run check)",
        "-p",
        sys.argv[1],
    ]
    sys.exit(subprocess.call(command, env={**os.environ, "GP_AGENT": "test-writer"}))
