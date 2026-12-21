"""One-off offline content preparation (Claude Code CLI, batched). Marking never calls this; results are stored.

Job A  data/topic_extras.json   {"<topic key>": {model_answer, keywords[], intent_group, theme}}
       model_answer = a top-band (13–15) IGCSE answer, for the results page
       keywords     = words a relevant answer is likely to contain (used by the local off-topic check)
       intent_group = canonical label so two questions asking the same thing are never in one exam
Job B  data/roleplay_cards.json [{id, theme, context, partner, register, questions:[{n, text, frame, model_answer, keywords[]}]}]
       new role-play cards per theme, built from the real 2021–2026 cards' questions, following the real card shape
       (Q1–Q2 short present, Q3–Q5 include a past and a future, one or two two-part questions with [PAUSA]).

Resumable: finished keys / themes are skipped. Run:  python3 scripts/generate_content.py [topic|cards|all]
"""
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import time

ROOT = os.path.expanduser("~/Downloads/personal/igcse-speaking")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                    handlers=[logging.FileHandler(os.path.join(ROOT, "data", "generate.log")), logging.StreamHandler()])
log = logging.getLogger("generate")

THEMES = ["Personal e identidad", "Familia y amigos", "Casa y lugar donde vives", "Estudios y colegio", "Trabajo y futuro",
          "Tiempo libre y ocio", "Salud y deporte", "Comida y bebida", "Ropa y compras", "Viajes y transporte",
          "Fiestas y celebraciones", "Idiomas y cultura", "Tecnología", "Medio ambiente y naturaleza"]
CARDS_PER_THEME = 20

bank = json.load(open(os.path.join(ROOT, "data", "bank.json"), encoding="utf-8"))
pool = json.load(open(os.path.join(ROOT, "data", "question_pool.json"), encoding="utf-8"))
X_PATH = os.path.join(ROOT, "data", "topic_extras.json")
C_PATH = os.path.join(ROOT, "data", "roleplay_cards.json")


class LimitReached(Exception):
    pass


def claude(prompt):
    with tempfile.TemporaryDirectory() as cwd:
        p = subprocess.run(["/opt/homebrew/bin/claude", "-p", "--model", "sonnet", "--output-format", "json"], input=prompt,
                           capture_output=True, text=True, timeout=1800, cwd=cwd)
    j = json.loads(p.stdout) if p.stdout.strip().startswith("{") else {}
    if p.returncode != 0 or j.get("is_error"):
        msg = j.get("result") or p.stderr[:300] or p.stdout[:300]
        if j.get("api_error_status") == 429 or "limit" in str(msg).lower():
            raise LimitReached(msg)
        raise RuntimeError(msg)
    log.info("call cost $%.3f", j.get("total_cost_usd", 0))
    res = j["result"]
    start = min([i for i in (res.find("{"), res.find("[")) if i >= 0])
    end = max(res.rfind("}"), res.rfind("]")) + 1
    return json.loads(res[start:end])


# ---------------------------------------------------------------- Job A
TOPIC_RULES = """You are an experienced Cambridge IGCSE Spanish (0530) speaking examiner preparing a practice app.
For each topic-conversation question below write:
- "model_answer": what a strong 15–16-year-old candidate would say (top band 13–15): 30–50 words of natural, accurate
  IGCSE-level Spanish, first person, answering EVERY part of the question (both parts if there is a [PAUSA]), in the time
  frame the question asks for, with at least one reason (porque / ya que) and one extra detail. No English.
- "keywords": 15–30 lowercase Spanish words (lemmas, no accents removed) that a RELEVANT answer is likely to contain,
  including the obvious synonyms and the typical answers (e.g. for "¿Qué deporte practicas?": fútbol, tenis, baloncesto,
  natación, nadar, correr, deporte, jugar, practicar, equipo, gimnasio, partido…). Do not include function words.
- "intent_group": 2–4 Spanish words naming WHAT the question asks about, as a canonical label. Questions that ask the
  same thing in different words MUST get the same label (e.g. "¿Cuál es tu deporte favorito?" and "¿Qué deporte
  practicas?" -> "deporte favorito"; "¿Dónde vives?" and "¿En qué lugar vives?" -> "lugar de residencia").
  Prefer labels from this list when one fits: {groups}
- "theme": the ONE theme from this list the question is really about (copy exactly): {themes}
Return ONLY a JSON object mapping each key to {{"model_answer","keywords","intent_group","theme"}}. No prose, no fences.

INPUT ("key | theme now | question || alternative"):
"""


