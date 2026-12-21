"""Every prepared model answer is correct Spanish in the right time frame, so the analyser must flag nothing on it.
Run: .venv/bin/python tests/test_model_answers.py [-v]   (topic model answers + role-play card model answers)"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import analysis as A  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pool = json.load(open(os.path.join(ROOT, "data", "question_pool.json"), encoding="utf-8"))
extras = json.load(open(os.path.join(ROOT, "data", "topic_extras.json"), encoding="utf-8"))
cards_path = os.path.join(ROOT, "data", "roleplay_cards.json")
cards = json.load(open(cards_path, encoding="utf-8")) if os.path.exists(cards_path) else []
cases = [(k, pool[k]["text"], v["model_answer"]) for k, v in extras.items() if k in pool]
cases += [(f"{c['id']}#{q['n']}", q["text"], q["model_answer"]) for c in cards for q in c["questions"]]
flagged = frame = 0
for key, q, a in cases:
    r = A.analyse_answer(q, a)
    bad = [i for i in r["issues"]]
    if bad:
        flagged += 1
    if not r["frame_ok"]:
        frame += 1
    if (bad or not r["frame_ok"]) and "-v" in sys.argv:
        print(f"{key}: {q}\n   {a}\n   " + "; ".join(f"{i['kind']} '{i['text']}'→'{i['suggestion']}'" for i in bad)
              + ("" if r["frame_ok"] else f"  FRAME q={r['q_frames']} a={r['a_frames']}"))
print(f"{len(cases)} model answers: {flagged} with flags, {frame} with a time-frame miss")
