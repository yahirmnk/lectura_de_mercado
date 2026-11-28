"""Hook PostToolUse: formatea con ruff cualquier archivo .py que Claude edite o cree."""

import json
import shutil
import subprocess
import sys


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError:
        return
    path = (data.get("tool_input") or {}).get("file_path", "")
    if not path.endswith(".py"):
        return
    if shutil.which("uv"):
        cmd = ["uv", "run", "--quiet", "ruff"]
    elif shutil.which("ruff"):
        cmd = ["ruff"]
    else:
        return
    subprocess.run([*cmd, "check", "--fix", "--quiet", path], check=False)
    subprocess.run([*cmd, "format", "--quiet", path], check=False)


if __name__ == "__main__":
    main()
