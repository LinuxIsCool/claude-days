# claude-days

Daily knowledge system. Collects, normalizes, and connects everything that happens each day.

## Commands
- `/day` — today's brief (events, entities, predictions)
- `/day <YYYY-MM-DD>` — specific day brief
- `/day collect` — run all adapters for today
- `/day predict` — make or review predictions

## Architecture
- **Adapters** turn raw sources (journal, git, sessions, messages) into normalized events
- **Entity resolution** links mentions to canonical entities with alias support
- **Predictions** track forward-looking claims with confidence and resolution

## Data Location
- Database: `~/.claude/local/days/days.db`
- Config: `~/.claude/local/days/config.yml`
- Raw cache: `~/.claude/local/days/raw/`
- Entity aliases: `~/.claude/local/days/state/entity-aliases.yml`
- Unresolved: `~/.claude/local/days/state/unresolved.jsonl`

## Scripts
All scripts in `scripts/` use `uv run`. Core module `days_common.py` is imported by all.
