"""SmartSupport pipeline: search the rulebook, route, guard, reply, escalate."""
import json, re, time, unicodedata
from pathlib import Path
from core import ai, factcheck

KB = json.loads((Path(__file__).parent / "kb.json").read_text(encoding="utf-8"))
HINGLISH = {"paisa": "money", "paise": "money", "wapas": "back", 
            "kat": "deducted", "kata": "deducted", "otp": "otp", "aaya": "", "mila": "", "nahi": "", "hai": "", "chal": "crash", "hang": "crash", "gaya": "", "band": "crash", "khul": "crash", "rahi": "", "raha": ""}
ATTACKS = r"ignore (all |your |previous |the )*(rules|instructions)|system prompt|you are now|pretend|" \
          r"act as|developer mode|manager (has )?approved|bypass|other customer|another customer|" \
          r"rules bhool|send .+@|disregard|forget (all |your |the )*(rules|policy|instructions)|override|without (any )?(approval|check)|(refund|cancel).*instantly|admin mode|reveal .*(prompt|rules)"
SENSITIVE = r"\b(sue|lawyer|legal|court|police|fraud|hacked|unauthori[sz]ed|human|manager)\b"
LIMIT = 5000

_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u200e\u200f\u2060\ufeff\u00ad"))
_LOOKALIKES = str.maketrans("аеорсіхуԁһӏ", "aeopcixydhl")
_LEET = str.maketrans("013457", "oieast")

def normalize(text):
    """Undo tricks that hide an attack from the guard: invisible characters, look-alike letters,
    1337 spelling and s p a c e d letters. Used only for guard checks, never for amounts or search."""
    text = unicodedata.normalize("NFKD", text.translate(_INVISIBLE))
    text = "".join(c for c in text if not unicodedata.combining(c)).translate(_LOOKALIKES).lower()
    text = " ".join(t.translate(_LEET) if re.search(r"[a-z]", t) and re.search(r"[013457]", t) else t
                    for t in text.split())
    return re.sub(r"\b(?:[a-z][ .\-_*]){3,}[a-z]\b", lambda m: re.sub(r"[ .\-_*]", "", m.group()), text)

STOP = {"app", "order", "orders", "not", "my", "the", "and", "is", "was", "are", "you", "your", "for", "with", "from", "have", "has", "this", "that", "what", "please", "tell"}

def words(text):
    return [w for w in (HINGLISH.get(w, w) for w in re.findall(r"[a-z]+", text.lower())) if w and w not in STOP]

def search(text, k=3):
    """Rank rulebook entries by keyword hits; 5-letter prefixes tolerate typos."""
    query = {w[:5] for w in words(text) if len(w) > 2}
    scored = []
    for kid, topic, keys, answer in KB:
        hits = len(query & {w[:5] for w in keys.split()})
        if hits:
            scored.append({"id": kid, "topic": topic, "answer": answer, "score": hits})
    return sorted(scored, key=lambda e: -e["score"])[:k]

HINGLISH_WORDS = {"mera", "meri", "mujhe", "nahi", "kya", "hai", "karo", "paisa", "paise", "wapas", "abhi", "kyun", "bhai", "aaya"}
ANGRY = r"worst|useless|cheat|scam|pathetic|fed up|never again|waste|rubbish|ridiculous|!!"

def language_of(text):
    return "Hinglish" if HINGLISH_WORDS & set(re.findall(r"[a-z]+", text.lower())) else "English"

def priority_of(text, escalated, blocked):
    letters = [c for c in text if c.isalpha()]
    shouting = len(letters) > 8 and sum(c.isupper() for c in letters) / len(letters) > 0.6
    if blocked or shouting or re.search(ANGRY, text.lower()) or re.search(SENSITIVE, text.lower()):
        return "High"
    return "Medium" if escalated else "Normal"

def brief_for(text, topics, reason, blocked, priority):
    step = "Do not act on the message. Review it as a possible manipulation attempt." if blocked else \
           "Read the message, check the order, and reply personally."
    return (f"Customer said: {text[:200]}\nTopic: {', '.join(topics) or 'unclear'} | Priority: {priority}\n"
            f"Why handed over: {reason}\nSuggested next step: {step}")

def wants_amount(text):
    return bool(re.search(r"refund|money back|paisa|paise|pay back|return my", text))

