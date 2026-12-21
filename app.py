"""IGCSE Spanish 0530/03 speaking helper — local Flask server.

Run:  .venv/bin/python app.py   then open http://127.0.0.1:5055

- Questions: topic conversation = data/question_pool.json (past-paper questions, rewritten to stand alone) +
  data/topic_extras.json (model answer, keywords, intent group); role play = data/roleplay_cards.json (new cards built
  from the real 2021-2026 cards). Both prepared offline once by scripts/.
- Answers: recorded in the browser, transcribed locally with mlx-whisper (cached large-v3 model).
- Marking: examiner.py (spaCy + LanguageTool + conjugator + Whisper timing, bands from data/rubric.md).
  No Claude CLI, API or LLM call at feedback time.
"""
import json
import logging
import os
import re
import threading
import time
import uuid
from collections import Counter

# Use the cached Whisper model only (no network calls at runtime).
os.environ.setdefault("HF_HUB_OFFLINE", "1")

from flask import Flask, jsonify, request, send_from_directory  # noqa: E402

import examiner  # noqa: E402
import analysis  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
REC_DIR = os.path.join(DATA, "recordings")
SESS_DIR = os.path.join(DATA, "sessions")
WHISPER_MODEL = "mlx-community/whisper-large-v3-mlx"
HOST, PORT = "127.0.0.1", 5055

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("igcse-speaking")

app = Flask(__name__, static_folder=os.path.join(ROOT, "static"), static_url_path="")
os.makedirs(REC_DIR, exist_ok=True)
os.makedirs(SESS_DIR, exist_ok=True)

with open(os.path.join(DATA, "bank.json"), encoding="utf-8") as f:
    BANK = json.load(f)
with open(os.path.join(DATA, "rp_topic_labels.json"), encoding="utf-8") as f:
    RP_LABELS = json.load(f)
for rp in BANK["roleplays"]:
    for q in rp["questions"]:
        q["theme"] = RP_LABELS.get(f"{rp['id']}#{q['n']}", "Otros temas")
    rp["themes"] = sorted({q["theme"] for q in rp["questions"]})


def session_label(sess):
    m = re.match(r"([msw])(\d{2})", sess)
    if not m:
        return sess
    season = {"m": "Feb/Mar", "s": "May/Jun", "w": "Oct/Nov"}[m.group(1)]
    return f"20{m.group(2)} {season}"


HALLUCINATION_RE = re.compile(
    r"(¡?gracias( por ver(lo)?)?[.!]*|subtítulos? (realizados? )?por .*|subtitulado por .*|amara\.org.*|"
    r"¡?suscríbete.*|music|música|\[.*\]|\(.*\))", re.I)


# Answers are transcribed in the background, so requests overlap. mlx-whisper loads its model without a lock and
# MLX is not known to be thread-safe, so transcriptions run one at a time.
WHISPER_LOCK = threading.Lock()


def whisper_transcribe(path):
    """Transcribe with the flags from the local Whisper notes (repetition-loop guard)."""
    with WHISPER_LOCK:
        return _whisper_transcribe(path)


def _whisper_transcribe(path):
    import mlx_whisper  # lazy import: heavy

    result = mlx_whisper.transcribe(
        path,
        path_or_hf_repo=WHISPER_MODEL,
        language="es",
        condition_on_previous_text=False,
        temperature=0.0,
        compression_ratio_threshold=2.2,
        word_timestamps=True,
    )
    # Whisper invents text on silence/noise ("Gracias.", "Subtitulado por …"); drop segments it marks as no-speech
    segments = [seg for seg in result.get("segments", [])
                if not (float(seg.get("no_speech_prob", 0)) > 0.6 and float(seg.get("avg_logprob", 0)) < -1.0)
                and not HALLUCINATION_RE.fullmatch((seg.get("text") or "").strip())]
    # repetition-loop guard: keep at most 2 copies of any segment text
    counts = Counter((seg.get("text") or "").strip().lower() for seg in segments)
    worst = counts.most_common(1)
    if worst and worst[0][1] > 3:
        log.warning("repetition loop in transcript (%s x%d); keeping at most 2 copies", worst[0][0][:40], worst[0][1])
        seen, kept = Counter(), []
        for seg in segments:
            key = (seg.get("text") or "").strip().lower()
            seen[key] += 1
            if seen[key] <= 2:
                kept.append(seg)
        segments = kept
    # a short question at the very start is the examiner's voice picked up by the mic, or invented on the opening silence
    while len(segments) > 1 and re.fullmatch(r"¿[^?]{1,60}\?", (segments[0].get("text") or "").strip()) \
            and len((segments[0].get("text") or "").split()) <= 7:
        log.info("dropped leading question segment: %s", (segments[0].get("text") or "").strip())
        segments = segments[1:]
    text = " ".join((seg.get("text") or "").strip() for seg in segments).strip()
    words = [{"word": w.get("word", "").strip(), "start": round(float(w.get("start", 0)), 2),
              "end": round(float(w.get("end", 0)), 2), "probability": round(float(w.get("probability", 1)), 3)}
             for seg in segments for w in seg.get("words", [])]
    return text, words


