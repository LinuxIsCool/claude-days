# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
"""Prediction loop for claude-days — make heuristic predictions and reconcile them against outcomes."""
import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

# Ensure scripts dir is importable
sys.path.insert(0, str(Path(__file__).parent))

from days_common import get_db, ensure_day, new_id

# Confidence for heuristic predictions — conservative default since these are simple pattern matches
HEURISTIC_CONFIDENCE = 0.6

# Minimum keyword overlap ratio to count as a partial match
PARTIAL_MATCH_THRESHOLD = 0.3

# Minimum keyword overlap ratio for a strong match
STRONG_MATCH_THRESHOLD = 0.6


def make_predictions(conn, date_str: str) -> None:
    """Generate 3 heuristic predictions based on yesterday's events."""
    target = date.fromisoformat(date_str)
    yesterday_str = (target - timedelta(days=1)).isoformat()

    # Load yesterday's events
    rows = conn.execute(
        "SELECT id, title, type, source, source_id, significance, author, description FROM events WHERE day_date = ? ORDER BY significance DESC",
        (yesterday_str,),
    ).fetchall()

    if not rows:
        print(f"[days] No events found for {yesterday_str} — skipping prediction generation")
        return

    # Idempotency: skip if predictions already exist for this date
    existing = conn.execute(
        "SELECT count(*) FROM predictions WHERE resolution_date = ?",
        (date_str,),
    ).fetchone()[0]
    if existing:
        print(f"[days] {existing} predictions already exist for {date_str} — skipping")
        return

    ensure_day(conn, yesterday_str)
    ensure_day(conn, date_str)
    predictions_made = 0

    # --- Prediction 1: Continuation ---
    # Pick the highest-significance event and predict continuation
    top_event = rows[0]
    continuation_text = f"Continued work on: {top_event['title']}"
    _store_prediction(conn, continuation_text, "continuation", yesterday_str, date_str)
    predictions_made += 1

    # --- Prediction 2: Development (git commits) ---
    git_events = [r for r in rows if r["type"] == "COMMIT"]
    if git_events:
        # Extract repo name from source or title
        repo_title = git_events[0]["title"]
        # Try to extract repo name — adapters typically include it
        source_id = git_events[0]["source_id"] or ""
        # source_id format: git:{repo_name}:{hash}
        parts = source_id.split(":")
        repo_name = parts[1] if len(parts) >= 2 else repo_title
        commit_text = f"New commits related to: {repo_name}"
        _store_prediction(conn, commit_text, "development", yesterday_str, date_str)
        predictions_made += 1
    else:
        # Fallback: predict work in the same general area as top event
        fallback_text = f"Development activity related to: {top_event['title']}"
        _store_prediction(conn, fallback_text, "development", yesterday_str, date_str)
        predictions_made += 1

    # --- Prediction 3: Communication ---
    # Look for events with authors or message-type events
    message_events = [r for r in rows if r["type"] in ("MESSAGE", "CONVERSATION") and r["author"]]
    if message_events:
        person = message_events[0]["author"]
        comm_text = f"Further communication with {person}"
        _store_prediction(conn, comm_text, "communication", yesterday_str, date_str)
        predictions_made += 1
    else:
        # Check event_entities for person entities from yesterday
        entity_row = conn.execute(
            """SELECT en.canonical_name FROM entities en
               JOIN event_entities ee ON en.id = ee.entity_id
               JOIN events e ON ee.event_id = e.id
               WHERE e.day_date = ? AND en.type = 'PERSON'
               GROUP BY en.id ORDER BY count(*) DESC LIMIT 1""",
            (yesterday_str,),
        ).fetchone()
        if entity_row:
            comm_text = f"Further interaction with {entity_row['canonical_name']}"
            _store_prediction(conn, comm_text, "communication", yesterday_str, date_str)
            predictions_made += 1
        else:
            # No person entities — skip communication prediction
            pass

    print(f"[days] Made {predictions_made} predictions for {date_str} based on {yesterday_str} events")


def _store_prediction(conn, text: str, domain: str, made_on: str, resolution_date: str) -> None:
    """Insert a prediction into the DB."""
    conn.execute(
        """INSERT INTO predictions (id, text, domain, made_on, resolution_date, confidence, status)
           VALUES (?, ?, ?, ?, ?, ?, 'PENDING')""",
        (new_id(), text, domain, made_on, resolution_date, HEURISTIC_CONFIDENCE),
    )
    conn.commit()


