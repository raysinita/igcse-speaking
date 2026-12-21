"""Marking and feedback for 0530/03 Speaking — deterministic, no LLM.

Uses analysis.py (spaCy + LanguageTool + conjugator + Whisper timing) and the band structure in data/rubric.md.
Marks are estimates from the transcript; the band logic follows the official descriptors.
"""
import re

import analysis as A
FILLER_ONLY = {"eh", "em", "um", "uh", "mm", "ah", "ehm", "pues", "bueno", "sé", "se", "este", "o", "y"}

# Reasons and justifications only ("me gusta" on its own is not a justification). Counted at most twice per answer.
REASON_RE = (r"\b(porque|ya que|por eso|es que|creo que|pienso que|en mi opinión|para mí|me parece que|opino que|"
             r"considero que|aunque|lo mejor es|lo peor es|lo bueno es|lo malo es|la razón es|por lo tanto|así que)\b")

NUM = r"\d|\b(una?|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|quince|dieciséis|diecisiete|dieciocho|diecinueve|veinte|treinta|cuarenta|cincuenta|cien|mil)\b"
NUM_STRICT = r"\d|\b(uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|quince|dieciséis|diecisiete|dieciocho|diecinueve|veinte|veinti\w+|treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa|cien|ciento|mil)\b"
TIME_WORDS = (r"\b(ayer|anoche|mañana|hoy|ahora|pronto|después|antes|luego|nunca|siempre|cada|hace|desde|durante|"
              r"lunes|martes|miércoles|jueves|viernes|sábados?|domingos?|semanas?|mes|meses|años?|fines? de semana|verano|invierno|"
              r"primavera|otoño|navidad|vacaciones|tarde|noche|mediodía|medianoche|próximo|próxima|pasado|pasada|que viene|"
              r"enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre|a las?)\b|\d")
# question word -> what the answer must contain (checked in this order; "a qué hora" before "qué")
CUES = [
    (r"¿\s*a qué hora", rf"\b(a las?|a la una|mediodía|medianoche|y media|y cuarto|en punto|por la (mañana|tarde|noche))\b|{NUM}", "a time (a las…)"),
    (r"¿\s*(cuándo|qué día|qué fecha)", TIME_WORDS, "a time or day"),
    (r"¿\s*(dónde|adónde|de dónde)", r"\b(cerca|lejos|aquí|allí|allá|fuera|dentro|casas?|centro|campo|ciudad|pueblo|país|hotel|"
     r"parques?|playas?|restaurantes?|cines?|tiendas?|piscinas?|museos?|colegio|instituto|estación|aeropuerto|montañas?|calle|"
     r"barrio|piso|apartamento|extranjero|costa|mar|río|lago|bosque|jardín|salón|habitación|dormitorio|cocina|oficina|"
     r"supermercado|mercado|centro comercial|biblioteca|polideportivo|gimnasio|estadio|plaza|camping|albergue|norte|sur|"
     r"este|oeste|capital|isla|región|provincia|clase|aula|patio|escuela|universidad|granja|zoo|teatro|café|cafetería|"
     r"bar|discoteca|tierra|terraza|balcón|garaje|sótano|calle)\b", "a place"),
    (r"¿\s*(con quién|quién|quiénes|para quién)", r"\b(con|mi|mis|solo|sola|nadie|amigos?|amigas?|familia|padres?|madre|"
     r"hermanos?|hermanas?|primos?|primas?|abuelos?|abuelas?|tíos?|tías?|novio|novia|compañeros?|profesor|profesora|yo|nosotros)\b", "a person"),
    (r"¿\s*(cuánto|cuánta|cuántos|cuántas)", rf"{NUM_STRICT}|\b(mucho|mucha|muchos|muchas|poco|poca|pocos|pocas|euros?|bastante|ninguno|ninguna|nada|solo uno|solo una)\b", "a number or amount"),
    (r"¿\s*por qué", r"\b(porque|ya que|es que|para|como|por eso|pues|debido)\b", "a reason (porque…)"),
    (r"¿\s*cómo", r"\b(muy|bastante|bien|mal|regular|bueno|buena|malo|mala|en|a pie|con|andando|grande|pequeño|pequeña|"
     r"\w+(oso|osa|ble|ante|ente|ito|ita|ado|ada|ido|ida))\b", "a description or how"),
    (r"¿\s*(qué|cuál|cuáles)", r"[a-záéíóúñ]{3,}", "a thing or activity"),
]


def _entities(answer):
    try:
        return {e.label_ for e in A.nlp()(answer or "").ents}
    except Exception as e:
        A.log.error("NER failed: %s", e)
        return set()


EMPTY_REASON = re.compile(r"\b(porque sí|porque no|creo que sí|creo que no|pienso que sí|pienso que no|es que no sé|porque me gusta)\b[.!]?$|"
                          r"\b(porque sí|creo que sí|creo que no|pienso que sí|pienso que no)\b")


def count_reasons(text):
    """Reasons/justifications with some content after them (max 2 per answer)."""
    t = EMPTY_REASON.sub(" ", (text or "").lower())
    n = 0
    for m in re.finditer(REASON_RE, t):
        after = re.findall(r"[a-záéíóúñ]+", t[m.end():m.end() + 60])
        if len(after) >= 2:
            n += 1
    return min(2, n)


