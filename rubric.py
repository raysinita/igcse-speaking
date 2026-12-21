"""Rule-based marking for 0530/03 Speaking. Implements data/rubric.md. No external calls.

All marks are estimates from transcript proxies; every result is labelled as such.
"""
import re

FILLERS = {"eh", "em", "um", "uh", "mm", "ah", "ehm", "pues", "bueno", "no", "sé", "se"}

# ---------- text helpers ----------

def norm(text):
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def words(text):
    return re.findall(r"[a-záéíóúüñ]+", norm(text))


def strip_pause(q):
    return re.sub(r"\s*\[PAUSA\]\s*", " ", q or "").strip()


# ---------- time frame ----------

PAST_Q = r"\b(fuiste|hiciste|compraste|llegaste|usaste|pasó|viste|comiste|tuviste|fuiste|hiciste|has comprado|has hecho|la última vez|ayer|el año pasado|hace|hiciste|estabas|pasó)\b"
FUT_Q = r"\b(vas a|vas a ir|planes|mañana|la semana que viene|el próximo|próximo|en el futuro|te gustaría|preferirías|cuando seas|vuelves|vamos a|vas a hacer|te gustaría)\b"
PAST_A = r"\b(ayer|anoche|la última vez|el año pasado|hace|fui|fue|fuimos|hice|hicimos|comí|comió|comimos|vi|vimos|compré|compró|tuve|tuvo|llegué|llegó|estuve|estuvo|hablé|hablamos|jugué|jugamos|viajé|viajó)\b|\w+(aste|iste|amos|aron|ieron|imos)\b|\b\w{2,}é\b|\b\w{2,}ó\b"
FUT_A = r"\b(voy a|vas a|va a|vamos a|van a|iré|irás|irá|iremos|tendré|haré|mañana|la semana que viene|el próximo|el año que viene|en el futuro|pasado mañana)\b|\w+ré\b|\w+rás\b|\w+rá\b"


def q_time_frame(question):
    q = norm(question)
    if re.search(PAST_Q, q):
        return "past"
    if re.search(FUT_Q, q):
        return "future"
    return "present"


def a_time_frame(answer):
    a = norm(answer)
    if re.search(FUT_A, a):
        return "future"
    if re.search(PAST_A, a):
        return "past"
    return "present"


PRETERITE_VERB = r"\b(\w{2,}(é|aste|ó|amos|aron|í|iste|ió|imos|ieron)|fui|fue|fuimos|fueron|hice|hizo|hicimos|comí|comió|vi|vio|vimos|compré|compró|tuve|tuvo|estuve|estuvo|llegué|llegó|jugué|jugó)\b"
PRESENT_CUE = r"\b(voy|vas|va|vamos|van|como|hago|tengo|vivo|estoy|soy|es|son|está|están|suelo|prefiero|me gusta|me gustan)\b"


def time_frame_ok(question, answer):
    """Checked sentence by sentence, so a present-tense first part is not hidden by a past-tense second part."""
    qt = q_time_frame(question)
    sentences = [x for x in re.split(r"[.?!;]+", norm(answer)) if words(x)]
    if not sentences:
        return False
    if qt == "past":
        # every sentence that talks about an event must have a past cue; present-only sentences are a mismatch
        for sent in sentences:
            # verb-form check only: time words like "el año pasado" do not make a present-tense verb past
            if re.search(PRESENT_CUE, sent) and not re.search(PRETERITE_VERB, sent):
                return False
        return a_time_frame(answer) == "past"
    if qt == "future":
        return a_time_frame(answer) == "future"
    # present question: a past-tense answer is a mismatch
    return a_time_frame(answer) != "past"


# ---------- interrogatives ----------

