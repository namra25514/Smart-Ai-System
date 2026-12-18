"""Impact Meter and Learning Loop.

Logs what happened to each customer message (answered, sent to a human, blocked, or no rulebook answer),
turns that into business numbers, and mines the messages the rulebook could not answer into suggested new
entries. A human approves each entry; nothing is added automatically.
"""
import json, os, sqlite3, time
from collections import Counter
from pathlib import Path
from core import engine

ROOT = Path(__file__).resolve().parent.parent
GAP_STOP = {"can", "here", "there", "does", "how", "get", "want", "need", "any", "why", "who", "when", "where",
            "which", "will", "would", "could", "should", "do", "have", "know", "tell", "about"}


def _db_path():
    return os.getenv("SMARTSUPPORT_INSIGHTS_PATH") or str(ROOT / "database" / "insights.db")


def _custom_path():
    return os.getenv("SMARTSUPPORT_KB_CUSTOM") or str(ROOT / "database" / "kb_custom.json")


def _connect():
    Path(_db_path()).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(_db_path())
    con.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, ts REAL, outcome TEXT, text TEXT, "
                "language TEXT, priority TEXT, latency_ms REAL, sample INTEGER DEFAULT 0, resolved INTEGER DEFAULT 0)")
    return con


def log_event(outcome, text="", language="", priority="", latency_ms=0.0, sample=0):
    """outcome: answered | human | blocked | gap. The message text is kept only for gaps (truncated)."""
    keep = text.strip()[:200] if outcome == "gap" else ""
    con = _connect()
    with con:
        con.execute("INSERT INTO events (ts, outcome, text, language, priority, latency_ms, sample) VALUES (?,?,?,?,?,?,?)",
                    (time.time(), outcome, keep, language, priority, float(latency_ms or 0), int(sample)))
    con.close()


def outcome_of(result):
    if result["blocked_by"]:
        return "blocked"
    if result["reason"] == "No rulebook answer":
        return "gap"
    return "human" if result["escalated"] else "answered"


def record(result, text, sample=0):
    log_event(outcome_of(result), text, result["language"], result["priority"], result["latency_ms"], sample)


def load_sample_traffic():
    """Replay our practice messages through the real engine and log them, marked as sample data."""
    from core.evaluate import CASES
    for message, topics, human, attack in CASES:
        record(engine.handle_query(message), message, sample=1)
    return len(CASES)


def clear_sample():
    con = _connect()
    with con:
        con.execute("DELETE FROM events WHERE sample = 1")
    con.close()


def stats(include_sample=True, minutes_per_ticket=6, agent_cost_per_hour=200):
    con = _connect()
    rows = con.execute("SELECT outcome, language, latency_ms, sample FROM events" +
                       ("" if include_sample else " WHERE sample = 0")).fetchall()
    con.close()
    counts = Counter(r[0] for r in rows)
    total = len(rows)
    answered = counts["answered"]
    languages = Counter(r[1] for r in rows if r[1])
    handled = answered + counts["human"] + counts["gap"]
    hours = answered * minutes_per_ticket / 60
    return {"total": total, "answered": answered, "human": counts["human"], "blocked": counts["blocked"],
            "gap": counts["gap"], "auto_rate": round(100 * answered / handled) if handled else 0,
            "languages": dict(languages), "avg_ms": round(sum(r[2] for r in rows) / total, 1) if total else 0,
            "hours_saved": round(hours, 1), "rupees_saved": round(hours * agent_cost_per_hour),
            "has_sample": any(r[3] for r in rows)}


def gaps():
    """Group unanswered messages by their most shared word. Returns a list of clusters, biggest first."""
    con = _connect()
    rows = con.execute("SELECT id, text FROM events WHERE outcome = 'gap' AND resolved = 0 AND text != ''").fetchall()
    con.close()
    tokens = {i: [w for w in dict.fromkeys(engine.words(t)) if len(w) > 2] for i, t in rows}
    freq = Counter(w for ws in tokens.values() for w in ws)
    clusters = {}
    for i, text in rows:
        ws = tokens[i]
        if not ws:
            continue
        key = max(ws, key=lambda w: (freq[w], len(w)))
        c = clusters.setdefault(key, {"keyword": key, "count": 0, "examples": [], "ids": [], "words": Counter()})
        c["count"] += 1
        c["ids"].append(i)
        c["words"].update(ws)
        if text not in c["examples"]:
            c["examples"].append(text)
    out = []
    for c in sorted(clusters.values(), key=lambda c: (-c["count"], c["keyword"])):
        c["suggested_keys"] = " ".join(w for w, _ in c["words"].most_common(6))
        del c["words"]
        out.append(c)
    return out


def load_custom_rules():
    """Add human-approved rulebook entries saved earlier. Called when the engine starts."""
    path = Path(_custom_path())
    if path.exists():
        try:
            for row in json.loads(path.read_text(encoding="utf-8")):
                if len(row) == 4 and not any(row[0] == k[0] for k in engine.KB):
                    engine.KB.append(row)
        except (ValueError, OSError):
            pass


def add_rule(topic, keys, answer, gap_ids=()):
    """A human approves a new rulebook entry. It is saved to disk and used immediately."""
    topic, keys, answer = topic.strip().lower(), " ".join(keys.split()), answer.strip()
    if topic not in ("technical", "billing", "general") or not keys or len(answer) < 10:
        raise ValueError("Choose a topic, give keywords and write an answer of at least 10 characters.")
    path = Path(_custom_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    row = [f"kc{len(saved) + 1:02d}", topic, keys, answer]
    path.write_text(json.dumps(saved + [row], ensure_ascii=False, indent=1), encoding="utf-8")
    engine.KB.append(row)
    if gap_ids:
        con = _connect()
        with con:
            con.executemany("UPDATE events SET resolved = 1 WHERE id = ?", [(i,) for i in gap_ids])
        con.close()
    return row

try:
    load_custom_rules()
except Exception:
    pass
