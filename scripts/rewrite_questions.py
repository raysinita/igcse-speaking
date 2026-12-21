"""One-off offline rewrite of every past-paper question into a self-contained, tagged question (Claude Code CLI, batched).

Why: the app builds new random sets of 5 from all papers, so each question must make sense on its own
(no "esta persona", no references to the card), use the tú form, and carry tags for building a realistic set.

Output: data/question_pool.json  {"<key>": {mode, theme, source, text, alternative, frame, kind, intent}}
  key    = "<topic id>#<n>" or "<roleplay id>#<n>"
  frame  = present | past | future | conditional
  kind   = fact | opinion
  intent = short Spanish label of what the question asks about (used to avoid near-duplicates in one set)
Marking does NOT use this CLI; this runs once and the result is stored. Resumable: done keys are skipped.
"""
import json
import logging
import os
import re
import subprocess
import tempfile
import time

ROOT = os.path.expanduser("~/Downloads/personal/igcse-speaking")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                    handlers=[logging.FileHandler(os.path.join(ROOT, "data", "rewrite.log")), logging.StreamHandler()])
log = logging.getLogger("rewrite")

FRAMES = {"present", "past", "future", "conditional"}
KINDS = {"fact", "opinion"}

bank = json.load(open(os.path.join(ROOT, "data", "bank.json"), encoding="utf-8"))
rp_labels = json.load(open(os.path.join(ROOT, "data", "rp_topic_labels.json"), encoding="utf-8"))
out_path = os.path.join(ROOT, "data", "question_pool.json")
pool = json.load(open(out_path, encoding="utf-8")) if os.path.exists(out_path) else {}

# groups = one topic set or one role-play card, so the model sees the context each question came from
groups = []
for t in bank["topics"]:
    groups.append({"mode": "topic", "head": f"TOPIC SET {t['id']} (topic: {t['name']})",
                   "items": [{"key": f"{t['id']}#{q['n']}", "q": q["text"], "alt": q.get("alternatives", ""),
                              "theme": t["group"]} for q in t["questions"]]})
for r in bank["roleplays"]:
    groups.append({"mode": "roleplay", "head": f"ROLE-PLAY CARD {r['id']} (scenario: {r['context']})",
                   "items": [{"key": f"{r['id']}#{q['n']}", "q": q["text"], "alt": "",
                              "theme": rp_labels.get(f"{r['id']}#{q['n']}", "")} for q in r["questions"]]})

RULES = """You are preparing questions for a Cambridge IGCSE Spanish (0530) speaking practice app.
The app mixes questions from different papers into new random sets of five, so EVERY question must stand alone.

For each input question write:
- "text": the question rewritten so it makes complete sense on its own, with NO reference to the card, the scenario,
  an earlier question or "esta persona/eso/allí/este lugar" without saying what it is. Use the tú form, addressing the
  candidate (a teenager) about their own life, even if the original was about a job interview, a shop or another person.
  Keep the original meaning, tense and level (simple IGCSE Spanish, short). Keep any two-part structure and mark the
  pause between parts with " [PAUSA] " exactly as in the input. Drop greetings and fillers ("¡Hola! Dime:", "Bueno,", "Y ").
- "alternative": for topic questions, the alternative question rewritten the same way ("" if none). For role-play, "".
- "frame": the time frame the answer needs: present | past | future | conditional (use the first part if two parts differ).
- "kind": fact (asks for information) or opinion (asks for opinion, preference or reason).
- "intent": 2-4 Spanish words naming what it asks about, e.g. "edad", "deporte favorito", "última visita al cine".
  Two questions asking the same thing must get the same intent.
Return ONLY a JSON object mapping each key to {"text","alternative","frame","kind","intent"}. No prose, no code fences.
"""


class LimitReached(Exception):
    pass


def run_batch(batch):
    lines = []
    for g in batch:
        lines.append(g["head"])
        for it in g["items"]:
            alt = f" || ALTERNATIVE: {it['alt']}" if it["alt"] else ""
            lines.append(f"{it['key']} | {it['q']}{alt}")
        lines.append("")
    prompt = RULES + "\nINPUT (mode: " + batch[0]["mode"] + ")\n\n" + "\n".join(lines)
    with tempfile.TemporaryDirectory() as cwd:
        p = subprocess.run(["/opt/homebrew/bin/claude", "-p", "--model", "sonnet", "--output-format", "json"], input=prompt,
                           capture_output=True, text=True, timeout=1200, cwd=cwd)
    j = json.loads(p.stdout) if p.stdout.strip().startswith("{") else {}
    if p.returncode != 0 or j.get("is_error"):
        msg = j.get("result") or p.stderr[:300] or p.stdout[:300]
        if j.get("api_error_status") == 429 or "limit" in str(msg).lower():
            raise LimitReached(msg)
        raise RuntimeError(msg)
    log.info("batch cost $%.3f", j.get("total_cost_usd", 0))
    res = j["result"]
    return json.loads(res[res.find("{"): res.rfind("}") + 1])


def valid(v):
    return (isinstance(v, dict) and isinstance(v.get("text"), str) and v["text"].strip().endswith(("?", "?]", "]", ".", ")"))
            and v.get("frame") in FRAMES and v.get("kind") in KINDS and isinstance(v.get("intent"), str))


def main():
    todo = [g for g in groups if any(it["key"] not in pool for it in g["items"])]
    log.info("groups to rewrite: %d (questions already done: %d)", len(todo), len(pool))
    per_batch = {"topic": 10, "roleplay": 12}
    i = 0
    while i < len(todo):
        mode = todo[i]["mode"]
        batch = []
        while i < len(todo) and todo[i]["mode"] == mode and len(batch) < per_batch[mode]:
            batch.append(todo[i])
            i += 1
        keys = {it["key"]: (g, it) for g in batch for it in g["items"]}
        try:
            obj = run_batch(batch)
            ok = 0
            for k, v in obj.items():
                if k in keys and valid(v):
                    g, it = keys[k]
                    pool[k] = {"mode": g["mode"], "theme": it["theme"], "source": it["q"],
                               "text": v["text"].strip(), "alternative": (v.get("alternative") or "").strip(),
                               "frame": v["frame"], "kind": v["kind"], "intent": v["intent"].strip().lower()}
                    ok += 1
            log.info("%s batch ending at group %d: %d/%d questions rewritten", mode, i, ok, len(keys))
        except LimitReached as e:
            log.error("usage limit reached, stopping (rerun later to resume): %s", e)
            break
        except Exception as e:
            log.error("%s batch ending at group %d failed: %s", mode, i, e)
        json.dump(pool, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        time.sleep(1)
    total = sum(len(g["items"]) for g in groups)
    log.info("done: %d/%d questions in pool", len(pool), total)


if __name__ == "__main__":
    main()