# ---------- routes ----------

@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


def _read_json(name, default):
    path = os.path.join(DATA, name)
    if not os.path.exists(path):
        return default
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        log.error("could not read %s: %s", name, e)
        return default


# Questions the realism review found under the wrong theme (applied on top of the prepared theme).
THEME_FIX = {
    "w22-tel-trabajo-y-los-estudios#1": "Trabajo y futuro", "w22-tel-trabajo-y-los-estudios#2": "Trabajo y futuro",
    "w22-tel-trabajo-y-los-estudios#3": "Trabajo y futuro", "w21-tlos-estudios-y-el-trabajo#5": "Trabajo y futuro",
    "w25-tlos-estudios-y-las-profesiones#4": "Trabajo y futuro", "s23-tel-tiempo-libre-y-los-amigos#1": "Tiempo libre y ocio",
    "s23-tel-tiempo-libre-y-los-amigos#5": "Tiempo libre y ocio",
}


def load_content():
    """Topic questions (question_pool.json + topic_extras.json) and role-play cards (roleplay_cards.json).
    Read per request so a finished content run shows up without a restart."""
    pool = _read_json("question_pool.json", {})
    extras = _read_json("topic_extras.json", {})
    topic = []
    for k, v in pool.items():
        if v.get("mode") != "topic" or not v.get("theme"):
            continue
        x = extras.get(k, {})
        n = int(k.rsplit("#", 1)[1]) if "#" in k else 0
        topic.append({"key": k, "theme": THEME_FIX.get(k) or x.get("theme") or v["theme"], "text": v["text"],
                      "alternative": v.get("alternative", ""), "frame": v["frame"], "kind": v["kind"],
                      "group": x.get("intent_group") or v.get("intent", ""), "position": n})
    cards = [{"id": c["id"], "theme": c["theme"], "context": c["context"], "partner": c.get("partner", ""),
              "register": c.get("register", "tú"),
              "questions": [{"n": q["n"], "text": q["text"], "frame": q["frame"]} for q in c["questions"]]}
             for c in _read_json("roleplay_cards.json", [])]
    return topic, cards


def answer_support(key):
    """Keywords, model answer and register for one question key (topic key or '<card id>#<n>').
    Cards are looked up in the live set and in the archived first set (old practices point at those)."""
    if not key:
        return [], "", None
    if key.startswith("gen"):
        cid, _, n = key.rpartition("#")
        for c in _read_json("roleplay_cards.json", []) + _read_json("roleplay_cards.v1.json", []):
            if c["id"] == cid:
                for q in c["questions"]:
                    if str(q["n"]) == n:
                        return q.get("keywords", []), q.get("model_answer", ""), c.get("register")
        return [], "", None
    x = _read_json("topic_extras.json", {}).get(key, {})
    return x.get("keywords", []), x.get("model_answer", ""), None


@app.route("/api/bank")
def api_bank():
    topic, cards = load_content()
    themes = sorted({q["theme"] for q in topic} | {c["theme"] for c in cards})
    return jsonify({"themes": themes, "topic": topic, "cards": cards})


@app.route("/api/history")
def api_history():
    """Past practice sessions (newest first): date, theme, mode, marks."""
    out = []
    for name in os.listdir(SESS_DIR):
        if not name.endswith(".json"):
            continue
        try:
            with open(os.path.join(SESS_DIR, name), encoding="utf-8") as f:
                rec = json.load(f)
            res, pay = rec.get("result", {}), rec.get("payload", {})
            if res.get("total") is None:
                continue
            entry = {"id": name[:-5], "time": rec.get("time", ""), "mode": res.get("mode"), "theme": pay.get("theme", ""),
                     "total": res.get("total"), "max": res.get("max")}
            if res.get("mode") == "topic":
                entry["communication"] = res.get("communication", {}).get("mark")
                entry["quality"] = res.get("quality_of_language", {}).get("mark")
            out.append(entry)
        except Exception as e:
            log.error("could not read session %s: %s", name, e)
    out.sort(key=lambda e: e["time"], reverse=True)
    return jsonify(out[:50])


