"""Deterministic language analysis for spoken Spanish answers (no LLM).

Tools:
- spaCy es_core_news_md: sentences, main verbs, tense/mood morphology, subjects, lemmas.
- LanguageTool 6.x (local Java server): grammar and agreement errors with suggested replacements.
- Built-in conjugator: exact corrections for preterite and the 'ir a + infinitive' future.
- Whisper word timestamps (passed in): speech rate, pauses, fillers, recogniser confidence.

Every issue carries the exact text span it refers to, so the feedback can quote the candidate's own words.
"""
import logging
import os
import re
import threading

log = logging.getLogger("igcse-speaking.analysis")

# LanguageTool needs Java; Homebrew's openjdk is keg-only, so put it on PATH for this process only.
_JAVA_BIN = "/opt/homebrew/opt/openjdk/bin"
if os.path.isdir(_JAVA_BIN) and _JAVA_BIN not in os.environ.get("PATH", ""):
    os.environ["PATH"] = _JAVA_BIN + os.pathsep + os.environ.get("PATH", "")

_lock = threading.Lock()
_nlp = None
_lt = None
_lt_failed = False


def nlp():
    global _nlp
    with _lock:
        if _nlp is None:
            import spacy
            _nlp = spacy.load("es_core_news_md")
    return _nlp


def lt():
    """LanguageTool instance, or None if it cannot start (the rest of the analysis still runs)."""
    global _lt, _lt_failed
    with _lock:
        if _lt is None and not _lt_failed:
            try:
                import language_tool_python
                _lt = language_tool_python.LanguageTool("es")
            except Exception as e:
                _lt_failed = True
                log.error("LanguageTool unavailable, continuing without it: %s", e)
    return _lt


# =====================================================================
# Conjugator (preterite + ir a + infinitive), enough for exact corrections
# =====================================================================

PERSONS = [("1", "Sing"), ("2", "Sing"), ("3", "Sing"), ("1", "Plur"), ("2", "Plur"), ("3", "Plur")]

IRREG_PRET = {
    "ir": ["fui", "fuiste", "fue", "fuimos", "fuisteis", "fueron"],
    "ser": ["fui", "fuiste", "fue", "fuimos", "fuisteis", "fueron"],
    "dar": ["di", "diste", "dio", "dimos", "disteis", "dieron"],
    "ver": ["vi", "viste", "vio", "vimos", "visteis", "vieron"],
    "hacer": ["hice", "hiciste", "hizo", "hicimos", "hicisteis", "hicieron"],
}
STRONG_STEMS = {  # stem + e, iste, o, imos, isteis, ieron (j-stems: eron)
    "estar": "estuv", "tener": "tuv", "poder": "pud", "poner": "pus", "saber": "sup", "querer": "quis",
    "venir": "vin", "haber": "hub", "andar": "anduv", "decir": "dij", "traer": "traj", "conducir": "conduj",
    "producir": "produj", "traducir": "traduj",
}
STEM_CHANGE_IR = {  # 3rd person e->i / o->u in -ir verbs
    "pedir": "pid", "servir": "sirv", "repetir": "repit", "preferir": "prefir", "sentir": "sint",
    "divertir": "divirt", "vestir": "vist", "seguir": "sigu", "dormir": "durm", "morir": "mur",
    "mentir": "mint", "elegir": "elig", "conseguir": "consigu", "sugerir": "sugir",
}
Y_VERBS = {"leer", "creer", "oír", "construir", "destruir", "caer", "incluir", "huir", "contribuir"}


def _idx(person, number):
    try:
        return PERSONS.index((person, number))
    except ValueError:
        return 0


def preterite(lemma, person="1", number="Sing"):
    lemma = (lemma or "").lower()
    i = _idx(person, number)
    if lemma in IRREG_PRET:
        return IRREG_PRET[lemma][i]
    if lemma in STRONG_STEMS:
        stem = STRONG_STEMS[lemma]
        last = "eron" if stem.endswith("j") else "ieron"
        return stem + ["e", "iste", "o", "imos", "isteis", last][i]
    if len(lemma) < 3:
        return lemma
    stem, end = lemma[:-2], lemma[-2:]
    if end == "ar":
        forms = ["é", "aste", "ó", "amos", "asteis", "aron"]
        if i == 0:
            if stem.endswith("c"):
                return stem[:-1] + "qué"
            if stem.endswith("g"):
                return stem + "ué"
            if stem.endswith("z"):
                return stem[:-1] + "cé"
        return stem + forms[i]
    if end in ("er", "ir", "ír"):
        if lemma in Y_VERBS:
            base = lemma[:-2] if not lemma.endswith("ír") else lemma[:-2]
            return base + ["í", "íste", "yó", "ímos", "ísteis", "yeron"][i]
        forms = ["í", "iste", "ió", "imos", "isteis", "ieron"]
        if lemma in STEM_CHANGE_IR and i in (2, 5):
            return STEM_CHANGE_IR[lemma] + forms[i]
        return stem + forms[i]
    return lemma


IR_PRESENT = ["voy", "vas", "va", "vamos", "vais", "van"]

IRREG_PRES = {
    "ser": ["soy", "eres", "es", "somos", "sois", "son"], "estar": ["estoy", "estás", "está", "estamos", "estáis", "están"],
    "ir": IR_PRESENT, "tener": ["tengo", "tienes", "tiene", "tenemos", "tenéis", "tienen"],
    "hacer": ["hago", "haces", "hace", "hacemos", "hacéis", "hacen"], "poder": ["puedo", "puedes", "puede", "podemos", "podéis", "pueden"],
    "querer": ["quiero", "quieres", "quiere", "queremos", "queréis", "quieren"], "jugar": ["juego", "juegas", "juega", "jugamos", "jugáis", "juegan"],
    "haber": ["he", "has", "ha", "hemos", "habéis", "han"], "ver": ["veo", "ves", "ve", "vemos", "veis", "ven"],
    "salir": ["salgo", "sales", "sale", "salimos", "salís", "salen"], "venir": ["vengo", "vienes", "viene", "venimos", "venís", "vienen"],
    "decir": ["digo", "dices", "dice", "decimos", "decís", "dicen"], "preferir": ["prefiero", "prefieres", "prefiere", "preferimos", "preferís", "prefieren"],
    "dormir": ["duermo", "duermes", "duerme", "dormimos", "dormís", "duermen"], "vivir": ["vivo", "vives", "vive", "vivimos", "vivís", "viven"],
}


def present(lemma, person="1", number="Sing"):
    """Present indicative; irregulars from the table, otherwise regular endings (stem changes not covered -> None)."""
    lemma = (lemma or "").lower()
    i = _idx(person, number)
    if lemma in IRREG_PRES:
        return IRREG_PRES[lemma][i]
    if len(lemma) < 3:
        return None
    stem, end = lemma[:-2], lemma[-2:]
    table = {"ar": ["o", "as", "a", "amos", "áis", "an"], "er": ["o", "es", "e", "emos", "éis", "en"],
             "ir": ["o", "es", "e", "imos", "ís", "en"]}
    return stem + table[end][i] if end in table else None

# tú preterite -> yo preterite for irregular verbs (built from the tables above)
_TU_TO_YO = {}
for _lem in list(IRREG_PRET) + list(STRONG_STEMS):
    _TU_TO_YO[preterite(_lem, "2", "Sing")] = preterite(_lem, "1", "Sing")


def yo_from_tu_preterite(word):
    """'jugaste' -> 'jugué', 'comiste' -> 'comí', 'hiciste' -> 'hice'."""
    w = word.lower()
    if w in _TU_TO_YO:
        return _TU_TO_YO[w]
    if w.endswith("aste"):
        return preterite(w[:-4] + "ar", "1", "Sing")
    if w.endswith("iste"):
        return w[:-4] + "í"
    return w


def ir_a(lemma, person="1", number="Sing"):
    """'voy a + infinitive'; None if the lemma is not an infinitive (spaCy sometimes returns the inflected word)."""
    if not re.fullmatch(r"[a-záéíóúñ]*(ar|er|ir|ír)(se)?", lemma or ""):
        return None
    return f"{IR_PRESENT[_idx(person, number)]} a {lemma}"


