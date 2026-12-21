"""One-off offline labelling of role-play questions with a theme (Claude Code CLI, batched).
Output: data/rp_topic_labels.json  {"<roleplay id>#<n>": "<theme>"}
Feedback does NOT use this CLI; only the labels are produced here once and stored."""
import json, os, re, subprocess, tempfile, logging, time
ROOT = os.path.expanduser("~/Downloads/personal/igcse-speaking")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("classify")
THEMES = ["Familia y amigos", "Ropa y compras", "Comida y bebida", "Salud y deporte", "Tiempo libre y ocio",
          "Viajes y transporte", "Estudios y colegio", "Trabajo y futuro", "Idiomas y cultura",
          "Fiestas y celebraciones", "Tecnología", "Medio ambiente y naturaleza", "Casa y lugar donde vives",
          "Personal e identidad"]
bank = json.load(open(os.path.join(ROOT, "data", "bank.json"), encoding="utf-8"))
items = []
for r in bank["roleplays"]:
    for q in r["questions"]:
        items.append({"key": f"{r['id']}#{q['n']}", "question": re.sub(r"\s*\[PAUSA\]\s*", " ", q["text"]), "context": r["context"]})
log.info("questions to label: %d", len(items))
out_path = os.path.join(ROOT, "data", "rp_topic_labels.json")
labels = json.load(open(out_path, encoding="utf-8")) if os.path.exists(out_path) else {}
todo = [i for i in items if i["key"] not in labels]
BATCH = 90
for b in range(0, len(todo), BATCH):
    chunk = todo[b:b + BATCH]
    lines = "\n".join(f'{i["key"]} | {i["question"]}' for i in chunk)
    prompt = ("Label each Spanish speaking-exam question with exactly ONE theme from this list (copy the text exactly):\n- "
              + "\n- ".join(THEMES) +
              "\nChoose the theme the question is mainly about (e.g. clothes shopping=Ropa y compras; cinema/TV/music/hobbies=Tiempo libre y ocio; "
              "school/study=Estudios y colegio; job=Trabajo y futuro; food=Comida y bebida; trips/holidays/transport=Viajes y transporte; "
              "parties/birthdays=Fiestas y celebraciones; phones/internet=Tecnología; weather/nature/animals=Medio ambiente y naturaleza; "
              "home/town/country=Casa y lugar donde vives; family/friends=Familia y amigos; health/sport=Salud y deporte; languages=Idiomas y cultura; "
              "personal details/likes and personality=Personal e identidad).\n"
              "Input lines are 'key | question'. Return ONLY a JSON object mapping each key to its theme. No prose, no code fences.\n\n" + lines)
    with tempfile.TemporaryDirectory() as cwd:
        p = subprocess.run(["/opt/homebrew/bin/claude", "-p", "--output-format", "json"], input=prompt,
                           capture_output=True, text=True, timeout=900, cwd=cwd)
    try:
        if p.returncode != 0:
            raise RuntimeError(p.stderr[:300])
        res = json.loads(p.stdout)["result"]
        obj = json.loads(res[res.find("{"): res.rfind("}") + 1])
        good = {k: v for k, v in obj.items() if v in THEMES and k in {i["key"] for i in chunk}}
        labels.update(good)
        log.info("batch %d: %d/%d labelled", b // BATCH + 1, len(good), len(chunk))
    except Exception as e:
        log.error("batch %d failed: %s", b // BATCH + 1, e)
    json.dump(labels, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    time.sleep(1)
log.info("done: %d/%d labelled", len(labels), len(items))