CUE = [
    (r"¿\s*cuándo", r"\b(a las|el |los |la |ayer|anoche|mañana|hoy|la semana|el año|hace|desde|cada|por la|en (verano|invierno|primavera|otoño|enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)|lunes|martes|miércoles|jueves|viernes|sábado|domingo|\d)\b", "a time or date"),
    (r"¿\s*(dónde|adónde|de dónde)", r"\b(en|a|de|por|allí|aquí|allá|cerca|casa|del|de la|al)\b", "a place"),
    (r"¿\s*cómo", r"\b(muy|bastante|bien|mal|regular|bueno|buena|grande|pequeño|pequeña|rápido|caro|barato|con|en|sí|no|alto|bajo|bonito|bonita|a pie|en coche|en tren|en avión)\b", "a description or manner"),
    (r"¿\s*(quién|con quién)", r"\b(con|mi|mis|mi amigo|mi amiga|mi madre|mi padre|mi hermano|mi hermana|solo|sola|nadie|amigos|familia|mis padres|mi|tu)\b", "a person"),
    (r"¿\s*(cuánto|cuánta|cuántos|cuántas)", r"(\d|\b(un|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|mucho|mucha|poco|poca|euros|€)\b)", "a number or amount"),
    (r"¿\s*por qué", r"\b(porque|ya que|por|es que|pues|como)\b", "a reason"),
    (r"¿\s*(qué|cuál|cuáles)", r"\b[a-záéíóúñ]{3,}\b.*\b[a-záéíóúñ]{3,}\b", "a thing or activity"),
]


def interrogative_cues(question):
    q = norm(question)
    hits = []
    for pattern, cue, label in CUE:
        if re.search(pattern, q):
            hits.append((cue, label))
    return hits


def cue_present(question, answer):
    """True if every interrogative in the question has at least one matching cue in the answer."""
    a = norm(answer)
    hits = interrogative_cues(question)
    if not hits:
        return True, []
    missing = []
    for cue, label in hits:
        if not re.search(cue, a):
            missing.append(label)
    return (len(missing) == 0), missing


# ---------- role play ----------

def score_roleplay_response(question, answer, two_part):
    """Return dict: mark (0-2), reasons (list), checks (dict of pass/fail)."""
    w = words(answer)
    checks = {}
    reasons = []
    if len(w) < 2 or all(x in FILLERS for x in w):
        return {"mark": 0, "checks": {"answer": False}, "reasons": ["No creditable answer was detected."]}
    checks["answer"] = True
    cue_ok, missing = cue_present(question, answer)
    checks["question_word"] = cue_ok
    if not cue_ok:
        reasons.append("The answer does not cover " + " and ".join(missing) + " asked by the question word.")
    tf_ok = time_frame_ok(question, answer)
    checks["time_frame"] = tf_ok
    if not tf_ok:
        qt = q_time_frame(question)
        want = {"past": "the past (e.g. fui, hice, comí, ayer, el año pasado)",
                "future": "the future (e.g. voy a + infinitive, mañana, la semana que viene)",
                "present": "the present"}[qt]
        reasons.append(f"The question is about {qt} time; your answer is not in {want}.")
    part_ok = True
    if two_part:
        # both parts answered: at least two separate clauses or a reason/second cue
        part_ok = len(re.findall(r"[.,;!?]", answer)) >= 1 or len(w) >= 8
        checks["second_part"] = part_ok
        if not part_ok:
            reasons.append("The second part of the question seems to be missing.")
    if not cue_ok or not tf_ok or not part_ok:
        mark = 1
    else:
        mark = 2
    if mark == 2:
        reasons.insert(0, "Information communicated accurately with the right time frame.")
    return {"mark": mark, "checks": checks, "reasons": reasons}


def score_roleplay(items):
    """items: [{n, question, transcript, two_part}] -> {total, max, responses:[...]}"""
    responses = []
    for it in items:
        r = score_roleplay_response(it["question"], it.get("transcript", ""), it.get("two_part", "[PAUSA]" in (it.get("raw_question") or "")))
        responses.append({"n": it["n"], "mark": r["mark"], "checks": r["checks"], "reasons": r["reasons"],
                          "time_frame_expected": q_time_frame(it["question"])})
    total = sum(r["mark"] for r in responses)
    return {"mode": "roleplay", "total": total, "max": 2 * len(responses), "responses": responses}


# ---------- topic conversations ----------