# =====================================================================
# Time frames
# =====================================================================

PAST_MARKER = re.compile(
    r"(?<!desde )(?<!de )\b(ayer|anoche|anteayer|la semana pasada|el fin de semana pasado|el año pasado|el mes pasado|"
    r"el verano pasado|el invierno pasado|las vacaciones pasadas|la última vez|el otro día|"
    r"(?<!desde )(?<!que )hace (un|una|dos|tres|cuatro|cinco|unos|unas|mucho|poco|\d+)\b[\w ]{0,12}?(años|año|meses|mes|semanas|semana|días|día)(?! que)|"
    r"el (lunes|martes|miércoles|jueves|viernes|sábado|domingo) pasado|cuando (era|tenía|eras|tenías))\b")
FUTURE_MARKER = re.compile(
    r"(?<!por la )(?<!de la )(?<!esta )(?<!cada )(?<!las )(?<!de )(?<!para )(?<!del )\b(mañana|pasado mañana|la semana que viene|la próxima semana|la semana próxima|el año que viene|"
    r"el próximo año|el año próximo|el mes que viene|el próximo|la próxima|en el futuro|el fin de semana que viene|"
    r"las próximas vacaciones|cuando sea mayor|cuando termine)\b")

Q_IMPF = re.compile(r"\b(\w{2,}abas|hacías|eras|ibas|tenías|solías|vivías|te gustaba|comías|veías|querías|podías|salías|leías|"
                    r"cuando eras|eras pequeñ[oa]|eras más joven|de pequeñ[oa]|de niñ[oa])\b")
IMPF_FORM = re.compile(r"\b(\w+(aba|abas|ábamos|aban|ía|ías|íamos|ían)|era|eras|éramos|eran|iba|ibas|íbamos|iban|solía|solías)\b")
Q_PAST = re.compile(r"\b(\w{3,}aste|\w{3,}iste|pasado|pasada|fuiste|hiciste|compraste|llegaste|usaste|pasó|viste|comiste|tuviste|estuviste|perdiste|"
                    r"saliste|visitaste|jugaste|aprendiste|recibiste|celebraste|has hecho|has comprado|has visitado|"
                    r"has estado|la última vez|ayer|anoche|el año pasado|la semana pasada|el fin de semana pasado|"
                    r"cuando eras|eras pequeñ[oa]|eras más joven|tenías|daban|hacías|ibas)\b")
Q_FUTURE = re.compile(r"\b((vas|va|vamos) a [a-záéíóúñ]+(ar|er|ir)|planes|(?<!por la )(?<!de la )(?<!cada )(?<!para )(?<!esta )mañana|la semana que viene|"
                      r"el próximo|la próxima|en el futuro|cuando seas mayor|vuelves|irás|harás)\b")
Q_FUTURE_MANANA_GUARD = None
Q_HYPO = re.compile(r"\b(te gustaría|le gustaría|gustaría|preferirías|preferiría|practicarías|\w+rías)\b")

COND_RE = re.compile(r"\b\w{2,}(ría|rías|ríamos|rían)\b")
INTENT_LEMMAS = {"querer", "pensar", "esperar", "preferir", "planear", "desear", "gustar", "ir"}


def _frame_from_verbs(part):
    """Time frame of a question part from its finite verbs (spaCy)."""
    try:
        doc = nlp()(part)
    except Exception as e:
        log.error("spaCy failed on question part: %s", e)
        return "present"
    for t in doc:
        if t.pos_ not in ("VERB", "AUX"):
            continue
        if t.morph.get("Mood") == ["Cnd"]:
            return "hypothetical"
        if t.morph.get("Tense") in (["Past"], ["Imp"]) and (PRET_FORM.fullmatch(t.lower_) or IMPF_FORM.fullmatch(t.lower_)) \
                and not re.fullmatch(r"\w+(amos|imos)", t.lower_):     # 'salimos' is present as well as past
            return "past"
        if t.morph.get("Tense") == ["Fut"] and re.search(r"(ré|rás|rá|remos|réis|rán)$", t.lower_):
            return "future"
    return "present"


def question_frames(question):
    """Set of time frames the question asks for (per part), using keywords."""
    q = re.sub(r"\b(vamos a ver|a ver|bueno|vale|pues)\b,?", " ", (question or "").lower())   # examiner fillers
    parts = [p for p in re.split(r"\[pausa\]|\?", q) if p.strip()]
    frames = []
    for p in parts:
        if Q_IMPF.search(p):
            frames.append("imperfect")
        elif Q_PAST.search(p):
            frames.append("past")
        elif Q_FUTURE.search(p):
            soft = not re.search(r"\b((vas|va|vamos|van) a \w+(ar|er|ir)|\w+(rás|rá|réis|remos)|planes|piensas|quieres)\b", p)
            frames.append("future-soft" if soft else "future")
        elif Q_HYPO.search(p):
            frames.append("hypothetical")
        elif re.search(r"por qué", p) and len(p.split()) <= 4:
            continue  # "¿Por qué?" carries no time frame of its own
        else:
            frames.append(_frame_from_verbs(p))
    if not frames:
        frames = ["present"]
    # a present part next to a non-present part is usually the frame-neutral second question
    if len(set(frames)) > 1 and "present" in frames:
        frames = [f for f in frames if f != "present"]
    return sorted(set(frames))


def verb_frame(tok):
    """Frame of a main verb token: past / future / hypothetical / present / None."""
    text = tok.text.lower()
    children = list(tok.children)
    aux_lemmas = {c.lemma_.lower() for c in children if c.dep_ in ("aux", "aux:pass")}
    # copula sentences: the tense sits on the copula
    cop = next((c for c in children if c.dep_ == "cop"), None)
    base = cop if cop is not None else tok
    morph = base.morph
    if "ir" in aux_lemmas and tok.morph.get("VerbForm") == ["Inf"]:
        return "future"
    if "haber" in aux_lemmas and tok.morph.get("VerbForm") == ["Part"]:
        return "past"
    if morph.get("Mood") == ["Cnd"] or COND_RE.search(base.text.lower()):
        return "hypothetical"
    tense = morph.get("Tense")
    if tense == ["Imp"] or (tense == ["Past"] and IMPF_FORM.fullmatch(base.text.lower())):
        return "imperfect"
    if tense == ["Past"] and not PRET_FORM.fullmatch(base.text.lower()) and re.fullmatch(r"\w+(o|as|es|a|e|an|en)", base.text.lower()):
        return "present"
    if tense in (["Past"], ["Imp"]):
        return "past"
    if tense == ["Fut"]:
        return "future"
    if tense == ["Pres"] and re.fullmatch(r"\w{2,}(é|aste|ó|aron|ieron|iste|ió)", base.text.lower()):
        return "past"   # spaCy sometimes tags a preterite (usé, me relajé) as present; the spelling decides
    if tense == ["Pres"]:
        # querer/pensar/esperar + infinitive express intention -> counts for future questions
        if base.lemma_.lower() in INTENT_LEMMAS and any(c.morph.get("VerbForm") == ["Inf"] for c in children):
            return "intent"
        return "present"
    if re.search(r"(é|aste|ó|amos|aron|ieron|iste|ió)$", text) and tok.pos_ in ("VERB", "AUX", "PROPN", "NOUN"):
        return "past"
    return None


def main_verbs(sent):
    """Root verb of the sentence plus verbs coordinated with it (not subordinate clauses)."""
    root = sent.root
    out = []
    if root.pos_ in ("VERB", "AUX") or any(c.dep_ == "cop" for c in root.children) or COND_RE.search(root.text.lower()):
        out.append(root)
    for c in root.children:
        if c.dep_ == "conj" and (c.pos_ in ("VERB", "AUX") or any(x.dep_ == "cop" for x in c.children)):
            out.append(c)
    # sentences starting with an untagged conditional/preterite ("Practicaría surf…")
    first = sent[0]
    if first.pos_ not in ("VERB", "AUX") and COND_RE.search(first.text.lower()):
        out.append(first)
    return out