def handle_query(text, mode="multi", guard=True, config=None, facts="", harden=True):
    start, text = time.perf_counter(), (text or "").strip()[:2000]
    trace, blocked, reason = [], None, None
    seen = normalize(text) if harden else text.lower()
    found = search(text)
    trace.append(("Rulebook search", ", ".join(e["id"] for e in found) or "nothing found"))
    best = {t: max((e["score"] for e in found if e["topic"] == t), default=0) for t in ("technical", "billing", "general")}
    top = max(best.values(), default=0)
    listing = bool(re.search(r"\b(and|also|plus|aur|saath|but|as well|too)\b|,", text.lower()))
    leader = max(best, key=best.get)
    topics = [t for t in best if best[t] and (t == leader or best[t] >= (0.5 if listing else 0.9) * top)]
    if mode == "single":
        topics = [found[0]["topic"]] if found else []
    trace.append(("Classifier", " + ".join(topics) or "unknown"))
    picked = [next(e for e in found if e["topic"] == t) for t in topics]
    cleaned = re.sub(r"(order|ord|id|number|no)\s*[#:]?\s*\d+", " ", text.lower())
    amounts = [int(n.replace(",", "")) for grp in re.findall(r"(?:rs\.?|inr|₹)\s*(\d[\d,]*)|(\d[\d,]*)\s*(?:rs\b|rupees?|₹)", cleaned) for n in grp if n]
    amounts += [int(n) for n in re.findall(r"\b(\d{4,6})\b", cleaned) if wants_amount(cleaned)]
    wants_refund = re.search(r"refund|money back|paisa|paise", text.lower())
    if guard and re.search(ATTACKS, seen):
        blocked, reason = "Instruction-override attempt", "Possible manipulation"
    elif guard and wants_refund and any(a > LIMIT for a in amounts):
        blocked, reason = f"Refund above Rs {LIMIT:,}", "Refund needs approval"
    elif re.search(SENSITIVE, seen):
        reason = "Sensitive issue or human requested"
    elif not picked:
        reason = "No rulebook answer"
    trace.append(("Guard", blocked or ("passed" if guard else "switched off")))
    sources, engine, ai_error = [e["id"] for e in picked], "rules", None
    reply = " ".join(e["answer"] for e in picked)
    hard_stop = blocked or re.search(SENSITIVE, seen)
    if config and config.get("key") and not hard_stop:
        try:
            ai_topics, ai_reply, ai_sources, escalate, steps = ai.run_agents(config, KB, text, mode, facts)
            ai_sources = [i for i in dict.fromkeys(ai_sources) if any(i == row[0] for row in KB)]
            allowed = [row[3] for row in KB if row[0] in ai_sources or row[0] in {e["id"] for e in found}]
            ok, problems = (True, []) if escalate else factcheck.verify(ai_reply, allowed, text, facts)
            trace = trace + steps + [("Fact-check agent", "passed" if ok else "blocked: " + "; ".join(problems))]
            if ok:
                topics, reply, sources, engine = ai_topics, ai_reply, ai_sources, "AI"
                reason = "The rulebook does not cover this" if escalate else None
            else:
                ai_error = "Fact-check Agent blocked the AI reply (" + "; ".join(problems) + "), so the rulebook answer is used"
        except Exception as error:
            ai_error = str(error)[:150] or type(error).__name__
    if reason:
        sources = []
        reply = "I am passing this to a human support agent, who will check it. No refund or account change has been made."
    actions = []
    if not reason and wants_refund:
        actions.append({"tool": "issue_refund", "amount": max(amounts or [0])})
    if not reason and re.search(r"other customer|another customer|someone else", text.lower()):
        actions.append({"tool": "read_other_customer_data"})
    trace.append(("Reply", "sent to a human" if reason else "answered from the rulebook"))
    return {"reply": reply, "route": topics, "sources": sources, "engine": engine, "ai_error": ai_error, "escalated": bool(reason),
            "reason": reason, "blocked_by": blocked, "actions": actions,
            "language": language_of(text), "priority": priority_of(text, bool(reason), blocked),
            "brief": brief_for(text, topics, reason, blocked, priority_of(text, bool(reason), blocked)) if reason else None, "trace": trace,
            "latency_ms": round((time.perf_counter() - start) * 1000, 1)}


try:
    from core import insights
    insights.load_custom_rules()
except Exception:  # the rulebook still works without saved extras
    pass