REASON_RE = r"\b(porque|ya que|por eso|creo que|pienso que|me gusta|no me gusta|me encanta|prefiero|en mi opinión|para mí|es que|aunque|considero que|me parece|me gustaría|lo mejor|lo peor|lo bueno|lo malo|odio|prefiero)\b"
STRUCT = {
    "preterite": r"\b\w{2,}(é|aste|ó|amos|aron|í|iste|ió|imos|ieron)\b",
    "imperfect": r"\b(\w+aba|\w+aban|\w+ía|\w+ían|era|eran|estaba|estaban|tenía|tenían)\b",
    "ir a + infinitive": r"\b(voy a|vas a|va a|vamos a|van a)\s+\w+",
    "simple future": r"\b\w+(ré|rás|rá|remos|rán)\b",
    "conditional": r"\b\w+(ría|rías|ríamos|rían)\b|me gustaría",
    "present perfect": r"\b(he|has|ha|hemos|han)\s+\w+(ado|ido)\b",
    "gustar/encantar": r"\b(me|te|le|nos|os|les)\s+(gusta|gustan|encanta|encantan|gustó|gustaba)\b",
    "comparative": r"\b(más|menos)\b.+\bque\b",
    "relative clause": r"\b\w+\s+(que|donde|cuando)\s+\w+",
    "subjunctive": r"\b(espero que|es importante que|quiero que|ojalá|es mejor que|no creo que|para que)\b",
    "ser/estar": r"\b(soy|eres|es|somos|son|estoy|estás|está|estamos|están)\b",
}
ERROR_PATTERNS = [
    (r"\ba la (dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce)\b", "time: use 'a las' with hours above one (e.g. a las dos)"),
    (r"\bhace (lluvia|nieve)\b", "weather: use 'llueve' / 'nieva', not 'hace lluvia' / 'hace nieve'"),
    (r"\bbien (comida|hecha|rica|grande|bonita)\b", "adjective vs adverb: 'bueno/buena' before a noun, 'bien' before a verb or adjective"),
]


def score_topic(items, alternatives_used):
    """items: [{n, question, transcript, topic}] for both topics combined.
    Returns Communication /15, QoL /15 with checks and feedback."""
    answers = [it.get("transcript", "") or "" for it in items]
    n = max(1, len(items))

    # --- Communication
    relevant = [a for a in answers if len(words(a)) >= 4]
    relevance = len(relevant) / n
    lengths = [len(words(a)) for a in answers]
    mean_len = sum(lengths) / n
    if mean_len >= 18:
        dev = 1.0
    elif mean_len >= 12:
        dev = 0.7
    elif mean_len >= 7:
        dev = 0.4
    else:
        dev = 0.15
    reasons = sum(len(re.findall(REASON_RE, norm(a))) for a in answers)
    reason_score = min(1.0, reasons / max(1, n * 0.6))  # ~0.6 reasons per answer = full
    tf_rate = sum(time_frame_ok(it["question"], it.get("transcript", "")) for it in items) / n
    comm_raw = 15 * (0.30 * relevance + 0.30 * dev + 0.25 * reason_score + 0.15 * tf_rate)
    penalty = max(0, min(3, (alternatives_used - 2) * 0.5)) if alternatives_used > 2 else 0
    comm = max(0.0, min(15.0, comm_raw - penalty))

    # --- Quality of Language
    all_text = " ".join(answers)
    structs = {name: bool(re.search(pat, norm(all_text))) for name, pat in STRUCT.items()}
    struct_count = sum(structs.values())
    tokens = [w for w in words(all_text) if len(w) >= 4]
    distinct = len(set(tokens))  # distinct content words; ratio-based measures are length-sensitive
    ttr = distinct
    vocab_bucket = 0.2 if distinct < 20 else (0.6 if distinct < 40 else 1.0)
    sentences = [s for s in re.split(r"[.?!]+", all_text) if words(s)]
    msl = (sum(len(words(s)) for s in sentences) / len(sentences)) if sentences else 0
    sent_bucket = 0.2 if msl < 6 else (0.6 if msl <= 10 else 1.0)
    errors = []
    for pat, msg in ERROR_PATTERNS:
        if re.search(pat, norm(all_text)):
            errors.append(msg)
    qol_raw = 15 * (0.40 * (struct_count / 10) + 0.35 * vocab_bucket + 0.25 * sent_bucket)
    qol = max(0.0, min(15.0, qol_raw - 0.3 * len(errors)))

    return {
        "mode": "topic",
        "communication": {"mark": round(comm, 1), "max": 15, "band": band(comm),
                          "details": {"relevance": round(relevance, 2), "mean_words": round(mean_len, 1),
                                      "reasons_found": reasons, "time_frame_rate": round(tf_rate, 2),
                                      "alternatives_used": alternatives_used}},
        "quality_of_language": {"mark": round(qol, 1), "max": 15, "band": band(qol),
                                "details": {"structures": [k for k, v in structs.items() if v],
                                            "structure_count": struct_count,
                                            "distinct_content_words": ttr, "mean_sentence_words": round(msl, 1),
                                            "errors_flagged": errors}},
        "total": round(comm + qol, 1), "max": 30,
    }