# =====================================================================
# Error rules (spaCy + patterns) — each returns issues with exact spans
# =====================================================================

PRONOUN_PN = {"yo": ("1", "Sing"), "tú": ("2", "Sing"), "él": ("3", "Sing"), "ella": ("3", "Sing"), "usted": ("3", "Sing"),
              "nosotros": ("1", "Plur"), "nosotras": ("1", "Plur"), "vosotros": ("2", "Plur"), "vosotras": ("2", "Plur"),
              "ellos": ("3", "Plur"), "ellas": ("3", "Plur"), "ustedes": ("3", "Plur")}
GENDER_NAME = {"Masc": "masculine", "Fem": "feminine"}


# nouns whose gender does not follow the -o/-a ending (and elliptical uses), never "corrected"
GENDER_EXCEPTIONS = {"día", "días", "problema", "problemas", "tema", "temas", "programa", "programas", "sistema", "sistemas",
                     "idioma", "idiomas", "clima", "mapa", "mapas", "planeta", "diploma", "diplomas", "drama", "poema",
                     "mano", "manos", "foto", "fotos", "moto", "motos", "radio", "número", "agua", "aula", "arte"}


def _det_table(m_s, f_s, m_p, f_p):
    return {("Masc", "Sing"): m_s, ("Fem", "Sing"): f_s, ("Masc", "Plur"): m_p, ("Fem", "Plur"): f_p}


_DETS = [("el", "la", "los", "las"), ("un", "una", "unos", "unas"), ("mucho", "mucha", "muchos", "muchas"),
         ("este", "esta", "estos", "estas"), ("ese", "esa", "esos", "esas"), ("otro", "otra", "otros", "otras"),
         ("poco", "poca", "pocos", "pocas"), ("nuestro", "nuestra", "nuestros", "nuestras")]
DET_FORMS = {}
for _row in _DETS:
    for _k, _w in enumerate(_row):
        DET_FORMS[_w] = {"g": "Masc" if _k % 2 == 0 else "Fem", "table": _det_table(*_row)}


# words spaCy tags as adjectives that do not (or need not) agree with the nearest noun
ADJ_SKIP = {"junto", "juntos", "juntas", "junta", "medio", "media", "mismo", "misma", "mismos", "mismas", "solo", "sola",
            "todo", "toda", "todos", "todas", "mucho", "mucha", "muchos", "muchas", "poco", "poca", "pocos", "pocas",
            "otro", "otra", "otros", "otras", "demasiado", "demasiada", "bastante"}


def inflect_adj(adj, gender, number):
    """Re-inflect an -o/-a adjective for gender/number; None for adjectives that do not change (-e, -l, …)."""
    m = re.fullmatch(r"(\w+?)(o|a|os|as)", adj)
    if not m or not gender or not number:
        return None
    end = ("o" if gender == "Masc" else "a") + ("s" if number == "Plur" else "")
    return m.group(1) + end


GUSTAR_LIKE = {"gustar", "encantar", "interesar", "molestar", "doler", "importar", "fascinar", "aburrir", "preocupar"}
STATE_ADJ = r"(cansad[oa]s?|enferm[oa]s?|ocupad[oa]s?|content[oa]s?|nervios[oa]s?|preocupad[oa]s?|enfadad[oa]s?|lleno|llena|sentad[oa]s?)"
TRAIT_ADJ = r"(alt[oa]s?|baj[oa]s?|inteligentes?|simpátic[oa]s?|guap[oa]s?|español(a|es|as)?|inglés|inglesa|delgad[oa]s?|rubi[oa]s?|morén[oa]s?|moren[oa]s?)"
NUM_WORDS = ("once|doce|trece|catorce|quince|dieciséis|dieciseis|diecisiete|dieciocho|diecinueve|veinte|"
             "diez|nueve|ocho|siete|seis|cinco|cuatro|tres|dos")
HOUR_WORDS = "dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce"


def _issue(kind, text, start, end, message, suggestion=None, severity="minor", source="rule"):
    return {"kind": kind, "start": start, "end": end, "text": text[start:end], "message": message,
            "suggestion": suggestion, "severity": severity, "source": source}


SUBJ_PRON = {"yo": ("1", "Sing"), "tú": ("2", "Sing"), "él": ("3", "Sing"), "ella": ("3", "Sing"), "nosotros": ("1", "Plur"),
             "nosotras": ("1", "Plur"), "ellos": ("3", "Plur"), "ellas": ("3", "Plur")}
NOT_INF = {"bar", "mar", "par", "ir", "señor", "mejor", "peor", "mayor", "menor", "color", "amor", "calor", "dolor", "hogar", "lugar",
           "favor", "interior", "exterior", "profesor", "ordenador", "jugador", "actor", "doctor", "flor", "olor", "sabor", "valor",
           "primer", "tercer", "cualquier", "ayer", "mujer", "placer", "deber", "poder", "taller", "alquiler", "carácter", "cáncer",
           "por", "ser"}


def verb_form_issues(doc, text):
    """Basic verb errors examiners call 'impede communication': a subject + infinitive ("yo practicar", "mis amigos jugar")
    and 'yo' + a 3rd-person verb ("yo va")."""
    out = []
    for t in doc:
        if t.i == 0:
            continue
        prev = doc[t.i - 1]
        low = t.lower_
        is_inf = t.morph.get("VerbForm") == ["Inf"] or (re.fullmatch(r"[a-záéíóúñ]{3,}(ar|er|ir)", low) and low not in NOT_INF)
        subj = SUBJ_PRON.get(prev.lower_)
        if subj is None and prev.pos_ in ("NOUN", "PROPN") and prev.dep_ in ("nsubj", "ROOT") and t.head.i in (t.i, prev.i) \
                and prev.i > 0 and doc[prev.i - 1].pos_ == "DET":                 # "mis amigos jugar" (not "Suelo estudiar")
            subj = ("3", (prev.morph.get("Number") or ["Sing"])[0])
        if subj and is_inf and t.pos_ in ("VERB", "AUX", "NOUN") and not any(c.lower_ in ("para", "de", "a", "sin", "al") for c in doc[max(0, t.i - 2):t.i]):
            if doc[t.i - 2].lower_ in ("para", "de", "a", "al", "sin", "que") if t.i >= 2 else False:
                continue
            lemma = low[:-2] + low[-2:]
            fix = present(lemma, *subj)
            if fix and fix != low:
                out.append(_issue("verb_form", text, t.idx, t.idx + len(t.text),
                                  f"'{t.text}' is the infinitive ('to …'). Conjugate it: '{prev.text} {fix}'.", fix, "major", "spacy"))
            continue
        if prev.lower_ == "yo" and t.pos_ in ("VERB", "AUX") and t.morph.get("Person") == ["3"] and t.morph.get("Mood") == ["Ind"] \
                and t.morph.get("Tense") in (["Pres"], ["Past"]) and not IMPF_FORM.fullmatch(low) \
                and t.lemma_.lower() not in ("gustar", "encantar", "interesar", "doler"):
            tense = "Past" if t.morph.get("Tense") == ["Past"] else "Pres"
            fix = (preterite if tense == "Past" else present)(t.lemma_.lower(), "1", "Sing")
            if fix and fix != low:
                out.append(_issue("subject", text, t.idx, t.idx + len(t.text),
                                  f"With 'yo' the verb ends in -o (present) or -é/-í (past): 'yo {fix}'.", fix, "major", "spacy"))
    return out