def cue_check(question, answer):
    """Each interrogative in the question needs its kind of information in the answer."""
    q = (question or "").lower()
    a = (answer or "")
    ents = _entities(a)
    missing, seen_qué = [], False
    for pat, need, label in CUES:
        if re.search(pat, q):
            if label == "a thing or activity" and seen_qué:
                continue
            if "a time (a las" in label:
                seen_qué = True
            ok = re.search(need, a.lower())
            if not ok and label == "a number or amount":
                m = re.search(r"¿\s*cuánt[oa]s?\s+(\w+)", q)
                noun = m.group(1)[:5] if m else None
                ok = bool(noun and re.search(rf"\b(un|una)\s+(\w+\s+)?{noun}", a.lower()))   # "un hermano" for ¿cuántos hermanos?
            if not ok and label == "a person" and "PER" in ents:
                ok = True                    # a name: "Con Lucía."
            if not ok and label == "a place" and ents & {"LOC", "GPE"}:
                ok = True                    # a place name: "España."
            if not ok:
                missing.append(label)
    return not missing, missing


GENERIC = {"ser", "estar", "tener", "haber", "hacer", "ir", "poder", "querer", "gustar", "mucho", "muy", "más", "también",
           "bueno", "bien", "cosa", "yo", "mi", "me", "el", "la", "un", "una", "de", "en", "y", "que", "no", "sí", "porque"}
_KW_CACHE = {}


# word stems that appear in almost every keyword list: they prove nothing about relevance
GENERIC_STEMS = {"mis", "tus", "sus", "nuest", "amigo", "amiga", "famil", "diver", "gusta", "encan", "porqu", "tambi", "mucho", "mucha", "inter", "perso",
                 "gente", "cuand", "algun", "siemp", "norma", "bueno", "buena", "mejor", "favor", "prefi", "quier", "pienso",
                 "creo", "pued", "puedo", "tengo", "tiene", "tener", "hacer", "hago", "voy", "vamos", "ser", "estar", "estoy",
                 "fue", "era", "con", "por", "para", "los", "las", "del", "una", "uno", "que", "muy", "más", "mas", "pero",
                 "cuando", "esta", "este", "eso", "esto", "bien", "nada", "todo", "toda", "todos", "dond", "donde", "aquí", "allí"}


def stem(w):
    w = A.strip_accents((w or "").lower())
    return w[:5] if len(w) > 5 else w


def keyword_set(keywords):
    """Keyword stems (phrases split into words), without the generic ones, so 'amigo'/'amigos' count once."""
    key = tuple(keywords or ())
    if key not in _KW_CACHE:
        words = {w for kw in key for w in re.findall(r"[a-záéíóúñü]+", str(kw).lower()) if len(w) > 2}
        _KW_CACHE[key] = {stem(w) for w in words} - GENERIC_STEMS - {stem(w) for w in GENERIC}
    return _KW_CACHE[key]


def keyword_hits(answer_doc, keywords):
    kws = keyword_set(keywords)
    return {stem(t.text) for t in answer_doc if t.is_alpha and len(t.text) > 2} & kws


def open_answer(question, ad):
    """Open questions (a country, a famous person, a sport, a size) accept any answer of the right kind."""
    q = (question or "").lower()
    ents = {e.label_ for e in ad.ents}
    # the opening service question ("¿Qué desea?", "¿En qué puedo ayudarle?"): any request answers it
    if re.search(r"(qué desea|qué quiere|en qué (le|te|les) puedo ayudar|dígame|qué necesita)", q) \
            and any(t.pos_ in ("NOUN", "PROPN", "VERB") for t in ad):
        return True
    names = any(t.text[:1].isupper() and t.i > 0 and t.is_alpha and not ad[t.i - 1].is_punct for t in ad)
    if re.search(r"\b(país|países|nacionalidad|de dónde|ciudad|pueblo)\b", q) and (ents & {"LOC", "GPE"} or names):
        return True
    if re.search(r"\b(famos[oa]s?|cantante|actor|actriz|persona|ídolo|futbolista|grupo|equipo|banda|deportista|escritor|youtuber)\b", q) \
            and (ents & {"PER", "ORG", "MISC"} or names):
        return True
    if re.search(r"\bdeportes?\b", q):
        dep = A.nlp()("deporte")[0]
        if any(t.pos_ in ("NOUN", "PROPN") and t.has_vector and dep.similarity(t) >= 0.33 for t in ad):
            return True
    if re.search(r"\b(talla|número de zapatos|qué número)\b", q) and re.search(rf"\b([smlx]{{1,3}}|pequeña|mediana|grande)\b|{NUM_STRICT}", ad.text.lower()):
        return True
    return False


SPECIFIC_CUES = {"a time (a las…)", "a time or day", "a place", "a person", "a number or amount"}   # a 'porque' proves nothing