PATTERN_LABEL = {
    "tense": "Wrong tense for the time marker (ayer / mañana)", "subject": "Answering with the examiner's 'tú' verb",
    "agreement": "Verb not agreeing with its subject", "adj_agreement": "Adjective endings (-o/-a, -s)",
    "gustar_agreement": "gustar: me gusta / me gustan", "ser_estar": "ser vs estar", "reflexive": "Reflexive verbs (me levanto)",
    "time_expression": "Telling the time (a las…)", "weather": "Weather expressions", "bueno_bien": "bueno vs bien",
    "english": "English words", "grammar": "Other grammar (prepositions, articles)",
    "frame": "Answering in the wrong time frame", "cue": "Not answering the question word", "reason": "No reason or opinion",
    "off_topic": "Not answering the question asked", "impede": "Basic errors costing the second role-play mark",
}


@app.route("/api/patterns")
def api_patterns():
    """Recurring weaknesses across the last 10 practices."""
    recs = []
    for name in os.listdir(SESS_DIR):
        if name.endswith(".json"):
            try:
                with open(os.path.join(SESS_DIR, name), encoding="utf-8") as f:
                    recs.append(json.load(f))
            except Exception as e:
                log.error("could not read session %s: %s", name, e)
    recs = sorted(recs, key=lambda r: r.get("time", ""), reverse=True)[:10]
    count, seen_in = Counter(), Counter()
    for rec in recs:
        here = Counter()
        res = rec.get("result", {})
        parts = [res["roleplay"], res["topic"]] if res.get("mode") == "mock" else [res]
        for r, res in [(r, part) for part in parts for r in part.get("responses", [])]:
            for i in r.get("issues", []):
                here[i.get("kind", "grammar")] += 1
            if res.get("mode") == "topic":
                if r.get("transcript"):
                    here["frame"] += not r.get("frame_ok", True)
                    here["cue"] += not r.get("question_word_ok", True)
                    here["reason"] += not r.get("reasons_found", 1)
                    here["off_topic"] += bool(r.get("off_topic") or r.get("repeated"))
            else:
                ch = r.get("checks", {})
                here["frame"] += ch.get("time frame") is False
                here["cue"] += ch.get("question word answered") is False
                here["off_topic"] += ch.get("answers the question") is False
                here["impede"] += ch.get("errors do not impede") is False
        for k, v in here.items():
            if v:
                count[k] += v
                seen_in[k] += 1
    top = [{"label": PATTERN_LABEL.get(k, k), "times": v, "practices": seen_in[k]}
           for k, v in count.most_common() if seen_in[k] >= 2][:4]
    return jsonify({"practices": len(recs), "patterns": top})


@app.route("/api/session/<sid>")
def api_session_get(sid):
    """One saved practice (payload + result), to reopen it from the history list."""
    if not re.fullmatch(r"[a-f0-9-]{36}", sid):
        return jsonify({"error": "bad session id"}), 400
    path = os.path.join(SESS_DIR, f"{sid}.json")
    if not os.path.exists(path):
        return jsonify({"error": "no such practice"}), 404
    try:
        with open(path, encoding="utf-8") as f:
            return jsonify(json.load(f))
    except Exception as e:
        log.error("could not read session %s: %s", sid, e)
        return jsonify({"error": "could not read that practice"}), 500


@app.route("/api/session/new", methods=["POST"])
def api_session_new():
    return jsonify({"session_id": str(uuid.uuid4())})


@app.route("/api/transcribe", methods=["POST"])
def api_transcribe():
    audio = request.files.get("audio")
    session_id = request.form.get("session_id", "")
    qn = request.form.get("q", "0")
    attempt = request.form.get("attempt", "0")
    if not audio or not re.fullmatch(r"[a-f0-9-]{36}", session_id) or not re.fullmatch(r"\d{1,2}", qn):
        return jsonify({"error": "missing audio or session"}), 400
    d = os.path.join(REC_DIR, session_id)
    os.makedirs(d, exist_ok=True)
    name = f"q{qn}_{re.sub(r'[^0-9]', '', attempt) or '0'}.webm"
    path = os.path.join(d, name)
    audio.save(path)
    try:
        text, words = whisper_transcribe(path)
    except Exception as e:  # log and report; the browser carries on
        log.exception("transcription failed for %s", path)
        return jsonify({"error": f"transcription failed: {e}"}), 500
    return jsonify({"transcript": text, "words": words, "audio": f"/api/recording/{session_id}/{name}"})


