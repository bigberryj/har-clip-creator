"""Initialize a fresh Git repository and commit the project."""

import os
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str], cwd: Path, check: bool = True) -> subprocess.CompletedProcess:
    print(f"  $ {' '.join(cmd)} (cwd={cwd})")
    return subprocess.run(cmd, cwd=cwd, check=check, capture_output=True, text=True)


def main() -> None:
    project_dir = Path(__file__).parent.parent.resolve()
    print(f"Project: {project_dir}")
    os.chdir(project_dir)

    # Already a git repo? Skip init.
    if not (project_dir / ".git").exists():
        run(["git", "init", "-q"], project_dir)
        run(["git", "config", "user.email", "byron@geekshop.ca"], project_dir)
        run(["git", "config", "user.name", "Byron"], project_dir)

    # Stage everything
    run(["git", "add", "-A"], project_dir)

    # Commit if there are staged changes
    status = run(["git", "status", "--porcelain"], project_dir, check=False)
    if status.stdout.strip():
        run(["git", "commit", "-q", "-m", "Initial commit: har-clip-creator v0.1.0"], project_dir)
        print("✓ Committed locally")
    else:
        print("✓ No changes to commit")

    print("\nNext step: push to GitHub with the create_and_push.py script.")


if __name__ == "__main__":
    main()