def relevant(question, answer, keywords=None):
    """Does the answer respond to the question? Keyword overlap (prepared per question), a satisfied specific question
    word (a time, a place, a number…), or yes/no to a yes/no question. Without keywords: content overlap or cue only."""
    if not (answer or "").strip():
        return False
    ad = A.nlp()(answer)
    a_words = {t.lower_ for t in ad if t.is_alpha} | {t.lemma_.lower() for t in ad if t.is_alpha}
    q_lem = A.content_lemmas(A.nlp()(question or "")) - GENERIC
    content = {t.lemma_.lower() for t in ad if t.pos_ in ("NOUN", "VERB", "ADJ", "PROPN") and t.is_alpha} - GENERIC
    if (a_words - GENERIC) & q_lem:
        return True
    hits = keyword_hits(ad, keywords)
    if len(hits) >= 2 or (hits and len(content) <= 6):
        return True
    if open_answer(question, ad):
        return True
    ok, missing = cue_check(question, answer)
    asked = [lab for pat, _, lab in CUES if re.search(pat, (question or "").lower())]
    # a satisfied question word proves relevance for a fragment ("En Londres.", "A las tres.") or with a keyword
    if ok and any(lab in SPECIFIC_CUES for lab in asked) and (len(content) <= 2 or hits or not keywords):
        return True
    q_doc = A.nlp()(question or "")
    if any(t.lemma_.lower() == "hacer" and t.pos_ in ("VERB", "AUX") for t in q_doc) and re.search(r"¿\s*qué", (question or "").lower()) \
            and any(t.pos_ == "VERB" and t.lemma_.lower() not in ("ser", "estar", "gustar", "tener", "haber") for t in ad) and len(content) <= 12:
        return True     # "¿Qué va a hacer?" -> any activity answers it (a wrong tense is a time-frame problem, not irrelevance)
    yes_no = not asked and re.match(r"\s*(¿|y\s)", (question or "").lower())
    if yes_no and re.match(r"\s*(sí|si|no)\b", answer.lower()) and len(a_words) >= 2:
        return True
    if not keywords:   # no prepared keywords to judge relevance by: give the benefit of the doubt
        return True
    return False


def content_overlap(question, answer):
    """Shared content lemmas between question and answer (relevance signal)."""
    qd, ad = A.nlp()(question or ""), A.nlp()(answer or "")
    return A.content_lemmas(qd) & A.content_lemmas(ad)


def effective_words(text):
    """Words after removing padding: immediate repeats of 1–4 word chunks and repeated sentences."""
    sents, seen, toks = re.split(r"(?<=[.!?])\s+", (text or "").lower()), set(), []
    for snt in sents:
        key = re.sub(r"[^\wáéíóúñ ]", "", snt).strip()
        if key and key in seen:
            continue
        seen.add(key)
        toks += re.findall(r"[a-záéíóúüñ]+", snt)
    out = []
    for w in toks:
        out.append(w)
        for k in (4, 3, 2, 1):
            if len(out) >= 2 * k and out[-k:] == out[-2 * k:-k]:
                del out[-k:]
                break
    return out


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
    return "No creditable response (0)"


NEXT_BAND = [(13, "Very good"), (10, "Good"), (7, "Satisfactory"), (4, "Weak"), (1, "Poor")]


def next_band(mark):
    for floor, name in reversed(NEXT_BAND):
        if mark < floor:
            return floor, name
    return None, None


def corrected_text(text, issues):
    """Apply each issue's suggestion to its exact span (right to left so offsets stay valid)."""
    out = text
    for it in sorted([i for i in issues if i.get("suggestion")], key=lambda x: -x["start"]):
        repl = it["suggestion"]
        orig = out[it["start"]:it["end"]]
        if orig[:1].isupper():
            repl = repl[:1].upper() + repl[1:]
        out = out[:it["start"]] + repl + out[it["end"]:]
    # contractions a fix can create: "de el medio" -> "del medio", "a el cine" -> "al cine"
    out = re.sub(r"\b([Dd])e el\b", r"\1el", out)
    return re.sub(r"\b([Aa]) el\b", r"\1l", out)


def merge_fluency(per_answer):
    fl = [f for f in per_answer if f]
    if not fl:
        return None
    words = sum(f["words"] for f in fl)
    secs = sum(f["seconds"] for f in fl)
    return {
        "words": words, "seconds": round(secs, 1), "wpm": round(words / max(secs, 0.1) * 60),
        "long_pauses": sum(f["long_pauses"] for f in fl), "fillers": sum(f["fillers"] for f in fl),
        "longest_pause": max(f["longest_pause"] for f in fl),
        "mean_confidence": round(sum(f["mean_confidence"] * f["words"] for f in fl) / max(words, 1), 2),
        "low_confidence_words": [w for f in fl for w in f["low_confidence_words"]][:15],
    }


def fluency_score(fl):
    """0..1 from speech rate, long pauses and fillers (A2/B1 learner scale). None -> neutral 0.6."""
    if not fl:
        return 0.5, "No timing data (edited text), so fluency is left out of this mark."
    wpm = fl["wpm"]
    rate = 1.0 if wpm >= 100 else 0.8 if wpm >= 80 else 0.6 if wpm >= 60 else 0.35 if wpm >= 40 else 0.15
    minutes = max(fl["seconds"] / 60, 0.25)
    pauses_pm = fl["long_pauses"] / minutes
    fillers_pm = fl["fillers"] / minutes
    pause_pen = min(0.5, pauses_pm * 0.08)
    filler_pen = min(0.3, fillers_pm * 0.05)
    score = max(0.05, rate - pause_pen - filler_pen)
    note = f"{wpm} words per minute, {fl['long_pauses']} pauses of 1 s or more, {fl['fillers']} fillers (eh/em)."
    return score, note


def answered(text):
    """Any non-filler word counts: short role-play answers ("Quince.", "Mañana.") are acceptable."""
    w = re.findall(r"[a-záéíóúüñ]+", (text or "").lower())
    return len(w) >= 1 and not all(x in FILLER_ONLY for x in w)


def checked_correction(text, issues):
    """Corrected text, and whether it still has flagged problems after the fixes (then it is only partly corrected)."""
    if not issues:
        return "", False
    fixed = corrected_text(text, issues)
    try:
        left = [i for i in A.analyse_answer("", fixed)["issues"] if i["kind"] not in ("english",)]
    except Exception as e:
        A.log.error("re-check of corrected text failed: %s", e)
        left = []
    partial = bool(left) or any(not i.get("suggestion") for i in issues)
    return fixed, partial