def pattern_issues(text):
    low = text.lower()
    out = []
    for m in re.finditer(rf"\ba la ({HOUR_WORDS})\b", low):
        out.append(_issue("time_expression", text, m.start(), m.end(),
                          "Times from two o'clock use 'a las'.", f"a las {m.group(1)}"))
    for m in re.finditer(r"\bhace (lluvia|nieve)\b", low):
        fix = "llueve" if m.group(1) == "lluvia" else "nieva"
        out.append(_issue("weather", text, m.start(), m.end(),
                          "Weather: use the verb, not 'hace' + noun.", fix))
    for m in re.finditer(rf"\b(soy|eres|es|somos|son)\s+(muy\s+)?{STATE_ADJ}\b", low):
        out.append(_issue("ser_estar", text, m.start(), m.end(),
                          "Temporary states (tired, ill, busy, happy, nervous) take 'estar'.",
                          re.sub(r"^(soy|eres|es|somos|son)", lambda x: {"soy": "estoy", "eres": "estás", "es": "está", "somos": "estamos", "son": "están"}[x.group(1)], m.group(0))))
    for m in re.finditer(rf"\b(estoy|estás|está|estamos|están)\s+(muy\s+)?{TRAIT_ADJ}\b", low):
        out.append(_issue("ser_estar", text, m.start(), m.end(),
                          "Permanent traits (tall, short, clever, nationality) take 'ser'.",
                          re.sub(r"^(estoy|estás|está|estamos|están)", lambda x: {"estoy": "soy", "estás": "eres", "está": "es", "estamos": "somos", "están": "son"}[x.group(1)], m.group(0))))
    for m in re.finditer(r"(?<!\bme )(?<!\bte )(?<!\bse )\b(levanto|acuesto|ducho|despierto|llamo)\b"
                         r"(?=\s*(temprano|tarde|pronto|a las|a la una|todos|todas|cada|normalmente|siempre|[.,;!?]|$))", low):
        word = m.group(1)
        msg = "To give your name: 'Me llamo…'." if word == "llamo" else f"Daily-routine verbs are reflexive: 'me {word}'."
        out.append(_issue("reflexive", text, m.start(), m.end(), msg, f"me {word}"))
    for m in re.finditer(rf"\b(soy|es|eres) ((\d+|{NUM_WORDS}) años)\b", low):
        verb = {"soy": "tengo", "es": "tiene", "eres": "tienes"}[m.group(1)]
        out.append(_issue("tener_age", text, m.start(), m.end(), f"Age uses 'tener': '{verb} {m.group(2)}'.", f"{verb} {m.group(2)}", "major"))
    for m in re.finditer(r"\bla gente (son|están|tienen|hacen|van|piensan|creen)\b", low):
        sg = {"son": "es", "están": "está", "tienen": "tiene", "hacen": "hace", "van": "va", "piensan": "piensa", "creen": "cree"}[m.group(1)]
        out.append(_issue("agreement", text, m.start(), m.end(), f"'La gente' is singular: 'la gente {sg}'.", f"la gente {sg}", "major"))
    for m in re.finditer(r"\byo (gusta|gustan|encanta|encantan)\b", low):
        out.append(_issue("gustar_agreement", text, m.start(), m.end(),
                          f"'Gustar' works backwards: say 'me {m.group(1)}' (it pleases me), not 'yo {m.group(1)}'.",
                          f"me {m.group(1)}", "major"))
    for m in re.finditer(r"\b(mi|mis|tu|el|la|los|las) (?!fiesta|cumpleaños|concierto|partido|boda|reunión|clase|examen|cena|comida|evento|festival|"
                         r"vacaciones|verano|invierno|celebración|celebraciones|feria|carnaval|competición|torneo|excursión|viaje)"
                         r"(\w+) (es|son) en (el|la|los|las|mi|mis|casa|un|una)\b", low):
        verb = m.group(3)
        fix = m.group(0).replace(f" {verb} en ", f" {'está' if verb == 'es' else 'están'} en ")
        out.append(_issue("ser_estar", text, m.start(), m.end(),
                          "Location of a person or thing uses 'estar' (está en…). 'Ser' is only for where an event takes place.", fix))
    for m in re.finditer(r"\b(es|son|era)\s+(muy\s+)?bien\s*([.,;!?]|$)", low):      # "fue bien" (it went well) is natural
        out.append(_issue("bueno_bien", text, m.start(), m.end() - len(m.group(3)),
                          "After 'ser', use the adjective 'bueno/buena', not the adverb 'bien'.",
                          m.group(0).rstrip(".,;!? ").replace("bien", "bueno")))
    return out


