"""Parse 0530/03 teachers' notes (2021+ format) into structured role plays and topic conversations.

Source: txt/pc/*_tn_03.txt (pdftotext -layout output of PapaCambridge teachers' notes).
Old pre-2021 format (Role Play A/B, topic presentation, general conversation) is NOT parsed: different exam.
"""
import glob, json, os, re, sys

ROOT = os.path.expanduser("~/Downloads/personal/igcse-speaking")
SRC = os.path.join(ROOT, "txt", "pc")
OUT = os.path.join(ROOT, "data", "questions.json")

SESSION_RE = re.compile(r"0530_([a-z]\d{2})_tn_0?3\.txt$")
QNUM_RE = re.compile(r"^\s*([1-5])\s{2,}(\S.*)$")


def clean(lines):
    out = []
    for ln in lines:
        s = re.sub(r"\s+", " ", ln).strip()
        if not s:
            continue
        # drop page footers / boilerplate
        if s.startswith("© UCLES") or re.match(r"^\d+$", s) or "0530/03/" in s:
            continue
        out.append(s)
    return out


FOOTER = ("Teacher/examiner scripts", "Questions     If the candidate", "If the candidate", "give a relevant", "not give a relevant",
          "Repeat the question", "Ask the next question", "Ask the alternative", "repeat it once", "question(s) provided",
          "1 and 2", "3, 4 and 5", "Preguntas     Haga", "must ask up to", "to make sure that", "•")


def parse_topics(lines):
    """Topic conversations: each 'TOPIC n' block -> name + 5 main questions with alternatives.

    Layout (pdftotext): 'Tema: X', then numbered main questions 1-5; 'Preguntas alternativas'
    lines give the alternative for the preceding main question; a bullet '•' or the next
    'TOPIC' heading ends the block.
    """
    topics, cur, mode, done = [], None, None, True
    for s in lines:
        if s.startswith("TOPIC "):
            cur, mode, done = None, None, False
            continue
        if s.startswith("Tema:"):
            cur = {"name": s.split(":", 1)[1].strip(), "questions": []}
            topics.append(cur)
            mode, done = None, False
            continue
        if cur is None or done:
            continue
        if s.startswith("•"):
            done = True
            continue
        if s.startswith(("Preguntas alternativas", "Pregunta alternativa")):
            mode = "alt"
            continue
        if s.startswith("Preguntas") and "Haga" in s:
            mode = "main"
            continue
        if s.startswith(FOOTER) or s.startswith("©"):
            continue
        qm = re.match(r"^([1-5])\s+(\S.*)$", s)
        if qm and int(qm.group(1)) == len(cur["questions"]) + 1:
            cur["questions"].append({"n": int(qm.group(1)), "text": qm.group(2).strip(), "alternatives": []})
            mode = "main"
            continue
        if mode == "alt" and cur["questions"]:
            cur["questions"][-1]["alternatives"].append(s)
        elif mode == "main" and cur["questions"] and not cur["questions"][-1]["text"].rstrip().endswith(("?", "]", ".")):
            cur["questions"][-1]["text"] += " " + s
    # join each question's alternative lines into one string
    for t in topics:
        for q in t["questions"]:
            q["alternatives"] = " ".join(q["alternatives"]).strip()
    return topics


def parse_roleplays(lines):
    """Role plays: each 'CANDIDATE CARD n' block -> context, partner, 5 questions."""
    cards, cur, state = [], None, None
    for s in lines:
        m = re.match(r"^CANDIDATE CARD (\d+)$", s)
        if m:
            cur = {"card": int(m.group(1)), "partner": None, "context": "", "questions": []}
            cards.append(cur)
            state = None
            continue
        if cur is None or s.startswith(FOOTER) or s.startswith("©"):
            continue
        if s.startswith("Profesor(a):"):
            cur["partner"] = s.split(":", 1)[1].strip()
            continue
        if s.startswith("Contexto"):
            state = "context"
            txt = re.sub(r"^Contexto\s*", "", s)
            txt = re.sub(r"^Diga:\s*", "", txt)
            cur["context"] = txt.strip()
            continue
        if s.startswith("Preguntas") and "Haga" in s:
            state = "questions"
            continue
        if state == "context":
            cur["context"] = (cur["context"] + " " + s).strip()
            continue
        if state == "questions":
            if s.startswith("Responda de forma apropiada y termine"):
                state = None
                continue
            if s.startswith("Responda"):
                continue
            qm = re.match(r"^([1-5])\s+(\S.*)$", s)
            if qm and int(qm.group(1)) == len(cur["questions"]) + 1:
                cur["questions"].append({"n": int(qm.group(1)), "text": qm.group(2).strip()})
            elif cur["questions"] and not cur["questions"][-1]["text"].rstrip().endswith(("?", "]", ".")):
                cur["questions"][-1]["text"] += " " + s
    return cards


def main():
    sessions = {}
    problems = []
    for path in sorted(glob.glob(os.path.join(SRC, "*_tn_03.txt"))):
        code = SESSION_RE.search(os.path.basename(path))
        if not code:
            continue
        sess = code.group(1)  # e.g. m21, s24
        year = int(sess[1:])
        if year < 21:
            continue  # pre-2021 format: out of scope
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = clean(f.read().splitlines())
        # Restrict to the scripts section: from first "Teacher/examiner scripts" heading
        start = next((i for i, s in enumerate(lines) if "Teacher/examiner scripts" in s or "Role plays" in s), 0)
        body = lines[start:]
        topics = parse_topics(body)
        roleplays = parse_roleplays(body)
        if len(roleplays) != 9 or len(topics) != 7:
            problems.append(f"{sess}: roleplays={len(roleplays)} topics={len(topics)}")
        sessions[sess] = {"source": os.path.basename(path), "roleplays": roleplays, "topics": topics}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(sessions, f, ensure_ascii=False, indent=2)
    print(f"sessions parsed: {len(sessions)}")
    for p in problems:
        print("CHECK", p)


if __name__ == "__main__":
    main()