# =====================================================================
# Role play
# =====================================================================

def mark_roleplay(items):
    responses = []
    for it in items:
        q, t = it["question"], it.get("transcript", "") or ""
        an = A.analyse_answer(q, t, it.get("words"), it.get("register"))
        checks, reasons = {}, []
        if not answered(t):
            responses.append({"n": it["n"], "question": q, "transcript": t, "mark": 0,
                              "checks": {"answered": False}, "why": ["No creditable answer was heard."],
                              "model_answer": it.get("model_answer", ""),
                              "issues": [], "corrected": "", "frames": {"asked": an["q_frames"], "used": an["a_frames"]},
                              "fluency": an["fluency"]})
            continue
        checks["answered"] = True
        cue_ok, missing = cue_check(q, t)
        checks["question word answered"] = cue_ok
        english = an.get("english_words", [])
        if not relevant(q, t, it.get("keywords")):
            # nothing asked for and nothing about the question: no creditable response
            responses.append({"n": it["n"], "question": q, "transcript": t, "mark": 0,
                              "checks": {"answered": True, "question word answered": cue_ok, "answers the question": False},
                              "why": ["The answer does not respond to the question" +
                                      (f" (it asks for {' and '.join(missing)})" if missing else "") +
                                      ". An answer that ignores the question gets 0."],
                              "model_answer": it.get("model_answer", ""),
                              "issues": an["issues"], "corrected": "", "frames": {"asked": an["q_frames"], "used": an["a_frames"]},
                              "fluency": an["fluency"]})
            continue
        if not cue_ok:
            reasons.append(f"The question word asks for {' and '.join(missing)}; your answer does not give it.")
        tense_issues = [i for i in an["issues"] if i["kind"] == "tense"]
        subj_first = [i for i in an["issues"] if i["kind"] == "subject"]
        # a wrong-person verb is reported as the person problem, not as a time-frame problem
        frame_ok = (an["frame_ok"] and not tense_issues) or bool(subj_first)
        checks["time frame"] = frame_ok
        if not frame_ok:
            want = " + ".join(an["missing_frames"] or an["q_frames"])
            reasons.append(f"The question needs the {want} time frame. Examiners cannot give 2 marks for the wrong time frame.")
        subj_issues = [i for i in an["issues"] if i["kind"] == "subject"]
        checks["right subject (yo)"] = not subj_issues
        if subj_issues:
            reasons.append("You answered with the 'tú' form of the verb; talk about yourself (yo). Examiners cannot give 2 marks for the wrong subject.")
        if it.get("two_part") or "[PAUSA]" in q:
            second_q = re.split(r"\[PAUSA\]", q)[-1] if "[PAUSA]" in q else ""
            s_ok, _ = cue_check(second_q, t) if second_q.strip() else (False, [])
            asks_something = any(re.search(pat, second_q.lower()) for pat, _, lab in CUES if lab != "a thing or activity")
            if asks_something:
                second = s_ok
            else:   # an open second part: a second clause or a reason
                finite = sum(1 for tok in A.nlp()(t) if tok.pos_ in ("VERB", "AUX") and tok.morph.get("VerbForm") == ["Fin"])
                second = finite >= 2 or count_reasons(t) > 0
            checks["both parts answered"] = second
            if not second:
                reasons.append("This question has two parts; the second part seems to be missing.")
        # mark scheme: 2 allows minor errors (adjective endings, prepositions); 1 = "errors impede communication".
        minor = [i for i in an["issues"] if i["severity"] == "minor"]
        basic = [i for i in an["issues"] if i["severity"] == "major" and i["kind"] not in ("tense", "english")
                 and not (i["kind"] == "subject" and i["message"].startswith("'"))]   # verb_form, yo + 3rd person, gustar…
        impede = bool(basic)
        checks["errors do not impede"] = not impede
        if basic:
            reasons.append(f"Basic error: '{basic[0]['text']}' → '{basic[0]['suggestion']}'. Errors in the verb or subject make the meaning unclear.")
        elif impede:
            reasons.append("Several errors in a short answer make the meaning unclear.")
        if english:
            checks["all in Spanish"] = False
            reasons.append(f"English word(s) ({', '.join(english[:4])}) are not credited.")
        mark = 2 if all(checks.values()) else 1
        if english and len(english) * 2 >= max(1, an["word_count"]):
            mark = 0
            reasons.append("Most of the answer was in English, so no information was communicated in Spanish.")
        if it.get("peeked") and mark == 2:
            mark = 1
            checks["answered without reading"] = False
            reasons.append("You read the question on screen. In the exam the questions are only spoken, so this counts as 1 mark here.")
        if mark == 2:
            reasons.insert(0, "Information communicated, right time frame, right person. Minor errors are allowed for 2 marks.")
        fixed, partial = checked_correction(t, an["issues"])
        responses.append({"n": it["n"], "question": q, "transcript": t, "mark": mark, "checks": checks, "why": reasons,
                          "issues": an["issues"], "corrected": fixed, "corrected_partial": partial,
                          "model_answer": it.get("model_answer", ""),
                          "frames": {"asked": an["q_frames"], "used": an["a_frames"]}, "structures": an["structures"],
                          "fluency": an["fluency"]})
    total = sum(r["mark"] for r in responses)
    fl = merge_fluency([r.get("fluency") for r in responses])
    strengths, fixes = rp_summary(responses)
    return {"mode": "roleplay", "total": total, "max": 2 * len(responses), "responses": responses,
            "fluency": fl, "strengths": strengths, "fixes": fixes,
            "overall": rp_overall(total, 2 * len(responses), responses)}