def spacy_issues(doc, text, q_frames):
    out = []
    for sent in doc.sents:
        s_low = sent.text.lower()
        mvs = main_verbs(sent)
        frames = [verb_frame(v) for v in mvs]
        # 1. gustar-type agreement
        for tok in sent:
            if tok.lemma_.lower() in GUSTAR_LIKE and tok.pos_ in ("VERB", "AUX"):
                subj = next((c for c in tok.children if c.dep_ in ("nsubj", "csubj")), None)
                if subj is None:
                    continue
                v_num = tok.morph.get("Number")
                after = doc[tok.i + 1: sent.end]
                listy = any(t.lower_ in ("y", "e", ",", "ni") for t in after)    # "me encanta(n) el sol y el mar": both accepted
                inf_next = any(t.morph.get("VerbForm") == ["Inf"] for t in doc[tok.i + 1: min(sent.end, tok.i + 4)])
                is_object = any(c.lower_ == "a" and c.dep_ == "case" for c in subj.children)      # "a los jóvenes nos gusta…"
                coordinated = any(c.dep_ == "conj" for c in subj.children)
                # singular verb with a plural noun subject: "las películas me gusta" -> gustan
                boundary = subj.i > tok.i and any(t.pos_ in ("VERB", "AUX", "SCONJ") or t.lower_ in ("porque", "que")
                                                   for t in doc[tok.i + 1:subj.i])
                if v_num == ["Sing"] and subj.pos_ == "NOUN" and subj.morph.get("Number") == ["Plur"] \
                        and not (inf_next or is_object or coordinated or boundary or (subj.i > tok.i and listy)):
                    fix = re.sub(r"a$", "an", tok.text) if tok.text.endswith("a") else tok.text + "n"
                    out.append(_issue("gustar_agreement", text, tok.idx, tok.idx + len(tok.text),
                                      f"'{subj.text}' is plural, so the verb is plural: '{fix}'.", fix, "minor", "spacy"))
                # plural verb with an infinitive or a single singular thing: "me gustan jugar" -> gusta
                any_plural_after = any(t.pos_ in ("NOUN", "PROPN", "PRON") and t.morph.get("Number") == ["Plur"] for t in after)
                inf_subj = subj.pos_ == "VERB" and subj.morph.get("VerbForm") == ["Inf"]
                if v_num == ["Plur"] and not listy and (inf_next or inf_subj or (not any_plural_after and subj.i > tok.i
                                                                               and subj.morph.get("Number") == ["Sing"])):
                    fix = tok.text[:-1] if tok.text.endswith("n") else tok.text
                    out.append(_issue("gustar_agreement", text, tok.idx, tok.idx + len(tok.text),
                                      f"'{subj.text}' is singular (or an infinitive), so the verb is singular: '{fix}'.", fix, "minor", "spacy"))
        # 2. time marker vs tense of the main verb
        pm = PAST_MARKER.search(s_low)
        fm = FUTURE_MARKER.search(s_low)

        def governs(m, verb):
            """True if the time marker hangs off this verb (not off a relative/subordinate clause)."""
            if not m:
                return False
            start = sent.start_char + m.start()
            tok = next((t for t in sent if t.idx >= start), None)
            for _ in range(8):
                if tok is None:
                    return False
                if tok.i == verb.i or tok.i == verb.head.i and verb.dep_ == "cop":
                    return True
                if tok.pos_ in ("VERB", "AUX") and tok.i != verb.i:
                    return False
                if tok.head.i == tok.i:
                    return tok.i == verb.i or (verb.dep_ == "cop" and verb.head.i == tok.i)
                tok = tok.head
            return False
        for v0, f in zip(mvs, frames):
            v = next((c for c in v0.children if c.dep_ == "cop"), v0) if v0.pos_ not in ("VERB", "AUX") else v0
            person = (v.morph.get("Person") or ["1"])[0]
            number = (v.morph.get("Number") or ["Sing"])[0]
            if any(c.dep_ == "nsubj" and c.lower_ == "yo" for c in v.children) or (v.i > 0 and doc[v.i - 1].lower_ == "yo"):
                person, number = "1", "Sing"          # "yo juega" -> the fix is "jugué", not "jugó"
            lemma = v.lemma_.lower()
            if pm and f == "present" and lemma not in ("gustar", "encantar") and governs(pm, v):
                fix = preterite(lemma, person, number)
                if fix == v.text.lower():   # "jugamos/visitamos" are also preterite: correct after a past marker
                    continue
                if PRET_FORM.fullmatch(v.text.lower()) or not fix or not re.fullmatch(r"[a-záéíóúñ]*(ar|er|ir|ír)(se)?", lemma):
                    continue                 # already a preterite spelling, or no reliable infinitive to conjugate
                out.append(_issue("tense", text, v.idx, v.idx + len(v.text),
                                  f"'{pm.group(0)}' is past, but '{v.text}' is present. Use the past: '{fix}'.",
                                  fix, "major", "spacy"))
            if fm and f == "past" and governs(fm, v):
                fix = ir_a(lemma, person, number)
                if not fix:
                    continue
                out.append(_issue("tense", text, v.idx, v.idx + len(v.text),
                                  f"'{fm.group(0)}' is future, but '{v.text}' is past. Use the future: '{fix}'.",
                                  fix, "major", "spacy"))
        # 3. echoed 'tú' form: answering about yourself with the question's 2nd-person verb
        for v in mvs:
            t = v.text.lower()
            if v.pos_ in ("VERB", "AUX") and re.search(r"\w{2,}(aste|iste)$", t) and not v.lemma_.lower().endswith("istir"):
                person_fix = yo_from_tu_preterite(t)
                out.append(_issue("subject", text, v.idx, v.idx + len(v.text),
                                  f"'{v.text}' means 'you did'. To talk about yourself use '{person_fix}'.",
                                  person_fix, "major", "spacy"))
        # 4. subject-verb agreement (explicit pronoun or plural noun subject)
        for tok in sent:
            if tok.pos_ not in ("VERB", "AUX") or tok.morph.get("VerbForm") != ["Fin"] or tok.lemma_.lower() in GUSTAR_LIKE:
                continue
            # only present / preterite indicative: imperfect, conditional and subjunctive share yo/él forms
            if tok.morph.get("Mood") != ["Ind"] or tok.morph.get("Tense") not in (["Pres"], ["Past"]) \
                    or IMPF_FORM.fullmatch(tok.lower_) or COND_RE.fullmatch(tok.lower_):
                continue
            head = tok.head if tok.dep_ == "cop" else tok
            subj = next((c for c in head.children if c.dep_ == "nsubj"), None)
            if subj is None or subj.i > tok.i:
                continue
            if any(t.pos_ in ("VERB", "AUX") and t.morph.get("VerbForm") == ["Fin"] for t in doc[subj.i + 1:tok.i]):
                continue    # another verb in between: this noun is that verb's subject
            have = ((tok.morph.get("Person") or [""])[0], (tok.morph.get("Number") or [""])[0])
            conj = [c for c in subj.children if c.dep_ == "conj"]
            if conj:
                le = subj.left_edge.i
                if max(c.i for c in conj) > tok.i or (le > 0 and doc[le - 1].pos_ in ("VERB", "AUX")):
                    continue   # "se llama Carlos y mi madre se llama Ana": Carlos is the first verb's object
                want = ("1", "Plur") if any(t.lower_ == "yo" for t in subj.subtree) else ("3", "Plur")
            else:
                want = PRONOUN_PN.get(subj.lower_)
                # a noun subject only decides a 3rd-person verb (never overrides 'practico', 'comemos')
                if want is None and subj.pos_ == "NOUN" and have[0] == "3" and tok.i - subj.i <= 3:
                    want = ("3", "Plur") if subj.morph.get("Number") == ["Plur"] else ("3", "Sing") if subj.morph.get("Number") == ["Sing"] else None
            if not want or not all(have) or have == want:
                continue
            lemma = tok.lemma_.lower()
            fix = preterite(lemma, *want) if tok.morph.get("Tense") == ["Past"] else present(lemma, *want)
            if fix and fix != tok.lower_:
                out.append(_issue("agreement", text, tok.idx, tok.idx + len(tok.text),
                                  f"The subject is '{subj.text}', so the verb must agree: '{fix}'.", fix, "major", "spacy"))
        # 5. adjective after ser/estar agreeing with its subject (la playa es bonita)
        for tok in sent:
            if tok.pos_ != "ADJ" or tok.lower_ in ADJ_SKIP or not any(c.dep_ == "cop" for c in tok.children):
                continue
            cop = next(c for c in tok.children if c.dep_ == "cop")
            between = doc[cop.i + 1: tok.i]
            if any(t.lower_ not in ("muy", "bastante", "tan", "más", "menos", "un", "poco", "demasiado", "super", "súper") for t in between):
                continue
            subj = next((c for c in tok.children if c.dep_ == "nsubj" and c.pos_ == "NOUN" and c.i < cop.i), None)
            if subj is None or any(c.dep_ in ("conj", "appos") for c in subj.children) or any(c.dep_ == "conj" for c in tok.children):
                continue
            fix = inflect_adj(tok.lower_, (subj.morph.get("Gender") or [""])[0], (subj.morph.get("Number") or [""])[0])
            if fix and fix != tok.lower_:
                out.append(_issue("adj_agreement", text, tok.idx, tok.idx + len(tok.text),
                                  f"'{subj.text}' is {GENDER_NAME.get((subj.morph.get('Gender') or [''])[0], '')} "
                                  f"{'plural' if subj.morph.get('Number') == ['Plur'] else 'singular'}, so the adjective is '{fix}'.",
                                  fix, "minor", "spacy"))
        # 6. adjective next to its noun (una camiseta roja)
        for tok in sent:
            if tok.pos_ != "ADJ" or tok.dep_ != "amod" or tok.head.pos_ != "NOUN" or tok.lower_ in ADJ_SKIP:
                continue
            n = tok.head
            if n.i != tok.i - 1 or any(c.dep_ == "conj" for c in n.children) or not n.morph.get("Gender") \
                    or n.dep_ in ("nmod", "compound", "flat") or not any(c.dep_ == "det" for c in n.children):
                continue
            fix = inflect_adj(tok.lower_, (n.morph.get("Gender") or [""])[0], (n.morph.get("Number") or [""])[0])
            if fix and fix != tok.lower_:
                out.append(_issue("adj_agreement", text, tok.idx, tok.idx + len(tok.text),
                                  f"The adjective must match '{n.text}': '{fix}'.", fix, "minor", "spacy"))
        # 7. determiner + noun agreement
        for tok in sent:
            if tok.pos_ != "NOUN" or tok.i == 0:
                continue
            det = doc[tok.i - 1]
            forms = DET_FORMS.get(det.lower_)
            if not forms or det.pos_ != "DET" or det.head.i != tok.i or tok.lower_ in GENDER_EXCEPTIONS or tok.dep_ == "ROOT":
                continue
            if det.lower_ in ("la", "las", "los") and re.fullmatch(r"\w+o", tok.lower_):
                continue   # "la uso", "los compro": object pronoun + verb
            g, nb = (tok.morph.get("Gender") or [""])[0], (tok.morph.get("Number") or [""])[0]
            if not nb:
                continue
            ending_ok = (g == "Masc" and re.search(r"os?$", tok.lower_)) or (g == "Fem" and re.search(r"as?$", tok.lower_))
            want_g = g if ending_ok else forms["g"]          # gender only when the noun's ending confirms it (el día, la mano)
            fix = forms["table"][(want_g, nb)]
            if fix != det.lower_:
                out.append(_issue("det_agreement", text, det.idx, det.idx + len(det.text),
                                  f"'{det.text}' must match '{tok.text}': '{fix} {tok.text}'.", fix, "minor", "spacy"))
        # 8. missing reflexive pronoun with daily-routine verbs / llamarse
        for tok in sent:
            if tok.lemma_.lower() in ("levantar", "acostar", "duchar", "despertar", "llamar", "vestir", "lavar") \
                    and tok.morph.get("Person") == ["1"] and tok.i > 0 and doc[tok.i - 1].lower_ not in ("me", "te", "se", "nos") \
                    and not any(c.dep_ in ("obj", "iobj") for c in tok.children) and tok.lemma_.lower() != "llamar" \
                    and not any(t.pos_ in ("NOUN", "PROPN", "PRON") or t.lower_ == "a" for t in doc[tok.i + 1:tok.i + 3]):
                out.append(_issue("reflexive", text, tok.idx, tok.idx + len(tok.text),
                                  f"Daily-routine verbs are reflexive: 'me {tok.text.lower()}'.", f"me {tok.text.lower()}", "minor", "spacy"))
            nxt = doc[tok.i + 1] if tok.i + 1 < len(doc) else None
            if tok.lemma_.lower() == "llamar" and tok.lower_ == "llamo" and (tok.i == 0 or doc[tok.i - 1].lower_ != "me") \
                    and (nxt is None or nxt.is_punct or (nxt.text[:1].isupper() and nxt.pos_ == "PROPN")):
                out.append(_issue("reflexive", text, tok.idx, tok.idx + len(tok.text),
                                  "To give your name: 'Me llamo…'.", "me llamo", "minor", "spacy"))
    return out


