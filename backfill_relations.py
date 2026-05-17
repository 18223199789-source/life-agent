"""Backfill relation_persons from existing event entities."""
import sqlite3, json
from pathlib import Path

data_dir = Path(r'd:\AI项目\life-agent\new\data\users')

for user_dir in sorted(data_dir.iterdir(), key=lambda d: int(d.name) if d.name.isdigit() else 0):
    if not user_dir.is_dir():
        continue
    db_path = user_dir / 'memory.db'
    if not db_path.exists():
        continue

    uid = user_dir.name
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row

    try:
        cols = [c[1] for c in conn.execute("PRAGMA table_info(relation_persons)").fetchall()]
    except:
        conn.close()
        continue

    events = conn.execute(
        "SELECT id, entities, draft FROM events WHERE entities IS NOT NULL AND entities != '' AND entities != '[]'"
    ).fetchall()

    if not events:
        conn.close()
        continue

    print(f"\n=== User {uid}: {len(events)} events with entities ===")
    upserted = 0

    for e in events:
        try:
            entity_list = json.loads(e["entities"])
        except:
            continue
        if not entity_list:
            continue

        for name in entity_list:
            name = str(name).strip()
            if not name or len(name) < 1 or len(name) > 20:
                continue

            existing = conn.execute(
                "SELECT id FROM relation_persons WHERE name = ?", (name,)
            ).fetchone()

            brief = (e["draft"] or "")[:80]
            if existing:
                conn.execute(
                    "UPDATE relation_persons SET mention_count_total = mention_count_total + 1, "
                    "last_mentioned_at = COALESCE(last_mentioned_at, datetime('now','localtime')) "
                    "WHERE id = ?", (existing[0],)
                )
            else:
                conn.execute(
                    "INSERT INTO relation_persons (name, brief, sentiment, mention_count_total, "
                    "relation_depth, last_mentioned_at) "
                    "VALUES (?, ?, 'neutral', 1, 1, datetime('now', 'localtime'))",
                    (name, brief)
                )
            upserted += 1

    conn.commit()

    persons = conn.execute(
        "SELECT name, mention_count_total FROM relation_persons ORDER BY mention_count_total DESC"
    ).fetchall()

    print(f"  Upserted: {upserted}, Persons: {len(persons)}")
    for p in persons:
        print(f"    - {p['name']}: {p['mention_count_total']}")

    conn.close()

print("\n=== DONE ===")