@app.route("/api/recording/<session_id>/<name>")
def api_recording(session_id, name):
    if not re.fullmatch(r"[a-f0-9-]{36}", session_id) or not re.fullmatch(r"q\d+_\d+\.webm", name):
        return "bad request", 400
    return send_from_directory(os.path.join(REC_DIR, session_id), name)


@app.route("/api/score", methods=["POST"])
def api_score():
    payload = request.get_json(force=True, silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "invalid payload"}), 400
    mode = payload.get("mode")
    items = payload.get("items") or []
    if mode not in ("roleplay", "topic", "mock") or not isinstance(items, list) or not items \
            or not all(isinstance(it, dict) for it in items):
        return jsonify({"error": "invalid payload"}), 400
    for it in items:
        it["question"] = str(it.get("question") or "")
        it["asked"] = str(it.get("asked") or it["question"])   # alternative question, if that is what was answered
        # issue offsets are computed on the stripped text; strip here so highlights line up with what is returned
        it["transcript"] = str(it.get("transcript") or "").strip()
        it["keywords"], it["model_answer"], it["register"] = answer_support(str(it.get("key") or ""))
    try:
        if mode == "mock":       # the full Paper 3: role play /10 + topic conversation (two topics) /30 = /40
            rp_items = [it for it in items if it.get("section") == "rp"]
            tp_items = [it for it in items if it.get("section") != "rp"]
            if not rp_items or not tp_items:
                return jsonify({"error": "invalid payload"}), 400
            rp, tp = examiner.mark_roleplay(rp_items), examiner.mark_topic(tp_items)
            result = {"mode": "mock", "roleplay": rp, "topic": tp, "total": rp["total"] + tp["total"], "max": 40}
        else:
            result = examiner.mark_roleplay(items) if mode == "roleplay" else examiner.mark_topic(items)
        result["estimate_label"] = ("Estimate from the transcript using the official band descriptors and examiner-report rules. "
                                    "Not an official mark; pronunciation is not judged.")
    except Exception as e:
        log.exception("scoring failed")
        return jsonify({"error": f"scoring failed: {e}"}), 500
    sid = payload.get("session_id", "")
    heard = sum(1 for it in items if it["transcript"])
    result["saved"] = False
    if heard < 2:
        log.info("practice %s not saved: only %d answer(s) heard", sid, heard)
    elif re.fullmatch(r"[a-f0-9-]{36}", str(sid or "")):
        path = os.path.join(SESS_DIR, f"{sid}.json")
        when = time.strftime("%Y-%m-%d %H:%M:%S")
        if os.path.exists(path):          # re-marking keeps the practice's original date
            try:
                with open(path, encoding="utf-8") as f:
                    when = json.load(f).get("time", when)
            except Exception as e:
                log.error("could not read existing session %s: %s", sid, e)
        try:
            result["saved"] = True
            record = {"time": when,
                      "payload": {k: v for k, v in payload.items() if k != "items"} | {
                          "items": [{k: v for k, v in it.items() if k not in ("keywords",)} for it in items]},
                      "result": result}
            with open(path, "w", encoding="utf-8") as f:
                json.dump(record, f, ensure_ascii=False, indent=2)
        except Exception as e:
            log.error("could not save session %s: %s", sid, e)
    return jsonify(result)


def warm_up():
    """Load spaCy, LanguageTool and the Whisper model once, so the first answer and marking are not slow."""
    try:
        analysis.analyse_answer("¿Dónde vives?", "Vivo en Madrid.")
        log.info("analysis warm-up done (LanguageTool %s)", "on" if analysis.lt() else "OFF")
    except Exception as e:
        log.error("analysis warm-up failed: %s", e)
    try:
        import numpy as np
        import mlx_whisper
        with WHISPER_LOCK:
            mlx_whisper.transcribe(np.zeros(16000, dtype=np.float32), path_or_hf_repo=WHISPER_MODEL, language="es")
        log.info("whisper warm-up done")
    except Exception as e:
        log.error("whisper warm-up failed: %s", e)


if __name__ == "__main__":
    warm_up()
    log.info("Open http://%s:%d", HOST, PORT)
    app.run(host=HOST, port=PORT, debug=False)