# LanguageTool rules that are about writing, not speaking (transcripts have no real spelling/punctuation)
_LT_SKIP_CATEGORIES = {"TYPOS", "TYPOGRAPHY", "PUNCTUATION", "CASING", "STYLE", "REDUNDANCY", "MISC", "COLLOQUIALISMS"}
_LT_SKIP_RULES = {"Y_E_O_U", "CONJUNCIONES_Y_E", "Y_E", "O_U", "UPPERCASE_SENTENCE_START", "WHITESPACE_RULE", "MORFOLOGIK_RULE_ES", "ES_QUESTION_MARK",
                  "COMMA_PARENTHESIS_WHITESPACE", "DOUBLE_PUNCTUATION", "UNPAIRED_BRACKETS", "ES_SIMPLE_REPLACE"}


SMALL_WORDS = {"el", "la", "los", "las", "un", "una", "unos", "unas", "al", "del", "a", "de", "en", "por", "para", "mucho",
               "mucha", "muchos", "muchas", "este", "esta", "estos", "estas", "ese", "esa", "mi", "mis", "tu", "tus", "su", "sus",
               "otro", "otra", "otros", "otras", "todo", "toda", "todos", "todas", "poco", "poca", "pocos", "pocas"}


def strip_accents(s):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn")


_LT_CACHE = {}


def _lt_check(text):
    if text in _LT_CACHE:
        return _LT_CACHE[text]
    tool = lt()
    res = []
    if tool is not None and text.strip():
        try:
            res = list(tool.check(text))
        except Exception as e:
            log.error("LanguageTool check failed: %s", e)
    if len(_LT_CACHE) > 500:
        _LT_CACHE.clear()
    _LT_CACHE[text] = res
    return res


_EN_DICT = None


def english_dict():
    global _EN_DICT
    if _EN_DICT is None:
        try:
            with open("/usr/share/dict/words", encoding="utf-8") as f:
                _EN_DICT = {w.strip().lower() for w in f if w.strip().islower() and len(w.strip()) >= 3}
        except Exception as e:
            log.error("no English word list: %s", e)
            _EN_DICT = set()
    return _EN_DICT


def unknown_in_spanish(text):
    """Character spans LanguageTool's Spanish spell-checker does not recognise."""
    return {(m.offset, m.offset + m.error_length) for m in _lt_check(text)
            if (getattr(m, "rule_id", "") or "").startswith("MORFOLOGIK")}


def languagetool_issues(text):
    tool = lt()
    if tool is None or not text.strip():
        return []
    out = []
    try:
        for m in _lt_check(text):
            cat = getattr(m, "category", "") or ""
            rid = getattr(m, "rule_id", "") or ""
            if cat in _LT_SKIP_CATEGORIES or rid in _LT_SKIP_RULES:
                continue
            start = m.offset
            end = m.offset + m.error_length
            # gustar-type agreement is handled by spacy_issues (LanguageTool misreads it across sentences)
            if re.fullmatch(r"(gust|encant|interes|molest|duel|import|fascin|aburr|preocup)\w*", text[start:end].lower()):
                continue
            sugg = m.replacements[0] if m.replacements else None
            orig = text[start:end]
            if sugg and (strip_accents(sugg).lower() == strip_accents(orig).lower()):
                continue   # accent-only change: not audible in speech, transcription decides it
            ow, sw = orig.lower().split(), (sugg or "").lower().split()
            if not sugg or (ow and sw and ow[-1] != sw[-1] and not (len(ow) == 1 and ow[0] in SMALL_WORDS)):
                continue   # no fix, or it rewrites the noun/verb itself ("cereales"->"cereal", "viva"->"vivo"): unreliable on speech
            if re.search(r"CONCORD|AGREEMENT", rid):
                msg = "Agreement: gender or number does not match" + (f" (say '{sugg}')." if sugg else ".")
            elif re.search(r"PREP|_A_|DE_|EN_", rid):
                msg = "Preposition" + (f": say '{sugg}'." if sugg else " looks wrong.")
            else:
                msg = "Possible grammar error" + (f": try '{sugg}'." if sugg else ".")
            out.append(_issue("grammar", text, start, end, msg, sugg, "minor", "languagetool"))
    except Exception as e:
        log.error("LanguageTool check failed: %s", e)
    return out


def dedupe(issues):
    """Keep one issue per overlapping span, preferring major and rule-specific issues."""
    rank = {"major": 0, "minor": 1}
    issues = sorted(issues, key=lambda x: (x["start"], rank.get(x["severity"], 2), x["source"] == "languagetool"))
    kept = []
    for it in issues:
        if it.get("suggestion") and it["suggestion"].strip().lower() == it["text"].strip().lower():
            continue
        if any(not (it["end"] <= k["start"] or it["start"] >= k["end"]) for k in kept):
            continue
        kept.append(it)
    return kept


# =====================================================================
# Structures, vocabulary, fluency
# =====================================================================

STRUCTURE_PATTERNS = {
    "comparative": re.compile(r"\b(más|menos)\b[^.?!]{1,40}\bque\b|\btan\b[^.?!]{1,30}\bcomo\b"),
    "obligation": re.compile(r"\b(tengo|tienes|tiene|tenemos|tienen|tenía|tuve) que\b|\bhay que\b|\bdebo\b|\bdebería\b"),
    "negative": re.compile(r"\b(nunca|nada|nadie|tampoco|ningún|ninguna|ni)\b"),
    "connectors": re.compile(r"\b(aunque|sin embargo|además|por eso|por lo tanto|mientras|después de|antes de|ya que|cuando|si)\b"),
    "opinion": re.compile(r"\b(creo que|pienso que|en mi opinión|para mí|me parece|opino que|considero que)\b"),
}


PRET_FORM = re.compile(r"(?!\w+(aré|eré|iré)$)\w{2,}(é|aste|ó|amos|asteis|aron|í|iste|ió|imos|isteis|ieron|eron)|fui|fue|fuimos|fueron|hice|hizo|"
                       r"hicimos|hicieron|di|dio|vi|vio|tuve|tuvo|estuve|estuvo|pude|pudo|puse|puso|quise|quiso|vine|vino|dije|dijo")
SUBJ_TRIGGERS = {"que", "cuando", "ojalá", "aunque", "para", "antes", "hasta", "si"}