def job_topic():
    extras = json.load(open(X_PATH, encoding="utf-8")) if os.path.exists(X_PATH) else {}
    keys = [k for k, v in pool.items() if v["mode"] == "topic" and k not in extras]
    log.info("topic questions to prepare: %d (done %d)", len(keys), len(extras))
    for i in range(0, len(keys), 20):
        batch = keys[i:i + 20]
        groups = sorted({v["intent_group"] for v in extras.values()})[:150]
        lines = [f"{k} | {pool[k]['theme']} | {pool[k]['text']}" + (f" || {pool[k]['alternative']}" if pool[k]["alternative"] else "")
                 for k in batch]
        prompt = TOPIC_RULES.format(groups=", ".join(groups) or "(none yet)", themes=", ".join(THEMES)) + "\n".join(lines)
        try:
            obj = claude(prompt)
            ok = 0
            for k, v in obj.items():
                if k in batch and isinstance(v, dict) and isinstance(v.get("model_answer"), str) \
                        and isinstance(v.get("keywords"), list) and v.get("theme") in THEMES and v.get("intent_group"):
                    extras[k] = {"model_answer": v["model_answer"].strip(),
                                 "keywords": sorted({str(w).lower().strip() for w in v["keywords"] if str(w).strip()}),
                                 "intent_group": str(v["intent_group"]).lower().strip(), "theme": v["theme"]}
                    ok += 1
            log.info("topic batch %d: %d/%d prepared", i // 20 + 1, ok, len(batch))
        except LimitReached as e:
            log.error("usage limit reached, stopping (rerun later to resume): %s", e)
            break
        except Exception as e:
            log.error("topic batch %d failed: %s", i // 20 + 1, e)
        json.dump(extras, open(X_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        time.sleep(1)
    log.info("topic extras: %d / %d", len(extras), sum(1 for v in pool.values() if v["mode"] == "topic"))


# ---------------------------------------------------------------- Job B
CARD_RULES = """You are an experienced Cambridge IGCSE Spanish (0530) examiner writing NEW role-play cards for a practice app.
Theme: {theme}. Write {n} new cards. Use the REAL cards and questions below as your source material: reuse and adapt
their situations and question wording, but every new card must be a NEW combination - never copy a real card's five
questions. Vary the situations (with a friend, an exchange family, a shop, a hotel, a job interview, the doctor, a
ticket office, a teacher…) as fits the theme.

Each card follows the real exam shape exactly:
- "context": 1–2 short sentences in Spanish setting the scene for the candidate (tú), e.g. "Estás en España con tu
  amigo/a español(a). Vais a ir al cine esta tarde." then the examiner's role sentence, e.g. "Yo soy tu amigo/amiga."
- "partner": who the examiner plays (e.g. "Tu amigo/amiga", "El dependiente / La dependienta").
- "register": "tú" for friends/family/teachers of the same age; "usted" for staff, officials, employers and doctors -
  then the questions use usted ("¿Qué desea?", "¿Cuántos años tiene?"). Candidates must learn to hear both.
- exactly 5 questions, all part of this ONE situation, in a natural order:
  Q1 and Q2: short, simple present (or "¿Qué quieres…?" / "¿A qué hora…?") with NO second part.
  Q3–Q5: at least one past question and at least one future or conditional question; one or two of them have a second
  part after " [PAUSA] " (often "¿Por qué?" or a follow-up), as in the real cards.
  Simple IGCSE-level Spanish. Every question ends with "?" (or "?]" style is not allowed - put [PAUSA] between parts).
For each question also give:
- "frame": present | past | future | conditional (the time frame the answer needs; use the first part's if two)
- "model_answer": a short, correct answer that earns full marks (2): 5–15 words, first person, right time frame,
  answering both parts if there is a [PAUSA].
- "keywords": 8–20 lowercase Spanish words a RELEVANT answer is likely to contain (typical answers and synonyms).
Return ONLY a JSON array of cards: [{{"context","partner","register","questions":[{{"n","text","frame","model_answer","keywords"}}]}}].

REAL CARDS AND QUESTIONS ON THIS THEME:
"""


def real_material(theme):
    lines = []
    for r in bank["roleplays"]:
        qs = [(q["n"], pool.get(f"{r['id']}#{q['n']}", {})) for q in r["questions"]]
        if sum(1 for _, v in qs if v.get("theme") == theme) >= 2:
            lines.append(f"CARD: {r['context']}")
            lines += [f"  {q['n']}. {q['text']}" for q in r["questions"]]
    extra = [v["source"] for v in pool.values() if v["mode"] == "roleplay" and v["theme"] == theme]
    lines.append("OTHER REAL QUESTIONS ON THIS THEME: " + " / ".join(extra[:80]))
    return "\n".join(lines)


def valid_card(c):
    try:
        qs = c["questions"]
        if len(qs) != 5 or c.get("register") not in ("tú", "usted") or not c.get("context"):
            return False
        if any("[PAUSA]" in q["text"] for q in qs[:2]):
            return False
        fr = [q["frame"] for q in qs]
        if "past" not in fr[2:] or not ({"future", "conditional"} & set(fr[2:])):
            return False
        return all(q["text"].strip().endswith("?") and q["model_answer"] and isinstance(q["keywords"], list) for q in qs)
    except Exception as e:
        log.warning("invalid card: %s", e)
        return False


def job_cards():
    cards = json.load(open(C_PATH, encoding="utf-8")) if os.path.exists(C_PATH) else []
    for theme in THEMES:
        have = sum(1 for c in cards if c["theme"] == theme)
        tries = 0
        while have < CARDS_PER_THEME and tries < 3:
            tries += 1
            n = min(10, CARDS_PER_THEME - have)
            try:
                out = claude(CARD_RULES.format(theme=theme, n=n) + real_material(theme))
                good = [c for c in out if valid_card(c)]
                for c in good:
                    have += 1
                    slug = re.sub(r"[^a-z]+", "-", theme.lower())[:20].strip("-")
                    cards.append({"id": f"gen-{slug}-{have}", "theme": theme, "context": c["context"].strip(),
                                  "partner": c.get("partner", ""), "register": c["register"],
                                  "questions": [{"n": i + 1, "text": q["text"].strip(), "frame": q["frame"],
                                                 "model_answer": q["model_answer"].strip(),
                                                 "keywords": sorted({str(w).lower().strip() for w in q["keywords"]})}
                                                for i, q in enumerate(c["questions"])]})
                log.info("%s: %d valid of %d returned (now %d)", theme, len(good), len(out), have)
            except LimitReached as e:
                log.error("usage limit reached, stopping (rerun later to resume): %s", e)
                json.dump(cards, open(C_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                return
            except Exception as e:
                log.error("%s card batch failed: %s", theme, e)
            json.dump(cards, open(C_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log.info("cards: %d", len(cards))


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("topic", "all"):
        job_topic()
    if what in ("cards", "all"):
        job_cards()


# ---------------------------------------------------------------- Job C: cards v2 (council-3 review)
# One named situation per card, so no two cards are the same scenario; real-paper scenarios (police, lost property,
# pharmacy, taxi, airport, hire, bank…) are included; stricter rules for register, level and answerability.
SITUATIONS = {
    "Personal e identidad": [
        "rellenar una ficha de inscripción en un club juvenil (recepcionista, usted)", "presentarte a tu familia de intercambio el primer día (tú)",
        "hablar con un nuevo compañero de clase en tu primer día en un instituto español (tú)", "abrir una cuenta de estudiante en un banco (empleado, usted)",
        "inscribirte en un campamento de verano (monitor/a, usted)", "pedir un carné de la biblioteca municipal (bibliotecario/a, usted)",
        "hablar por videollamada con tu nuevo corresponsal (tú)", "inscribirte en una academia de idiomas (secretario/a, usted)",
        "hablar con la madre de tu amigo español que acabas de conocer (usted)", "describir a tu amigo perdido en un centro comercial a un guardia de seguridad (usted)",
        "conocer a un chico/una chica en un albergue juvenil (tú)", "presentarte en una fiesta de cumpleaños de un amigo español (tú)",
        "hacerte socio de un gimnasio (recepcionista, usted)", "hablar con tu nuevo entrenador del equipo (usted)",
        "presentarte al grupo en el primer día de un curso de verano (profesor/a, usted)", "hablar con un vecino nuevo en tu edificio en España (usted)",
        "hacer una entrevista para la revista del instituto sobre ti (estudiante periodista, tú)", "pedir un pase para un festival de música (taquillero/a, usted)",
        "renovar el pasaporte en el consulado (funcionario/a, usted)", "conocer al hermano de tu amigo en la estación (tú)"],
    "Familia y amigos": [
        "llamar a tu amigo español para invitarle a tu casa (tú)", "organizar una sorpresa para la abuela de tu amigo (tú)",
        "hablar con la madre de tu familia de intercambio después de cenar (usted)", "planear un fin de semana con tu primo español (tú)",
        "hablar con un amigo que está triste por una pelea (tú)", "pedir permiso al padre de tu amigo para salir por la noche (usted)",
        "ayudar a tu hermano menor a preparar una fiesta (tú)", "conocer a la novia/el novio de tu amigo (tú)",
        "hablar con tu amigo sobre un regalo para su madre (tú)", "visitar a tu tía en Madrid (tú)",
        "hablar con la profesora sobre tu nuevo amigo del intercambio (usted)", "buscar a tu hermano pequeño perdido en un parque (policía, usted)",
        "cuidar a los niños de una familia española (madre/padre, usted)", "planear una excursión con tu mejor amiga (tú)",
        "hablar con tu amigo sobre su nueva mascota (tú)", "llamar a tu abuelo español por su cumpleaños (tú)",
        "hablar con un amigo que se va a mudar (tú)", "ir al zoo con la familia de tu amigo (tú)",
        "presentar a tu amigo inglés a tus amigos españoles (tú)", "hablar con los vecinos de tu familia de intercambio (usted)"],
    "Casa y lugar donde vives": [
        "alquilar un piso de vacaciones (agente inmobiliario, usted)", "llegar a casa de tu familia de intercambio (madre/padre, usted)",
        "pedir información en la oficina de turismo de un pueblo (usted)", "enseñar tu ciudad a un amigo español que te visita (tú)",
        "reservar una habitación en un hotel por teléfono (recepcionista, usted)", "quejarte en un hotel de un problema en la habitación (recepcionista, usted)",
        "buscar habitación en una residencia de estudiantes (encargado/a, usted)", "hablar con tu amigo sobre su casa nueva (tú)",
        "ayudar a tu familia de intercambio con las tareas de casa (tú)", "pedir direcciones a un señor en la calle (usted)",
        "hacer un intercambio de casas para las vacaciones (propietario/a, usted)", "hablar con un vecino sobre el barrio (usted)",
        "llegar a un camping (recepcionista, usted)", "denunciar un robo en tu piso de vacaciones (policía, usted)",
        "hablar con tu amigo sobre dónde vivir en el futuro (tú)", "llamar a un fontanero por una avería (usted)",
        "reservar un albergue juvenil (recepcionista, usted)", "describir tu pueblo a tu corresponsal por teléfono (tú)",
        "mudarte con tu familia y hablar con el de la mudanza (usted)", "organizar tu dormitorio con tu hermano/hermana española (tú)"],
    "Estudios y colegio": [
        "matricularte en un instituto español para un trimestre (secretario/a, usted)", "hablar con tu amigo sobre los exámenes (tú)",
        "pedir ayuda a un profesor después de clase (usted)", "organizar un proyecto en grupo con un compañero (tú)",
        "hablar con tu amigo español sobre tu primer día en su instituto (tú)", "inscribirte en una excursión del instituto (profesor/a, usted)",
        "hablar con el director/la directora sobre un intercambio escolar (usted)", "perder tu mochila en el instituto (conserje, usted)",
        "apuntarte a una actividad extraescolar (monitor/a, usted)", "preparar una presentación oral con un compañero (tú)",
        "hablar con el orientador sobre tus estudios futuros (usted)", "comprar material escolar en una papelería (dependiente/a, usted)",
        "hablar con tu amigo sobre las reglas del instituto (tú)", "hablar con un estudiante nuevo en el comedor (tú)",
        "organizar la fiesta de fin de curso (compañero/a, tú)", "llamar al instituto porque estás enfermo (secretario/a, usted)",
        "pedir un libro en la biblioteca del instituto (bibliotecario/a, usted)", "hablar con tu amigo sobre una visita a la universidad (tú)",
        "hablar de los deberes con tu compañero de intercambio (tú)", "inscribirte en un curso de español en verano (secretario/a, usted)"],
    "Trabajo y futuro": [
        "entrevista para un trabajo de verano en una cafetería (encargado/a, usted)", "entrevista para trabajar en un campamento infantil (director/a, usted)",
        "pedir trabajo de canguro a una familia española (madre/padre, usted)", "hablar con tu amigo sobre su trabajo a tiempo parcial (tú)",
        "hacer prácticas en una oficina, primer día (jefe/a, usted)", "entrevista para trabajar en una tienda de ropa (gerente, usted)",
        "hablar con el orientador sobre tu futuro profesional (usted)", "llamar por un anuncio de trabajo en un hotel (recepcionista, usted)",
        "trabajar de voluntario en una ONG (coordinador/a, usted)", "hablar con tu amigo sobre sus planes después del instituto (tú)",
        "entrevista para repartir periódicos (jefe/a, usted)", "pedir información sobre un curso de formación (secretario/a, usted)",
        "hablar con tu tío sobre su profesión (tú)", "entrevista para ayudar en una granja en verano (granjero/a, usted)",
        "hablar con un amigo sobre ahorrar dinero (tú)", "entrevista para trabajar en un parque de atracciones (encargado/a, usted)",
        "hablar con tu profesor sobre una carta de recomendación (usted)", "trabajar como guía turístico, hablar con el jefe (usted)",
        "hablar con tu amigo sobre trabajar en el extranjero (tú)", "entrevista para trabajar en una piscina como socorrista (director/a, usted)"],
    "Tiempo libre y ocio": [
        "comprar entradas para el cine (taquillero/a, usted)", "organizar una salida el sábado con tu amigo (tú)",
        "apuntarte a clases de guitarra (profesor/a, usted)", "alquilar bicicletas para un paseo (empleado/a, usted)",
        "hablar con tu amigo sobre un concierto (tú)", "inscribirte en un club de lectura (bibliotecario/a, usted)",
        "reservar una pista de tenis (recepcionista, usted)", "hablar con tu amigo sobre videojuegos (tú)",
        "visitar un museo y hablar con el guía (usted)", "planear un día en la playa con tu amiga (tú)",
        "comprar entradas para un partido de fútbol (taquillero/a, usted)", "hablar con tu amigo sobre una película que visteis (tú)",
        "perder tu móvil en el cine (empleado/a, usted)", "apuntarte a un curso de baile (monitor/a, usted)",
        "ir de camping con tu amigo (tú)", "visitar un parque de atracciones con tu primo (tú)",
        "hablar con tu amigo sobre un libro (tú)", "inscribirte en un taller de fotografía (monitor/a, usted)",
        "pedir información sobre excursiones en la oficina de turismo (usted)", "organizar una noche de juegos de mesa (tú)"],
    "Salud y deporte": [
        "ir al médico porque te duele la garganta (usted)", "comprar medicinas en la farmacia (farmacéutico/a, usted)",
        "apuntarte a un club de natación (recepcionista, usted)", "hablar con tu amigo sobre un partido (tú)",
        "tener un accidente esquiando, hablar con el médico de la estación (usted)", "pedir cita en el dentista por teléfono (recepcionista, usted)",
        "hablar con tu entrenador sobre una lesión (usted)", "hablar con tu amigo sobre comer sano (tú)",
        "ir a urgencias después de caerte de la bici (enfermero/a, usted)", "apuntarte a una carrera solidaria (organizador/a, usted)",
        "hablar con tu amigo sobre dormir bien antes de los exámenes (tú)", "alquilar material de deporte en la playa (empleado/a, usted)",
        "hablar con tu madre de intercambio porque te sientes mal (usted)", "inscribirte en un torneo de baloncesto (organizador/a, usted)",
        "hacer una clase de prueba de yoga (profesor/a, usted)", "hablar con tu amigo sobre el deporte en el instituto (tú)",
        "perder tu bolsa de deporte en el polideportivo (conserje, usted)", "ir a la piscina municipal por primera vez (socorrista, usted)",
        "planear una excursión en bici con tu amigo (tú)", "comprar zapatillas de deporte (dependiente/a, usted)"],
    "Comida y bebida": [
        "pedir la comida en un restaurante (camarero/a, usted)", "reservar mesa por teléfono (empleado/a, usted)",
        "comprar fruta en el mercado (vendedor/a, usted)", "preparar una cena con tu amigo español (tú)",
        "quejarte de un plato en un restaurante (camarero/a, usted)", "pedir en una cafetería con tu amigo (camarero/a, usted)",
        "organizar un picnic con tu amiga (tú)", "hablar con tu madre de intercambio sobre lo que comes (usted)",
        "hacer un curso de cocina española (cocinero/a, usted)", "pedir comida para llevar por teléfono (empleado/a, usted)",
        "comprar en una panadería (panadero/a, usted)", "hablar con tu amigo sobre la comida de tu país (tú)",
        "olvidar tu cartera en un restaurante y volver a buscarla (encargado/a, usted)", "pedir en una heladería (dependiente/a, usted)",
        "planear la comida de una fiesta de cumpleaños (tú)", "hablar con tu amigo vegetariano sobre dónde comer (tú)",
        "comprar en el supermercado para una barbacoa (tú, con tu amigo)", "hablar con un camarero sobre una alergia (usted)",
        "probar platos típicos en un festival de comida (vendedor/a, usted)", "hablar con tu abuela española sobre recetas (tú)"],
    "Ropa y compras": [
        "comprar una camiseta en una tienda de ropa (dependiente/a, usted)", "devolver unos pantalones que no te quedan bien (dependiente/a, usted)",
        "comprar un regalo para tu madre en unos grandes almacenes (dependiente/a, usted)", "cambiar dinero en un banco (empleado/a, usted)",
        "ir de compras con tu amiga al centro comercial (tú)", "comprar recuerdos en una tienda de regalos (dependiente/a, usted)",
        "perder una bolsa de compras y preguntar en información (empleado/a, usted)", "comprar zapatos (dependiente/a, usted)",
        "hablar con tu amigo sobre ropa para una boda familiar (tú)", "comprar un móvil nuevo (dependiente/a, usted)",
        "quejarte de un producto roto (encargado/a, usted)", "comprar ropa de segunda mano en un mercadillo (vendedor/a, usted)",
        "comprar el uniforme escolar (dependiente/a, usted)", "hablar con tu amigo sobre comprar por internet (tú)",
        "comprar un billete de lotería de Navidad para tu familia (vendedor/a, usted)", "comprar un libro en una librería (librero/a, usted)",
        "comprar ropa para una fiesta de disfraces (dependiente/a, usted)", "pedir en una farmacia crema para el sol (farmacéutico/a, usted)",
        "comprar flores para la madre de tu amigo (florista, usted)", "planear las compras de un viaje con tu amigo (tú)"],
    "Viajes y transporte": [
        "comprar un billete de tren en la estación (taquillero/a, usted)", "perder tu maleta en el aeropuerto (empleado/a, usted)",
        "denunciar el robo de tu cartera en la comisaría (policía, usted)", "coger un taxi al hotel (taxista, usted)",
        "alquilar un coche con tu familia (empleado/a, usted)", "facturar en el aeropuerto (empleado/a, usted)",
        "pedir información en la oficina de turismo (usted)", "perder el autobús y preguntar en la estación (empleado/a, usted)",
        "planear un viaje con tu amigo (tú)", "comprar un abono de transporte (empleado/a, usted)",
        "hablar con tu amigo sobre sus vacaciones (tú)", "perder tu pasaporte, hablar con la policía (usted)",
        "alquilar un barco en un lago (empleado/a, usted)", "reservar un viaje en una agencia de viajes (agente, usted)",
        "pedir direcciones a un señor en la calle (usted)", "tener un problema con el billete en el tren (revisor/a, usted, en el tren)",
        "llegar a un camping con tu familia (recepcionista, usted)", "hablar con tu amiga sobre ir al instituto en bici (tú)",
        "olvidar una bolsa en el autobús, llamar a objetos perdidos (empleado/a, usted)", "reservar una excursión en barco (empleado/a, usted)"],
    "Fiestas y celebraciones": [
        "organizar la fiesta de cumpleaños de tu amigo (tú)", "hablar con tu familia de intercambio sobre la Navidad (madre/padre, usted)",
        "comprar un regalo de cumpleaños (dependiente/a, usted)", "ir a las fiestas del pueblo con tu amigo (tú)",
        "reservar un local para una fiesta (encargado/a, usted)", "hablar con tu amiga sobre la Nochevieja (tú)",
        "pedir una tarta en una pastelería (pastelero/a, usted)", "invitar a tu profesor a la fiesta de fin de curso (usted)",
        "hablar con tu amigo sobre un festival de música (tú)", "preparar un disfraz para el carnaval (tú)",
        "hablar con la abuela de tu amigo sobre las fiestas de antes (usted)", "perder tu bolso en un festival (organizador/a, usted)",
        "organizar una fiesta sorpresa para tu profesora (compañero/a, tú)", "hablar con tu amigo sobre las fiestas de tu país (tú)",
        "comprar entradas para un concierto de Año Nuevo (taquillero/a, usted)", "ayudar a decorar la casa para una fiesta (madre/padre, usted)",
        "hablar con tu amigo sobre la boda de su hermana (tú)", "visitar un mercado de Navidad (vendedor/a, usted)",
        "contratar a un DJ para una fiesta (DJ, usted)", "hablar con tu amigo sobre una fiesta de despedida (tú)"],
    "Idiomas y cultura": [
        "inscribirte en un curso de español (secretario/a, usted)", "hablar con tu corresponsal sobre aprender idiomas (tú)",
        "visitar un museo de arte (guía, usted)", "hablar con tu profesor de español sobre un intercambio (usted)",
        "pedir información sobre un festival de cine (empleado/a, usted)", "hablar con un turista que no habla español (tú)",
        "comprar entradas para el teatro (taquillero/a, usted)", "hablar con tu amigo sobre música latinoamericana (tú)",
        "presentar tu país en una clase española (profesor/a, usted)", "visitar un castillo con tu familia de intercambio (guía, usted)",
        "hablar con tu amigo sobre las costumbres de su país (tú)", "pedir libros en español en una biblioteca (bibliotecario/a, usted)",
        "participar en una visita guiada por la ciudad (guía, usted)", "hablar con tu amigo sobre una película en español (tú)",
        "inscribirte en un club de conversación (monitor/a, usted)", "hablar con una señora mayor en el parque sobre tu país (usted)",
        "pedir información sobre un concurso de redacción (profesor/a, usted)", "hablar con tu amigo sobre viajar a México (tú)",
        "visitar una exposición de fotografía (guía, usted)", "hablar con tu amigo sobre la comida típica de varios países (tú)"],
    "Tecnología": [
        "comprar un ordenador portátil (dependiente/a, usted)", "llevar tu móvil roto a reparar (técnico/a, usted)",
        "hablar con tu amigo sobre las redes sociales (tú)", "pedir la contraseña del wifi en un hotel (recepcionista, usted)",
        "apuntarte a un curso de programación (profesor/a, usted)", "hablar con tu madre de intercambio sobre el uso del móvil (usted)",
        "perder tu tableta en un café (camarero/a, usted)", "hablar con tu amigo sobre videojuegos online (tú)",
        "comprar unos auriculares (dependiente/a, usted)", "hablar con tu profesor sobre usar el móvil en clase (usted)",
        "ayudar a tu abuelo con su móvil nuevo (tú)", "hacer un vídeo para un concurso con tu amigo (tú)",
        "llamar al servicio técnico porque no funciona internet (técnico/a, usted)", "hablar con tu amiga sobre comprar por internet (tú)",
        "usar el ordenador en una biblioteca (bibliotecario/a, usted)", "hablar con tu amigo sobre un problema en una red social (tú)",
        "visitar una feria de tecnología (expositor/a, usted)", "alquilar un patinete eléctrico (empleado/a, usted)",
        "hablar con tu amigo sobre la tecnología en el futuro (tú)", "contratar un móvil de prepago en España (dependiente/a, usted)"],
    "Medio ambiente y naturaleza": [
        "hacer voluntariado limpiando una playa (coordinador/a, usted)", "visitar un parque natural (guarda forestal, usted)",
        "hablar con tu amigo sobre el reciclaje en casa (tú)", "inscribirte en un grupo ecologista del instituto (profesor/a, usted)",
        "ser voluntario/a en un refugio de animales (director/a, usted)", "hablar con tu amigo sobre ir al instituto en bici (tú)",
        "pedir información sobre rutas de senderismo (oficina de turismo, usted)", "hablar con tu familia de intercambio sobre ahorrar energía (madre/padre, usted)",
        "acampar en la montaña con tu amigo (tú)", "plantar árboles en el parque (organizador/a, usted)",
        "hablar con tu amigo sobre el tiempo y el cambio climático (tú)", "visitar una granja ecológica (granjero/a, usted)",
        "hablar con tu amigo sobre una excursión al río (tú)", "comprar productos ecológicos en el mercado (vendedor/a, usted)",
        "participar en un concurso de fotografía de naturaleza (organizador/a, usted)", "hablar con tu amigo sobre el plástico (tú)",
        "visitar un acuario (guía, usted)", "perderte en una excursión y llamar a los guardas (guarda forestal, usted)",
        "hablar con tu amiga sobre un proyecto de huerto escolar (tú)", "observar aves con un guía en un lago (guía, usted)"],
}
for _t, _l in SITUATIONS.items():
    assert len(_l) == 20, (_t, len(_l))

CARD_RULES_V2 = CARD_RULES.replace("Write {n} new cards.", "Write {n} new cards, ONE for EACH situation listed below, in the same order.") \
    .replace("Vary the situations (with a friend, an exchange family, a shop, a hotel, a job interview, the doctor, a\nticket office, a teacher…) as fits the theme.", "") \
    .replace("REAL CARDS AND QUESTIONS ON THIS THEME:\n", """STRICT RULES (an examiner reviewed earlier cards and rejected these faults):
- Q1 and Q2 are about THE SITUATION (what you want, when, how many people, which one…), not name/age/nationality,
  unless the situation is a registration form.
- Every question can be answered from the situation and the candidate's own life. Never mention a person, place, event
  or thing the context did not set up. The examiner's role must match the context, and the examiner only asks things
  that role would really ask (a host does not ask what you ate at their own table).
- One register for the whole card: the one given in the situation. usted: staff, officials, police, doctors, employers,
  hosts' parents, older strangers, teachers in a formal setting. tú: friends, relatives, young people. Never mix, and
  never "ustedes".
- Natural, correct Spanish at IGCSE level only: no subjunctive in the examiner's questions, conditional sentences as
  "si + presente -> futuro" or "si + imperfecto de subjuntivo" only if really needed (prefer "¿Qué harías…?" alone),
  ¿Cuántas personas sois/son? (not "son en"), ¿Qué talla usa?/¿Qué número calza? only with simple wording ("¿Qué
  número de zapatos tiene?"), common vocabulary.
- Suitable for 15–16-year-olds: no alcohol, no weddings of their own, nothing adult.
- The candidate is a teenager from an English-speaking country visiting or living in a Spanish-speaking country; model
  answers stay consistent with that.
- "frame" is the frame the WHOLE answer needs; do not give a two-part question two different frames unless the label is
  the first part's. A future question must need a real future answer (not "¿Vas a venir?" -> "Sí").
- Model answers never echo the examiner's usted/tú verb: they answer in the first person (yo).
- "keywords": 8–15 SINGLE lowercase words specific to THIS question (the typical answers). Do NOT include general words
  (amigo, familia, divertido, gustar, ir, voy, ser, estar, tener, hacer, porque, muy, me, con, es).

SITUATIONS FOR THIS BATCH (one card each, in order):
{situations}

REAL CARDS AND QUESTIONS ON THIS THEME (for style and wording only):
""")
C2_PATH = os.path.join(ROOT, "data", "roleplay_cards.v2.json")


def job_cards_v2():
    cards = json.load(open(C2_PATH, encoding="utf-8")) if os.path.exists(C2_PATH) else []
    done_sit = {c.get("situation") for c in cards}
    for theme in THEMES:
        slug = re.sub(r"[^a-z]+", "-", theme.lower())[:20].strip("-")
        todo = [s for s in SITUATIONS[theme] if s not in done_sit]
        for tries in range(3):
            if not todo:
                break
            for i in range(0, len(todo), 10):
                batch = todo[i:i + 10]
                try:
                    out = claude(CARD_RULES_V2.format(theme=theme, n=len(batch),
                                                      situations="\n".join(f"{k + 1}. {s}" for k, s in enumerate(batch)))
                                 + real_material(theme))
                    ok = 0
                    for sit, c in zip(batch, out):
                        reg = "usted" if "usted" in sit else "tú"
                        if not valid_card(c) or c.get("register") != reg:
                            log.warning("%s: rejected card for '%s'", theme, sit)
                            continue
                        n = len([x for x in cards if x["theme"] == theme]) + 1
                        cards.append({"id": f"gen2-{slug}-{n}", "theme": theme, "situation": sit, "context": c["context"].strip(),
                                      "partner": c.get("partner", ""), "register": reg,
                                      "questions": [{"n": k + 1, "text": q["text"].strip(), "frame": q["frame"],
                                                     "model_answer": q["model_answer"].strip(),
                                                     "keywords": sorted({w for kw in q["keywords"] for w in str(kw).lower().split() if len(w) > 2})}
                                                    for k, q in enumerate(c["questions"])]})
                        ok += 1
                    log.info("v2 %s: %d valid of %d", theme, ok, len(batch))
                except LimitReached as e:
                    log.error("usage limit reached, stopping (rerun later to resume): %s", e)
                    json.dump(cards, open(C2_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                    return
                except Exception as e:
                    log.error("v2 %s batch failed: %s", theme, e)
                json.dump(cards, open(C2_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            done_sit = {c.get("situation") for c in cards}
            todo = [s for s in SITUATIONS[theme] if s not in done_sit]
    log.info("v2 cards: %d", len(cards))


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "cards2":
    job_cards_v2()