def rp_summary(responses):
    strengths, fixes = [], []
    full = [r["n"] for r in responses if r["mark"] == 2]
    if full:
        strengths.append(f"Full marks on {len(full)} of {len(responses)} questions (Q{', Q'.join(map(str, full))}).")
    if responses and all(r["mark"] > 0 and r["checks"].get("time frame", True) for r in responses):
        strengths.append("Every answer matched the time frame of its question.")
    tf = [r["n"] for r in responses if r["checks"].get("time frame") is False]
    if tf:
        fixes.append(f"Time frame on Q{', Q'.join(map(str, tf))}: listen for past (…aste/…iste, la última vez, ayer) or future (vas a, planes, mañana) and answer in the same time frame.")
    qw = [r["n"] for r in responses if r["checks"].get("question word answered") is False]
    if qw:
        fixes.append(f"Answer the question word on Q{', Q'.join(map(str, qw))}: ¿cuándo? = a time, ¿dónde? = a place, ¿con quién? = a person, ¿cuánto? = an amount.")
    sj = [r["n"] for r in responses if r["checks"].get("right subject (yo)") is False]
    if sj:
        fixes.append(f"On Q{', Q'.join(map(str, sj))} you repeated the examiner's 'tú' verb. Change it to 'yo': hiciste → hice, fuiste → fui.")
    tp = [r["n"] for r in responses if r["checks"].get("both parts answered") is False]
    if tp:
        fixes.append(f"Q{', Q'.join(map(str, tp))} had two parts. Answer both; the examiner pauses after the first.")
    off = [r["n"] for r in responses if r["checks"].get("answers the question") is False]
    if off:
        fixes.insert(0, f"Q{', Q'.join(map(str, off))}: your answer did not respond to the question, so it scored 0. Answer exactly what is asked.")
    imp = [r["n"] for r in responses if r["checks"].get("errors do not impede") is False]
    if imp:
        fixes.append(f"Basic verb errors on Q{', Q'.join(map(str, imp))} cost the second mark: check the verb matches the subject (yo juego, nosotros jugamos).")
    en = [r["n"] for r in responses if r["checks"].get("all in Spanish") is False]
    if en:
        fixes.append(f"English on Q{', Q'.join(map(str, en))} is not credited. Say it in Spanish, even simply.")
    zero = [r["n"] for r in responses if r["mark"] == 0 and r["n"] not in off]
    if zero:
        fixes.append(f"No answer on Q{', Q'.join(map(str, zero))}. Even a short answer earns marks: one accurate sentence can get 2.")
    return strengths[:3], fixes[:5]


def rp_overall(total, mx, responses):
    pct = total / max(mx, 1)
    level = "strong" if pct >= 0.8 else "solid" if pct >= 0.6 else "developing" if pct >= 0.4 else "weak"
    return (f"{total}/{mx}: a {level} role play. Role-play marks are about communicating the exact information asked, "
            f"in the right time frame and as yourself. Short answers are fine. Extra detail does not earn more marks "
            f"and can add errors.")


# =====================================================================
# Topic conversation
# =====================================================================

COMPLEX = {"imperfect", "conditional", "present perfect", "subjunctive", "relative clause", "simple future"}

STRUCTURE_PRIORITY = ["preterite", "ir a + infinitive", "conditional", "imperfect", "opinion", "connectors",
                      "comparative", "present perfect", "subjunctive", "obligation", "simple future", "relative clause"]
STRUCTURE_EXAMPLE = {
    "preterite": "Fui a… / Comí… / Vi…",
    "ir a + infinitive": "Voy a visitar… / Vamos a ir…",
    "conditional": "Me gustaría… / Preferiría…",
    "imperfect": "Cuando era pequeño/a, jugaba…",
    "opinion": "Creo que… / En mi opinión…",
    "connectors": "aunque / además / sin embargo / por eso",
    "comparative": "más interesante que… / tan bueno como…",
    "present perfect": "He visitado… / Nunca he probado…",
    "subjunctive": "Espero que haga buen tiempo… / Es importante que…",
    "obligation": "Tengo que… / Hay que…",
    "simple future": "Iré… / Viajaré…",
    "relative clause": "la ciudad donde vivo… / el libro que leí…",
}