def structures(doc, text, skip=()):
    low = text.lower()
    found = set()
    for tok in doc:
        if tok.i in skip:
            continue
        tense, mood, form = tok.morph.get("Tense"), tok.morph.get("Mood"), tok.morph.get("VerbForm")
        if tok.pos_ in ("VERB", "AUX"):
            if tense == ["Past"] and form == ["Fin"] and PRET_FORM.fullmatch(tok.lower_):
                found.add("preterite")
            if tense == ["Imp"] and re.search(r"(aba|abas|ábamos|aban|ía|ías|íamos|ían)$|^(era|eras|éramos|eran|iba|ibas|íbamos|iban)$", tok.lower_):
                found.add("imperfect")
            if tense == ["Fut"]:
                found.add("simple future")
            if mood == ["Sub"] and any(t.lower_ in SUBJ_TRIGGERS for t in doc[max(0, tok.i - 4):tok.i]):
                found.add("subjunctive")
            if mood == ["Cnd"]:
                found.add("conditional")
        if tok.lemma_.lower() == "ir" and tok.dep_ == "aux" and tok.head.morph.get("VerbForm") == ["Inf"]:
            found.add("ir a + infinitive")
        if tok.lemma_.lower() == "haber" and tok.dep_ == "aux" and tok.head.morph.get("VerbForm") == ["Part"]:
            found.add("present perfect")
        if tok.lemma_.lower() in GUSTAR_LIKE:
            found.add("gustar-type verb")
        if tok.dep_ in ("acl", "acl:relcl") or (tok.lower_ in ("que", "donde") and tok.dep_ in ("nsubj", "obj", "obl", "advmod") and tok.head.dep_ in ("acl", "acl:relcl")):
            found.add("relative clause")
        if tok.lower_ in ("me", "te", "se", "nos") and tok.dep_ in ("expl:pv", "expl", "obj") and tok.head.pos_ == "VERB":
            found.add("reflexive verb")
    if COND_RE.search(low):
        found.add("conditional")
    for name, pat in STRUCTURE_PATTERNS.items():
        if pat.search(low):
            found.add(name)
    return sorted(found)


# Common English words a learner might drop into Spanish (not Spanish words themselves).
ENGLISH = set("""the and my your his her our their is are was were be been am i you he she we they it this that these those
with without for from of to in on at by about very really too also but or so because then than when where what who why how
free time friend friends family mother father brother sister school house home city town big small good bad nice
beautiful ugly cool fun funny boring interesting sport sports football soccer basketball tennis swimming music movie movies
film films game games play played playing like likes liked love loved hate watch watched go went going do did done
have has had will would can could should food eat ate pizza burger shop shopping clothes shirt shoes buy bought holiday
holidays trip beach weekend week year day today yesterday tomorrow morning evening night teacher teachers subject
subjects maths science history english spanish homework phone computer internet work job money car bus train plane
yes okay ok well like actually basically just maybe sometimes always never usually often blue red green yellow black white
medium large small expensive cheap""".split())


STOP_LEMMAS = {"ser", "estar", "tener", "haber", "ir", "hacer", "poder", "querer", "muy", "más", "también", "bueno"}


def content_lemmas(doc):
    return {t.lemma_.lower() for t in doc if t.pos_ in ("NOUN", "VERB", "ADJ", "ADV") and t.is_alpha and t.lemma_.lower() not in STOP_LEMMAS}


FILLERS = {"eh", "em", "ehm", "mm", "mmm", "um", "uh", "este", "ah", "eeh", "emm"}


def fluency(words):
    """words: [{word, start, end, probability}] from Whisper. Returns speech-rate and pause metrics."""
    ws = [w for w in (words or []) if str(w.get("word", "")).strip()]
    if len(ws) < 2:
        return None
    dur = max(0.1, ws[-1]["end"] - ws[0]["start"])
    gaps = [ws[i + 1]["start"] - ws[i]["end"] for i in range(len(ws) - 1)]
    long_pauses = [round(g, 1) for g in gaps if g >= 1.0]
    fillers = [w for w in ws if re.sub(r"[^\wáéíóúñ]", "", str(w["word"]).lower()) in FILLERS]
    probs = [float(w.get("probability", 1.0)) for w in ws]
    low_conf = [str(w["word"]).strip() for w in ws if float(w.get("probability", 1.0)) < 0.5]
    return {
        "words": len(ws), "seconds": round(dur, 1), "wpm": round(len(ws) / dur * 60),
        "long_pauses": len(long_pauses), "longest_pause": max(long_pauses) if long_pauses else 0,
        "fillers": len(fillers), "mean_confidence": round(sum(probs) / len(probs), 2),
        "low_confidence_words": low_conf[:12],
    }


# =====================================================================
# Answer-level analysis
# =====================================================================

# Words that are also Spanish (or loanwords Spanish uses): never flagged as English.
SPANISH_OVERLAP = {"picnic", "camping", "golf", "rugby", "hockey", "jazz", "rock", "pop", "web", "wifi", "online", "selfie", "chat",
                   "blog", "hobby", "show", "club", "sándwich", "sandwich", "ketchup", "beicon", "bacon", "yogur", "piercing",
                   "marketing", "software", "hardware", "email", "videojuego", "estrés", "fan", "fans", "gol", "surf", "skate",
                   "snowboard", "cómic", "cómics", "tenis", "pádel", "bádminton", "voleibol", "rap", "reggaeton", "reguetón",
                   "pizza", "internet", "bus", "has", "ha", "he",
                   "me", "a", "no", "son", "come", "de", "en", "con", "fin", "real", "mi", "sea", "ten", "pan", "red", "dime",
                   "mar", "sale", "once", "ha", "he", "use", "van", "pie", "pizza", "internet", "bus", "golf", "hockey",
                   "rugby", "chat", "web", "email", "wifi", "club", "fan", "show", "selfie", "app", "jeans", "sándwich",
                   "has", "ha", "he", "red", "son", "come"}


def in_cuando_clause(t):
    """Is this verb the verb of a 'cuando …' time clause (Cuando era pequeño / Cuando tenía diez años)?"""
    heads = [t, t.head] if t.dep_ in ("cop", "aux") else [t]
    if any(c.lower_ == "cuando" for h in heads for c in h.children):
        return True
    return t.i > 0 and t.doc[t.i - 1].lower_ == "cuando"


# verbs that are naturally 3rd person in an answer (weather, prices, times, things): never a wrong-person echo
IMPERSONAL = {"hacer", "haber", "ser", "estar", "costar", "empezar", "terminar", "abrir", "cerrar", "llover", "nevar", "valer",
              "faltar", "quedar", "pasar", "gustar", "encantar", "interesar", "doler", "salir", "llegar", "durar", "parecer", "tardar"}


def person_issues(question, doc, text, taken, register=None):
    """Answering as 'you' instead of 'I': the tú present ('Practicas tenis') or the examiner's usted verb ('Tiene quince años')."""
    out = []
    try:
        qd = nlp()(question or "")
    except Exception as e:
        log.error("spaCy failed on question: %s", e)
        return out
    usted = register == "usted" or bool(re.search(r"\busted\b", (question or "").lower()))
    usted_verbs = {t.lower_ for t in qd if t.pos_ in ("VERB", "AUX") and t.morph.get("Person") == ["3"]
                   and t.morph.get("Number") == ["Sing"] and t.lemma_.lower() not in IMPERSONAL
                   and not any(c.dep_ == "nsubj" and c.lower_ != "usted" for c in t.children)} if usted else set()
    tu_lemmas = {t.lemma_.lower() for t in qd if t.pos_ in ("VERB", "AUX") and t.morph.get("Person") == ["2"]}
    for sent in doc.sents:
        if sent.text.strip().endswith("?"):
            continue
        for t in sent:
            if t.pos_ not in ("VERB", "AUX") or t.morph.get("VerbForm") != ["Fin"] or (t.idx, t.idx + len(t.text)) in taken:
                continue
            if any(c.dep_ == "nsubj" for c in t.children) or t.lemma_.lower() in IMPERSONAL and t.lower_ not in usted_verbs:
                continue
            tense = "Past" if t.morph.get("Tense") == ["Past"] else "Pres"
            if t.morph.get("Tense") not in (["Pres"], ["Past"]) or t.morph.get("Mood") != ["Ind"]:
                continue
            fix = (preterite if tense == "Past" else present)(t.lemma_.lower(), "1", "Sing")
            if not fix or fix == t.lower_:
                continue
            # only an echo of the question's own tú verb; general 'tú' ("nunca te aburres") is normal Spanish
            if t.morph.get("Person") == ["2"] and t.morph.get("Number") == ["Sing"] and tense == "Pres" \
                    and t.lemma_.lower() in tu_lemmas and t.i == sent.start + (1 if sent[0].lower_ in ("sí", "no", "yo") else 0):
                out.append(_issue("subject", text, t.idx, t.idx + len(t.text),
                                  f"'{t.text}' means 'you …'. To talk about yourself use '{fix}'.", fix, "major", "spacy"))
            elif t.lower_ in usted_verbs:
                out.append(_issue("subject", text, t.idx, t.idx + len(t.text),
                                  f"'{t.text}' repeats the examiner's verb (it means 'you/he/she'). About yourself: '{fix}'.", fix, "major", "spacy"))
    return out


