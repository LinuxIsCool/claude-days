# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
"""Adapter: git commits → EventCards."""
import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from days_common import new_id, RAW_DIR, load_config

COMMIT_SIGNIFICANCE = 0.3


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Git adapter for claude-days")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"),
                        help="Target date YYYY-MM-DD")
    args = parser.parse_args()
    date_str = args.date

    config = load_config()
    repos = config.get("sources", {}).get("git", {}).get("repos", [])

    d = datetime.strptime(date_str, "%Y-%m-%d")
    next_day = (d + timedelta(days=1)).strftime("%Y-%m-%d")

    cards = []
    for repo_path_str in repos:
        repo_path = Path(repo_path_str).expanduser()
        if not repo_path.exists():
            print(f"[git] Repo not found, skipping: {repo_path}", file=sys.stderr)
            continue
        if not (repo_path / ".git").exists() and not repo_path.name == ".git":
            print(f"[git] Not a git repo, skipping: {repo_path}", file=sys.stderr)
            continue

        repo_name = repo_path.name

        try:
            result = subprocess.run(
                [
                    "git", "-C", str(repo_path), "log",
                    f"--after={date_str} 00:00",
                    f"--before={next_day} 00:00",
                    "--all",
                    "--format=%H|%an|%ae|%aI|%s",
                ],
                capture_output=True, text=True, timeout=30,
            )
        except subprocess.TimeoutExpired:
            print(f"[git] Timeout reading {repo_path}", file=sys.stderr)
            continue
        except FileNotFoundError:
            print("[git] git command not found", file=sys.stderr)
            return

        if result.returncode != 0:
            print(f"[git] Error in {repo_path}: {result.stderr.strip()}", file=sys.stderr)
            continue

        for line in result.stdout.strip().splitlines():
            if not line:
                continue
            parts = line.split("|", 4)
            if len(parts) < 5:
                print(f"[git] Malformed line in {repo_name}: {line}", file=sys.stderr)
                continue

            full_hash, author_name, _author_email, author_date, subject = parts

            card = {
                "id": new_id(),
                "day_date": date_str,
                "title": subject,
                "type": "COMMIT",
                "source": "git",
                "source_id": f"git:{repo_name}:{full_hash}",
                "t_occurred": author_date,
                "description": subject,
                "summary": f"{author_name} committed to {repo_name}: {subject}",
                "content": "",
                "tags": [repo_name, "git"],
                "significance": COMMIT_SIGNIFICANCE,
                "author": author_name,
                "adapter": "adapter_git",
                "entities_mentioned": [repo_name, author_name],
            }
            cards.append(card)
            print(json.dumps(card))

    # Save raw
    if cards:
        raw_dir = RAW_DIR / date_str
        raw_dir.mkdir(parents=True, exist_ok=True)
        with open(raw_dir / "git.jsonl", "a") as f:
            for card in cards:
                f.write(json.dumps(card) + "\n")

    print(f"[git] Emitted {len(cards)} events for {date_str}", file=sys.stderr)


if __name__ == "__main__":
    main()