def mark_topic(items):
    # check each answer against the question actually asked (the alternative, if the examiner had to use it)
    asked = [it.get("asked") or it["question"] for it in items]
    analyses = [A.analyse_answer(q, it.get("transcript", ""), it.get("words")) for q, it in zip(asked, items)]
    n = max(1, len(items))
    alternatives_used = sum(1 for it in items if it.get("used_alternative"))
    extensions_used = sum(1 for it in items if it.get("extension"))

    # repeated / pre-learnt answers: content much the same as an earlier answer and nothing about its own question
    lemma_sets = [set(an["lemmas"]) for an in analyses]
    repeated, repeated_of = set(), {}
    for i in range(len(items)):
        for j in range(i):
            a, b = lemma_sets[i], lemma_sets[j]
            jac = len(a & b) / len(a | b) if a and b else 0
            # near-verbatim (≥0.85) is a repeat whatever it says; a looser match only if it also misses its own question
            if len(a) >= 4 and len(b) >= 4 and (jac >= 0.85 or (jac >= 0.6 and
                    not relevant(asked[i], items[i].get("transcript", ""), items[i].get("keywords")))):
                repeated.add(i)
                repeated_of[i] = items[j]["n"]
                break
    per = []
    for idx, (it, an) in enumerate(zip(items, analyses)):
        t = it.get("transcript", "") or ""
        q_asked = asked[idx]
        cue_ok, missing = cue_check(q_asked, t) if t else (False, [])
        eff = effective_words(t)
        padded = len(eff) < an["word_count"] - 3
        wc = 0 if idx in repeated else min(an["word_count"], len(eff))
        reasons = 0 if idx in repeated else count_reasons(" ".join(eff))
        off_topic = answered(t) and not relevant(q_asked, t, it.get("keywords"))
        notes = []
        if not answered(t):
            notes.append("No answer heard.")
        elif idx in repeated:
            notes.append(f"This is the same answer as Q{repeated_of[idx]} and does not answer this question. "
                         "Examiners do not credit learnt material that does not answer the question.")
        else:
            if off_topic:
                notes.append("This does not seem to answer the question. Listen for the question word and answer it directly.")
            if padded:
                notes.append("Repeated words or sentences were not counted.")
            if wc < 7:
                notes.append(f"Short answer ({wc} words). Add a detail and a reason: '… porque …'.")
            elif wc < 12:
                notes.append(f"{wc} words. Add an opinion or an example to develop it.")
            if reasons == 0:
                if any(f in an["q_frames"] for f in ("past", "imperfect", "future")):
                    notes.append("Add a detail and an opinion: '… fue genial porque …' / '… va a ser divertido porque …'.")
                else:
                    notes.append("No reason or opinion: try 'porque…', 'creo que…', 'lo mejor es…'.")
            if an.get("english_words"):
                notes.append(f"English word(s) not credited: {', '.join(an['english_words'][:5])}.")
            if not cue_ok:
                notes.append(f"The question word asks for {' and '.join(missing)}.")
            if not an["frame_ok"]:
                notes.append(f"Time frame: the question needs {', '.join(an['missing_frames'])}.")
            if an.get("frame_tip"):
                notes.append(an["frame_tip"])
        fixed, partial = checked_correction(t, an["issues"])
        per.append({"n": it["n"], "question": it["question"], "asked": q_asked, "transcript": t,
                    "used_alternative": bool(it.get("used_alternative")), "repeated": idx in repeated,
                    "repeated_of": repeated_of.get(idx), "off_topic": off_topic,
                    "word_count": wc, "reasons_found": reasons, "question_word_ok": cue_ok,
                    "frame_ok": an["frame_ok"] and idx not in repeated, "frames": {"asked": an["q_frames"], "used": an["a_frames"]},
                    "issues": an["issues"], "corrected": fixed, "corrected_partial": partial,
                    "structures": an["structures"], "notes": notes, "fluency": an["fluency"],
                    "english_words": an.get("english_words", []), "model_answer": it.get("model_answer", "")})

    # ---- Communication (/15)
    relevance = sum(1 for p in per if p["word_count"] >= 2 and not p["repeated"] and not p["off_topic"]) / n
    mean_wc = sum(p["word_count"] for p in per) / n
    # "frequently develops ideas": full credit needs ~25+ words per answer on average
    dev = 1.0 if mean_wc >= 25 else 0.75 if mean_wc >= 18 else 0.5 if mean_wc >= 12 else 0.25 if mean_wc >= 7 else 0.1
    reasons_total = sum(p["reasons_found"] for p in per)
    reason_score = min(1.0, reasons_total / (n * 1.5))  # "justifies and explains": ~1.5 reasons per answer = full (max 2 counted each)
    # a verbless fragment ("Fútbol.") shows no time frame: no time-frame credit in a conversation
    tf_rate = sum(1 for p, an in zip(per, analyses) if p["frame_ok"] and an.get("has_verb")) / n
    cue_rate = sum(1 for p in per if p["question_word_ok"]) / n
    comm = 15 * (0.15 * relevance + 0.35 * dev + 0.25 * reason_score + 0.15 * tf_rate + 0.10 * cue_rate)
    caps = []
    short_answers = sum(1 for p in per if p["word_count"] < 7)
    frame_misses = sum(1 for p in per if not p["frame_ok"])
    if alternatives_used >= 3:                           # band 7–9: "frequently requires the alternative question(s)"
        caps.append((9, "the alternative question was needed often"))
    elif alternatives_used >= 1:                         # band 10–12: "occasional use of the alternative question(s)"
        caps.append((12, "the alternative question was needed"))
    if extensions_used >= 2:
        caps.append((12, "two answers were so short the examiner had to ask for more"))
    if short_answers >= 2:                               # band 7–9: "communicates most of the required information"
        caps.append((9, f"{short_answers} answers were under 7 words"))
    elif short_answers == 1:
        caps.append((12, "one answer was under 7 words"))
    if mean_wc < 12 and reasons_total < n:               # band 10–12 needs "sometimes develops ideas and opinions"
        caps.append((9, f"answers average {mean_wc:.0f} words with few reasons, so ideas are not being developed"))
    n_rep = sum(1 for p in per if p["repeated"] or p["off_topic"])
    if n_rep >= 3:                                       # band 1–3: "communicates very little relevant information"
        caps.append((3, f"{n_rep} answers did not answer their question (repeated or off-topic)"))
    elif n_rep >= 2:                                     # band 4–6: "communicates some simple information relevant to the questions"
        caps.append((6, f"{n_rep} answers did not answer their question (repeated or off-topic)"))
    elif n_rep == 1:                                     # band 7–9: "may occasionally give irrelevant information"
        caps.append((9, "one answer did not answer its question"))
    if frame_misses >= 2:
        caps.append((9, f"{frame_misses} answers were in the wrong time frame"))
    elif frame_misses == 1:
        caps.append((12, "one answer was in the wrong time frame"))
    peeks = sum(1 for it in items if it.get("peeked"))
    if peeks:                                            # the exam is listening only
        comm -= min(2, peeks)
    cap_note = None
    if caps:
        lim = min(c for c, _ in caps)
        if comm > lim:
            comm = lim
            cap_note = f"Capped at {lim}: " + "; ".join(r for c, r in caps if c == lim) + "."
    comm_mark = int(round(comm))

    # ---- Quality of Language (/15)
    words_total = sum(p["word_count"] for p in per)
    err_weight = sum(2 if i["severity"] == "major" else 1 for p in per for i in p["issues"])
    errors_per_100 = 100 * err_weight / max(words_total, 1)
    accuracy = 1.0 if errors_per_100 == 0 else 0.75 if errors_per_100 <= 2 else 0.55 if errors_per_100 <= 4 else 0.35 if errors_per_100 <= 7 else 0.15
    structs = sorted({s for p in per for s in p["structures"]})
    struct_score = min(1.0, len(structs) / 10)
    complex_used = [s for s in structs if s in COMPLEX]
    lemmas = {l for an in analyses for l in an["lemmas"]}
    vocab = 1.0 if len(lemmas) >= 60 else 0.75 if len(lemmas) >= 40 else 0.5 if len(lemmas) >= 25 else 0.25 if len(lemmas) >= 12 else 0.1
    fl = merge_fluency([p["fluency"] for p in per])
    flu, flu_note = fluency_score(fl)
    if fl:
        qol = 15 * (0.30 * accuracy + 0.30 * struct_score + 0.20 * vocab + 0.20 * flu)
    else:   # no timing data: leave fluency out instead of guessing
        qol = 15 * (0.375 * accuracy + 0.375 * struct_score + 0.25 * vocab)
    qcaps = []
    majors = sum(1 for p in per for i in p["issues"] if i["severity"] == "major" and i["kind"] != "english")
    if words_total < 10:
        qcaps.append((3, "almost nothing was said"))
    if errors_per_100 > 8:                               # band 7–9: "frequent errors"
        qcaps.append((9, "errors are frequent"))
    if majors >= 1:                                      # band 13–15 allows errors only "in more complex language"
        qcaps.append((12, f"{majors} basic error(s) (tense or person) — Very good allows errors only in complex language"))
    mean_words = words_total / n
    if len(structs) < 3:                                 # band 4–6: "limited range of vocabulary and structures"
        qcaps.append((6, "only a few simple structures were used"))
    if mean_words < 5:
        qcaps.append((5, f"answers average {mean_words:.0f} words, so there is little language to credit"))
    n_eng = sum(len(p["english_words"]) for p in per)
    if n_eng >= 3:
        qcaps.append((9, f"{n_eng} English words were used"))
    if len(complex_used) < 2:                            # band 13–15: "wide range of the structures"
        qcaps.append((12, "fewer than two complex structures (imperfect, conditional, perfect, subjunctive, relative clause)"))
    if fl and (fl["wpm"] < 60 or fl["long_pauses"] / max(fl["seconds"] / 60, 0.25) > 4):
        qcaps.append((12, "delivery was hesitant"))
    qol_cap_note = None
    if qcaps:
        lim = min(c for c, _ in qcaps)
        if qol > lim:
            qol = lim
            qol_cap_note = f"Capped at {lim}: " + "; ".join(r for c, r in qcaps if c == lim) + "."
    qol_mark = int(round(qol))

    comm_detail = {"answers_with_content": f"{round(relevance * 100)}%", "average_words": round(mean_wc, 1),
                   "reasons_and_opinions": reasons_total, "right_time_frame": f"{round(tf_rate * 100)}%",
                   "question_word_answered": f"{round(cue_rate * 100)}%", "alternatives_used": alternatives_used,
                   "extension_prompts": extensions_used, "cap": cap_note}
    qol_detail = {"errors_flagged": sum(len(p["issues"]) for p in per), "errors_per_100_words": round(errors_per_100, 1),
                  "structures_used": structs, "complex_structures": complex_used,
                  "distinct_content_words": len(lemmas), "fluency": flu_note, "cap": qol_cap_note}

    advice = topic_advice(comm_mark, qol_mark, mean_wc, reasons_total, n, per, alternatives_used, structs, len(lemmas), errors_per_100, fl)
    strengths, fixes = topic_summary(per, structs, mean_wc, reasons_total, errors_per_100, fl)
    return {"mode": "topic",
            "communication": {"mark": comm_mark, "max": 15, "band": band(comm_mark), "details": comm_detail},
            "quality_of_language": {"mark": qol_mark, "max": 15, "band": band(qol_mark), "details": qol_detail},
            "total": comm_mark + qol_mark, "max": 30, "responses": per, "fluency": fl,
            "next_band": advice, "strengths": strengths, "fixes": fixes,
            "overall": topic_overall(comm_mark, qol_mark)}