FILLER_RE = re.compile(r"\b(eh+|em+|ehm|mm+|um+|uh+|ah+|este)\b[,.]?", re.I)


def analyse_answer(question, transcript, words=None, register=None):
    text = (transcript or "").strip()
    q_frames = question_frames(question)
    if not text:
        return {"text": "", "q_frames": q_frames, "a_frames": [], "frame_ok": False, "missing_frames": q_frames,
                "issues": [], "structures": [], "lemmas": [], "word_count": 0, "fluency": fluency(words)}
    # hesitation fillers are blanked (same length, so issue offsets still match the transcript) before parsing
    parse_text = FILLER_RE.sub(lambda m: " " * len(m.group(0)), text)
    doc = nlp()(parse_text)
    a_frames = []
    for sent in doc.sents:
        past_here = bool(PAST_MARKER.search(sent.text.lower()))
        for v in main_verbs(sent):
            f = verb_frame(v)
            # nosotros -ar/-ir forms are identical in present and preterite: a past marker decides
            if f == "present" and past_here and preterite(v.lemma_.lower(), *(
                    (v.morph.get("Person") or ["1"])[0], (v.morph.get("Number") or ["Sing"])[0])) == v.lower_:
                f = "past"
            carrier = next((c for c in v.children if c.dep_ == "cop"), v)
            if f in ("imperfect", "past") and in_cuando_clause(carrier):
                continue      # "Cuando era pequeño, …": the time clause, not the answer's own verb
            if f:
                a_frames.append(f)
            if f == "past" and re.fullmatch(r"\w+(amos|imos)", v.lower_) and not past_here:
                a_frames.append("present")      # salimos / jugamos: present and preterite look the same
        if past_here:
            a_frames.append("past-marker")
        if FUTURE_MARKER.search(sent.text.lower()):
            a_frames.append("future-marker")
    # verbs inside subordinate clauses also count for future/conditional ("creo que seré médico")
    for t in doc:
        if t.pos_ not in ("VERB", "AUX"):
            continue
        if t.morph.get("Tense") == ["Fut"]:
            a_frames.append("future")
        if t.morph.get("Mood") == ["Cnd"] or COND_RE.fullmatch(t.lower_):
            a_frames.append("hypothetical")
        if t.lemma_.lower() == "ir" and t.dep_ == "aux" and t.head.morph.get("VerbForm") == ["Inf"]:
            a_frames.append("future")
        # an imperfect verb, but not the 'cuando era pequeño' time clause ("Cuando era pequeño juego…" is present)
        if IMPF_FORM.fullmatch(t.lower_) and not in_cuando_clause(t):
            a_frames.append("imperfect")
    low_t = parse_text.lower()
    if re.search(r"\b(quiero|quiere|queremos|pienso|piensa|espero|me gustaría|nos gustaría|voy a|vamos a|va a)\s+\w+(ar|er|ir)\b", low_t) \
            or re.search(r"\b(voy|vamos|va) (a|al|a la) [a-záéíóúñ]", low_t):      # "Voy a España": going (somewhere) = a plan
        a_frames.append("intent")
    for sent in doc.sents:
        first = next((t for t in sent if t.is_alpha and t.lower_ not in ("me", "te", "nos", "se", "no", "yo", "sí", "si", "bueno")), None)
        if first is not None and first.pos_ not in ("VERB", "AUX"):
            if PRET_FORM.fullmatch(first.lower_) and len(first.text) > 3:
                a_frames.append("past")
            elif re.fullmatch(r"\w{3,}(o|oy)", first.lower_) and first.pos_ in ("NOUN", "PROPN", "ADJ"):
                a_frames.append("present")
    finite = [t for t in doc if t.pos_ in ("VERB", "AUX") and t.morph.get("VerbForm") == ["Fin"]]
    looks_verbal = re.match(r"\s*(?:(?:sí,?|si,?|no,?|me|te|nos|se|yo|normalmente|siempre|nunca|también|bueno,?) )*[a-záéíóúñ]+(o|oy|amos|emos|imos|é|í)\b",
                            parse_text.lower())
    missing = []
    if finite or looks_verbal:    # a verbless answer ("Mañana." / "A España con mi familia.") has no time frame to judge
        for f in q_frames:
            if f == "imperfect" and "imperfect" not in a_frames:
                missing.append("imperfect")
            elif f == "past" and not ({"past", "imperfect"} & set(a_frames)):
                missing.append("past")
            elif f == "future" and not ({"future", "intent", "hypothetical"} & set(a_frames)
                                        or ("future-marker" in a_frames and not {"past", "imperfect"} & set(a_frames))):
                missing.append("future")
            elif f == "future-soft" and a_frames and set(a_frames) <= {"past", "imperfect", "past-marker"}:
                missing.append("future")
            elif f == "hypothetical" and not ({"hypothetical", "future", "intent"} & set(a_frames)):
                missing.append("hypothetical")
            elif f == "present" and finite:
                if all(t.morph.get("Tense") in (["Past"], ["Imp"]) and t.lower_ not in ("era", "eran", "fue")
                       for t in finite) and not ({"present", "intent"} & set(a_frames)):
                    missing.append("present")
    tip = None
    if "hypothetical" in missing:
        tip = "The question is hypothetical (…rías / te gustaría). Answer with the conditional: 'me gustaría…', 'practicaría…'."
    if "imperfect" in missing:
        tip = "The question is about what you used to do (…abas/…ías, cuando eras pequeño). Answer with the imperfect: 'jugaba…', 'iba…', 'tenía…'."
    unknown = unknown_in_spanish(text)
    en_dict = english_dict()
    english = [t for t in doc if t.is_alpha and not (t.lower_ in SPANISH_OVERLAP) and (
               t.lower_ in ENGLISH or ((t.idx, t.idx + len(t.text)) in unknown and t.lower_ in en_dict
                                       and not (t.text[:1].isupper() and t.i > 0)))]
    eng_issues = [_issue("english", text, t.idx, t.idx + len(t.text),
                         "English word: it is not credited. Use the Spanish word, or describe it in Spanish.", None, "major", "rule")
                  for t in english]
    eng_spans = [(i["start"], i["end"]) for i in eng_issues]
    other = [i for i in spacy_issues(doc, text, q_frames) + verb_form_issues(doc, text) + pattern_issues(text) + languagetool_issues(text)
             if not any(not (i["end"] <= a or i["start"] >= b) for a, b in eng_spans)]
    issues = dedupe(eng_issues + other)
    issues = dedupe(issues + person_issues(question, doc, text, {(i["start"], i["end"]) for i in issues}, register))
    eng_idx = {t.i for t in english}
    return {
        "text": text, "q_frames": q_frames, "a_frames": sorted(set(a_frames)), "frame_ok": not missing,
        "missing_frames": missing, "frame_tip": tip, "issues": issues, "structures": structures(doc, text, eng_idx),
        "lemmas": sorted(content_lemmas(doc) - {t.lower_ for t in english}),
        "word_count": len([t for t in doc if t.is_alpha and t.i not in eng_idx]),
        "english_words": [t.text for t in english],
        "has_verb": bool(finite or looks_verbal),
        "fluency": fluency(words),
    }