def reconcile_predictions(conn, date_str: str) -> None:
    """Reconcile PENDING predictions whose resolution_date <= date_str."""
    pending = conn.execute(
        "SELECT id, text, domain, resolution_date FROM predictions WHERE status = 'PENDING' AND resolution_date <= ?",
        (date_str,),
    ).fetchall()

    if not pending:
        print(f"[days] No pending predictions to reconcile for {date_str}")
        return

    reconciled = {"CORRECT": 0, "PARTIALLY_CORRECT": 0, "INCORRECT": 0}

    for pred in pending:
        resolution_date = pred["resolution_date"]

        # Load events for the resolution date
        events = conn.execute(
            "SELECT id, title, description, type, author FROM events WHERE day_date = ?",
            (resolution_date,),
        ).fetchall()

        # Load entity names for that day
        entity_names = {
            r[0].lower()
            for r in conn.execute(
                """SELECT en.canonical_name FROM entities en
                   JOIN event_entities ee ON en.id = ee.entity_id
                   JOIN events e ON ee.event_id = e.id
                   WHERE e.day_date = ?""",
                (resolution_date,),
            ).fetchall()
        }

        # Score the prediction
        status, accuracy = _score_prediction(pred["text"], events, entity_names)
        reconciled[status] += 1

        conn.execute(
            """UPDATE predictions SET status = ?, accuracy_score = ?,
               prediction_error = abs(confidence - ?)
               WHERE id = ?""",
            (status, accuracy, accuracy, pred["id"]),
        )

    conn.commit()

    total = sum(reconciled.values())
    print(f"[days] Reconciled {total} predictions: {reconciled['CORRECT']} correct, "
          f"{reconciled['PARTIALLY_CORRECT']} partial, {reconciled['INCORRECT']} incorrect")


def _score_prediction(pred_text: str, events: list, entity_names: set[str]) -> tuple[str, float]:
    """Score a prediction against actual events.

    Returns (status, accuracy_score).
    Uses keyword overlap between prediction text and event titles/descriptions,
    plus entity name matching.
    """
    if not events:
        return ("INCORRECT", 0.0)

    # Extract meaningful keywords from prediction (lowercase, skip short words)
    stop_words = {"the", "a", "an", "on", "in", "to", "for", "of", "with", "and", "or", "new", "further", "continued", "work", "related", "activity"}
    pred_words = {
        w.lower().strip(".:,;!?\"'()")
        for w in pred_text.split()
        if len(w) > 2
    } - stop_words

    if not pred_words:
        return ("INCORRECT", 0.0)

    # Check keyword overlap across all event titles and descriptions
    best_overlap = 0.0
    for ev in events:
        ev_text = f"{ev['title']} {ev['description'] or ''} {ev['author'] or ''}".lower()
        ev_words = {w.strip(".:,;!?\"'()") for w in ev_text.split() if len(w) > 2} - stop_words
        if not ev_words:
            continue
        overlap = len(pred_words & ev_words) / len(pred_words)
        best_overlap = max(best_overlap, overlap)

    # Check entity overlap — if prediction mentions a name that appears in entities
    entity_overlap = any(
        word in entity_names
        for word in pred_words
    )

    # Boost score if entity overlap found
    if entity_overlap:
        best_overlap = max(best_overlap, PARTIAL_MATCH_THRESHOLD)
        best_overlap = min(best_overlap + 0.2, 1.0)

    if best_overlap >= STRONG_MATCH_THRESHOLD:
        return ("CORRECT", best_overlap)
    elif best_overlap >= PARTIAL_MATCH_THRESHOLD:
        return ("PARTIALLY_CORRECT", best_overlap)
    else:
        return ("INCORRECT", best_overlap)


def main():
    parser = argparse.ArgumentParser(description="Make or reconcile predictions")
    parser.add_argument("--mode", choices=["make", "reconcile"], required=True, help="make: generate predictions, reconcile: check pending predictions")
    parser.add_argument("--date", default=date.today().isoformat(), help="Target date (YYYY-MM-DD)")
    args = parser.parse_args()

    # Validate date format
    try:
        date.fromisoformat(args.date)
    except ValueError:
        print(f"[days] Error: invalid date format: {args.date}", file=sys.stderr)
        sys.exit(1)

    conn = get_db()

    if args.mode == "make":
        make_predictions(conn, args.date)
    elif args.mode == "reconcile":
        reconcile_predictions(conn, args.date)

    conn.close()


if __name__ == "__main__":
    main()
