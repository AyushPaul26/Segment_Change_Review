"""Install Segment Change Review in the skill directories for a project."""

import argparse
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory


REPOSITORY = Path(__file__).resolve().parents[1]
SKILL = REPOSITORY / "skills" / "segment-change-review"
AGENT_LOCATIONS = {
    "codex": ".agents/skills",
    "antigravity": ".agents/skills",
    "claude-code": ".claude/skills",
    "opencode": ".agents/skills",
    "cursor": ".agents/skills",
    "copilot": ".github/skills",
}


def install_copy(destination: Path) -> bool:
    if destination.exists() or destination.is_symlink():
        if (destination / "SKILL.md").is_file():
            return False
        raise FileExistsError(f"The skill destination is already in use: {destination}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".skill-install-", dir=destination.parent.parent) as staging:
        staged_skill = Path(staging) / SKILL.name
        shutil.copytree(
            SKILL,
            staged_skill,
            ignore=shutil.ignore_patterns("__pycache__", "*.py[cod]", ".venv", ".env", ".env.*"),
        )
        shutil.copy2(REPOSITORY / "LICENSE", staged_skill / "LICENSE")
        try:
            staged_skill.rename(destination)
        except OSError:
            if (destination / "SKILL.md").is_file():
                return False
            raise
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path.cwd(), help="Existing project folder (default: current directory).")
    parser.add_argument("--agent", choices=("all", *AGENT_LOCATIONS), default="all", help="Coding agent to install for (default: all).")
    args = parser.parse_args()

    try:
        project = args.project.expanduser().resolve(strict=True)
        if not project.is_dir():
            raise NotADirectoryError(f"Choose an existing project directory: {project}")
        agents = AGENT_LOCATIONS if args.agent == "all" else (args.agent,)
        locations = dict.fromkeys(AGENT_LOCATIONS[agent] for agent in agents)
        for location in locations:
            destination = project / location / SKILL.name
            if not destination.resolve().is_relative_to(project):
                raise ValueError(f"The skill destination must be inside {project}: {destination}")
            if install_copy(destination):
                print(f"Installed {destination.relative_to(project)}")
            else:
                print(f"Using existing skill at {destination.relative_to(project)}")
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")


if __name__ == "__main__":
    main()