def band(mark):
    if mark >= 13:
        return "Very good (13–15)"
    if mark >= 10:
        return "Good (10–12)"
    if mark >= 7:
        return "Satisfactory (7–9)"
    if mark >= 4:
        return "Weak (4–6)"
    if mark >= 1:
        return "Poor (1–3)"
    return "No creditable response"


# ---------- feedback assembly ----------

TIPS = {
    "time_frame": "Listen to the time frame in each question (past, present, future) and answer in the same time frame. Examiners flag this every year.",
    "question_word": "Answer the exact question word: ¿cuándo? needs a time, ¿dónde? a place, ¿cuánto? an amount, ¿con quién? a person.",
    "second_part": "When a question has two parts (… ¿Por qué?), answer both parts. Examiners pause for the first part, then ask the second.",
    "development": "Topic conversations reward development: add a reason, an opinion or an example to each answer, not just the fact.",
    "reasons": "Use 'porque' or 'ya que' to justify your opinions; examiners look for explanations in the top bands.",
    "alternatives": "Use the alternative question only if you cannot answer the first. Answer the first question when you can.",
    "structures": "Use a wider range of structures: a past tense, a future (voy a / iré), a conditional (me gustaría) and a 'porque' clause.",
    "vocabulary": "Vary your vocabulary; avoid repeating the same few words.",
    "errors": "Check the flagged patterns below; they are reliable errors that examiners mention.",
}


def strengths_and_fixes(rp=None, tc=None):
    strengths, fixes = [], []
    if rp:
        n_ok = sum(1 for r in rp["responses"] if r["mark"] == 2)
        strengths.append(f"{n_ok} of {len(rp['responses'])} role-play responses were fully communicated.") if n_ok else None
        for r in rp["responses"]:
            if not r["checks"].get("time_frame", True):
                fixes.append(("time_frame", TIPS["time_frame"]))
                break
        if any(not r["checks"].get("question_word", True) for r in rp["responses"]):
            fixes.append(("question_word", TIPS["question_word"]))
        if any(not r["checks"].get("second_part", True) for r in rp["responses"] if "second_part" in r["checks"]):
            fixes.append(("second_part", TIPS["second_part"]))
    if tc:
        det_c, det_q = tc["communication"]["details"], tc["quality_of_language"]["details"]
        if det_c["mean_words"] >= 10:
            strengths.append("Your answers were developed (average over 10 words).")
        if det_c["reasons_found"] >= 4:
            strengths.append("You gave reasons and opinions in several answers.")
        if det_c["mean_words"] < 10:
            fixes.append(("development", TIPS["development"]))
        if det_c["reasons_found"] < 4:
            fixes.append(("reasons", TIPS["reasons"]))
        if det_c["alternatives_used"] >= 3:
            fixes.append(("alternatives", TIPS["alternatives"]))
        if det_c["time_frame_rate"] < 0.7:
            fixes.append(("time_frame", TIPS["time_frame"]))
        if det_q["structure_count"] >= 5:
            strengths.append(f"A range of structures: {', '.join(det_q['structures'][:5])}.")
        else:
            fixes.append(("structures", TIPS["structures"]))
        if det_q["distinct_content_words"] < 20:
            fixes.append(("vocabulary", TIPS["vocabulary"]))
        if det_q["errors_flagged"]:
            fixes.append(("errors", TIPS["errors"] + " " + "; ".join(det_q["errors_flagged"])))
    seen = set()
    uniq = []
    for key, text in fixes:
        if key not in seen:
            seen.add(key)
            uniq.append(text)
    return [s for s in strengths if s][:3], uniq[:3]