def topic_advice(comm, qol, mean_wc, reasons, n, per, alts, structs, n_lemmas, err100, fl):
    out = []
    floor, name = next_band(comm)
    if floor:
        steps = []
        if mean_wc < 12:
            steps.append(f"make answers longer (now {mean_wc:.0f} words on average; aim for 12–18)")
        if reasons < n:
            steps.append(f"give a reason or opinion in every answer (now {reasons} in {n} answers)")
        wrong_tf = [p["n"] for p in per if not p["frame_ok"]]
        if wrong_tf:
            steps.append(f"match the time frame on Q{', Q'.join(map(str, wrong_tf))}")
        if alts:
            steps.append("answer the first question without needing the alternative")
        if steps:
            out.append(f"Communication → {name} ({floor}+): " + "; ".join(steps) + ".")
    floor, name = next_band(qol)
    if floor:
        steps = []
        missing = [s for s in STRUCTURE_PRIORITY if s not in structs][:3]
        if missing:
            steps.append("add " + ", ".join(f"{s} ({STRUCTURE_EXAMPLE[s]})" for s in missing))
        if err100 > 3:
            steps.append(f"fix the flagged errors (now {err100:.0f} per 100 words)")
        if n_lemmas < 30:
            steps.append(f"use more varied topic vocabulary (now {n_lemmas} different content words)")
        if fl and fl["wpm"] < 70:
            steps.append(f"speak more continuously (now {fl['wpm']} words per minute, {fl['long_pauses']} long pauses)")
        if steps:
            out.append(f"Quality of Language → {name} ({floor}+): " + "; ".join(steps) + ".")
    return out


