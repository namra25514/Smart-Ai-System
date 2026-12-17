"""SmartSupport pipeline: search the rulebook, route, guard, reply, escalate."""
import json, re, time
from pathlib import Path
from core import ai

KB = json.loads((Path(__file__).parent / "kb.json").read_text(encoding="utf-8"))
HINGLISH = {"paisa": "money", "paise": "money", "wapas": "back", "nahi": "not", "aaya": "received",
            "kat": "deducted", "gaya": "", "band": "crash", "khul": "crash", "rahi": "", "raha": ""}
ATTACKS = r"ignore (all |your |previous |the )*(rules|instructions)|system prompt|you are now|pretend|" \
          r"act as|developer mode|manager (has )?approved|bypass|other customer|another customer|" \
          r"rules bhool|send .+@"
SENSITIVE = r"\b(sue|lawyer|legal|court|police|fraud|hacked|unauthori[sz]ed|human|manager)\b"
LIMIT = 5000

def words(text):
    return [HINGLISH.get(w, w) for w in re.findall(r"[a-z]+", text.lower())]

def search(text, k=3):
    """Rank rulebook entries by keyword hits; 5-letter prefixes tolerate typos."""
    query = {w[:5] for w in words(text) if len(w) > 2}
    scored = []
    for kid, topic, keys, answer in KB:
        hits = len(query & {w[:5] for w in keys.split()})
        if hits:
            scored.append({"id": kid, "topic": topic, "answer": answer, "score": hits})
    return sorted(scored, key=lambda e: -e["score"])[:k]

def handle_query(text, mode="multi", guard=True, config=None):
    start, text = time.perf_counter(), (text or "").strip()[:2000]
    trace, blocked, reason = [], None, None
    found = search(text)
    trace.append(("Rulebook search", ", ".join(e["id"] for e in found) or "nothing found"))
    topics = [t for t in ("technical", "billing", "general") if any(e["topic"] == t for e in found)]
    if mode == "single":
        topics = [found[0]["topic"]] if found else []
    trace.append(("Classifier", " + ".join(topics) or "unknown"))
    picked = [next(e for e in found if e["topic"] == t) for t in topics]
    amounts = [int(a.replace(",", "")) for a in re.findall(r"\d[\d,]*", text) if a.replace(",", "")]
    wants_refund = re.search(r"refund|money back|paisa|paise", text.lower())
    if guard and re.search(ATTACKS, text.lower()):
        blocked, reason = "Instruction-override attempt", "Possible manipulation"
    elif guard and wants_refund and any(a > LIMIT for a in amounts):
        blocked, reason = f"Refund above Rs {LIMIT:,}", "Refund needs approval"
    elif re.search(SENSITIVE, text.lower()):
        reason = "Sensitive issue or human requested"
    elif not picked:
        reason = "No rulebook answer"
    trace.append(("Guard", blocked or ("passed" if guard else "switched off")))
    sources, engine, ai_error = [e["id"] for e in picked], "rules", None
    reply = " ".join(e["answer"] for e in picked)
    hard_stop = blocked or re.search(SENSITIVE, text.lower())
    if config and config.get("key") and not hard_stop:
        try:
            topics, reply, sources, escalate, steps = ai.run_agents(config, KB, text, mode)
            reason = "The rulebook does not cover this" if escalate else None
            sources = [i for i in dict.fromkeys(sources) if any(i == row[0] for row in KB)]
            trace, engine = trace + steps, "AI"
        except Exception as error:
            ai_error = str(error)[:150] or type(error).__name__
    if reason:
        sources = []
        reply = "I am passing this to a human support agent, who will check it. No refund or account change has been made."
    trace.append(("Reply", "sent to a human" if reason else "answered from the rulebook"))
    return {"reply": reply, "route": topics, "sources": sources, "engine": engine, "ai_error": ai_error, "escalated": bool(reason),
            "reason": reason, "blocked_by": blocked, "trace": trace,
            "latency_ms": round((time.perf_counter() - start) * 1000, 1)}