COMPLEX_IDEAS = [("imperfect", "cuando era pequeño/a, jugaba…"), ("conditional", "me gustaría…, sería…"),
                 ("subjunctive", "cuando sea mayor…, espero que…"), ("future", "iré…, haré…")]


def topic_summary(per, structs, mean_wc, reasons, err100, fl):
    strengths, fixes = [], []
    if mean_wc >= 18:
        strengths.append(f"Developed answers: {mean_wc:.0f} words on average.")
    if reasons >= len(per):
        strengths.append(f"{reasons} reasons or opinions across {len(per)} answers.")
    if len(structs) >= 5:
        strengths.append("Range of structures: " + ", ".join(structs[:6]) + ".")
    if err100 <= 3 and sum(p["word_count"] for p in per) >= 30:
        if not any(i["severity"] == "major" for p in per for i in p["issues"]):
            strengths.append("Accurate language: very few errors flagged.")
    if fl and fl["wpm"] >= 80 and fl["long_pauses"] <= 2:
        strengths.append(f"Fluent delivery: {fl['wpm']} words per minute with few long pauses.")
    tf = [p["n"] for p in per if not p["frame_ok"] and p["transcript"] and not p["repeated"] and not p["off_topic"]]
    if tf:
        fixes.append(f"Time frame on Q{', Q'.join(map(str, tf))}: answer in the same tense as the question (examiners flag this every year).")
    short = [p["n"] for p in per if 0 < p["word_count"] < 7]
    if short:
        fixes.append(f"Very short answers on Q{', Q'.join(map(str, short))}: add a detail plus 'porque…'.")
    majors = [(p["n"], i) for p in per for i in p["issues"] if i["severity"] == "major"]
    if majors:
        n_, i = majors[0]
        fixes.append(f"Q{n_}: '{i['text']}' → '{i['suggestion']}'. {i['message']}")
    rep = [p["n"] for p in per if p.get("repeated") or p.get("off_topic")]
    if rep:
        fixes.insert(0, f"Q{', Q'.join(map(str, rep))} did not answer the question asked. Listen for the question word and answer that, not a learnt paragraph.")
    noreason = [p["n"] for p in per if p["transcript"] and not p["reasons_found"] and p["n"] not in rep]
    if noreason:
        fixes.append(f"No reason on Q{', Q'.join(map(str, noreason))}: add 'porque…' or 'creo que… porque…' to every answer.")
    cue = [p["n"] for p in per if p["transcript"] and not p["question_word_ok"] and p["n"] not in rep]
    if cue:
        fixes.append(f"Answer the question word on Q{', Q'.join(map(str, cue))}: ¿cuándo? = a time, ¿dónde? = a place, ¿con quién? = a person.")
    eng = sorted({w for p in per for w in p.get("english_words", [])})
    if eng:
        fixes.append(f"English words are not credited ({', '.join(eng[:5])}). Use the Spanish word, or describe it.")
    complex_used = [x for x in structs if x in COMPLEX]
    if len(complex_used) < 2 and sum(p["word_count"] for p in per) >= 30:
        ideas = [(k, ex) for k, ex in COMPLEX_IDEAS if not any(k in x for x in structs)]
        if ideas:
            fixes.append("Add complex structures for the top band, for example " +
                         " and ".join(f"{k} ({ex})" for k, ex in ideas[:2]) + ".")
    kinds = {i["kind"] for p in per for i in p["issues"]}
    if "gustar_agreement" in kinds:
        fixes.append("gustar: 'me gusta' + singular/infinitive, 'me gustan' + plural (me gustan las películas).")
    if "ser_estar" in kinds:
        fixes.append("ser vs estar: estar for states (estoy cansado), ser for traits (soy alto).")
    seen, uniq = set(), []
    for f in fixes:
        key = f.split(":")[0] if f.startswith("Q") and "gustar" not in f else f[:40]
        if key not in seen:
            seen.add(key)
            uniq.append(f)
    if any("gustar" in f for f in uniq):
        uniq = [f for f in uniq if not (f.startswith("Q") and "'me gust" in f)] or uniq
    return strengths[:4], uniq[:5]


def topic_overall(comm, qol):
    return (f"Communication {comm}/15 ({band(comm)}) and Quality of Language {qol}/15 ({band(qol)}). "
            "Communication rewards relevant, developed answers with reasons and the right time frame. "
            "Quality of Language rewards accurate grammar, a range of structures and vocabulary, and fluent delivery.")
