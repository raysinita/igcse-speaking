"""Calibration: five topic-conversation answer sets from poor to excellent, marked by examiner.py.
Run: .venv/bin/python tests/calibration.py   (expected bands are my judgement against the official descriptors)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import examiner  # noqa: E402

Q = ["¿Qué haces en tu tiempo libre?", "¿Qué hiciste el fin de semana pasado?",
     "¿Prefieres pasar tiempo solo o con amigos? [PAUSA] ¿Por qué?", "¿Qué vas a hacer el próximo verano?",
     "¿Crees que los jóvenes tienen suficiente tiempo libre?"]
# keyword lists like the prepared ones in data/topic_extras.json (used for the off-topic check)
KW = [["deporte", "fútbol", "jugar", "leer", "música", "amigos", "cine", "salir", "tenis", "videojuegos", "parque", "libre", "tiempo", "baloncesto", "nadar", "ver", "televisión"],
      ["fin", "semana", "sábado", "domingo", "fui", "cine", "amigos", "familia", "visité", "jugué", "salí", "película", "playa", "comí", "casa"],
      ["solo", "amigos", "prefiero", "divertido", "tranquilo", "estar", "compañía", "hablar", "salir", "aburrido", "juntos"],
      ["verano", "viajar", "vacaciones", "playa", "visitar", "ir", "familia", "trabajar", "España", "descansar", "campamento", "país"],
      ["jóvenes", "tiempo", "libre", "deberes", "estudiar", "colegio", "exámenes", "suficiente", "ocupado", "estrés", "descansar", "actividades"]]
SETS = [
 ("poor", "1–3", 40, ["Fútbol.", "Eh... cine.", "Amigos.", "España.", "No sé."]),
 ("weak", "4–6", 50, ["Juego fútbol.", "Voy al cine con mi hermana.", "Con amigos.", "Voy a España.", "No, mucho deberes."]),
 ("satisfactory", "7–9", 70, ["Juego al fútbol con mis amigos. Me gusta mucho.",
   "El fin de semana pasado fui al cine con mi hermana. La película fue buena.",
   "Prefiero estar con amigos porque es divertido.", "Voy a viajar a España con mi familia.",
   "No, porque tenemos muchos deberes."]),
 ("good", "10–12", 85, ["Normalmente juego al fútbol con mis amigos en el parque porque me encanta el deporte.",
   "El sábado pasado fui al cine con mi hermana y vimos una película de acción. Fue muy divertida.",
   "Prefiero estar con amigos porque es más divertido que estar solo y hablamos mucho.",
   "El próximo verano voy a viajar a España con mi familia y quiero visitar Madrid.",
   "Creo que no, porque tenemos demasiados deberes y no tenemos tiempo para descansar."]),
 ("very good", "13–15", 100, [
   "Normalmente juego al fútbol con mis amigos en el parque porque me encanta el deporte y además es bueno para la salud, aunque a veces prefiero leer en casa.",
   "El fin de semana pasado fui al cine con mi hermana y vimos una película de acción que era muy emocionante. Después cenamos en un restaurante italiano.",
   "Prefiero estar con amigos porque es más divertido que estar solo, pero creo que también es importante tener tiempo para uno mismo.",
   "El próximo verano voy a viajar a España con mi familia y me gustaría aprender a hacer surf porque nunca lo he probado.",
   "Creo que los jóvenes no tienen suficiente tiempo libre porque tenemos demasiados deberes. Si yo fuera profesor, daría menos deberes."]),
]

def words(text, wpm):
    return [{"word": "x", "start": i * 60 / wpm, "end": i * 60 / wpm + 0.3, "probability": 0.9} for i in range(len(text.split()))]

for name, expect, wpm, ans in SETS:
    items = [{"n": i + 1, "question": Q[i], "transcript": a, "words": words(a, wpm), "keywords": KW[i]} for i, a in enumerate(ans)]
    r = examiner.mark_topic(items)
    c, q = r["communication"], r["quality_of_language"]
    print(f"{name:13} expected {expect:6} | Comm {c['mark']:2} {c['band']:22} | QoL {q['mark']:2} {q['band']:22}")
    for cap in (c["details"]["cap"], q["details"]["cap"]):
        if cap:
            print(f"{'':15}{cap}")


# ---------------------------------------------------------------------------
# Adversarial sets: answers that look long but should NOT score well.
# ---------------------------------------------------------------------------
PARA = ("Me encanta mi ciudad porque es muy bonita y hay muchas cosas que hacer. El año pasado fui a la playa con mi familia "
        "y lo pasé genial. En el futuro me gustaría vivir en España porque creo que la cultura es fascinante.")
ADVERSARIAL = [
 ("pre-learnt x5", "Comm ≤ 6", lambda c, q: c <= 6, [PARA] * 5),
 ("off-topic", "Comm ≤ 6", lambda c, q: c <= 6, [
   "Mi casa tiene tres dormitorios y una cocina grande.", "Mi madre es profesora y mi padre es médico.",
   "Tengo un perro que se llama Max y es muy simpático.", "Mi color favorito es el azul porque es bonito.",
   "Mi asignatura favorita es la historia porque el profesor es divertido."]),
 ("English mixed", "QoL ≤ 9", lambda c, q: q <= 9, [
   "En mi free time juego football con mis friends porque es fun.", "El weekend pasado fui al cinema con my sister.",
   "Prefiero amigos porque es more fun que estar solo.", "Voy a ir a Spain con my family.", "No, porque tenemos mucho homework."]),
 ("padded", "Comm ≤ 9", lambda c, q: c <= 9, [
   "Juego al fútbol, fútbol, fútbol, fútbol, fútbol, fútbol, fútbol, fútbol con mis amigos amigos amigos amigos.",
   "Fui al cine. Fui al cine. Fui al cine. Fui al cine. Fui al cine. Fui al cine.",
   "Con amigos con amigos con amigos con amigos con amigos con amigos porque sí.",
   "Voy a España. Voy a España. Voy a España. Voy a España. Voy a España.",
   "No no no no no no no no no no no no porque deberes deberes deberes."]),
 ("error-heavy", "QoL ≤ 9", lambda c, q: q <= 9, [
   "Yo juega al fútbol con mi amigos y es muy divertido porque yo gusta los deportes.",
   "El fin de semana pasado yo va al cine con mi hermana y nosotros come pizza. La película es bonito.",
   "Prefiero los amigos porque ellos es simpáticos y la casa de mi amigo es grande y bonito.",
   "El próximo verano yo viajó a España con mi familia y nosotros visita Madrid.",
   "Creo que los jóvenes no tiene tiempo porque los profesores es muy estrictos."]),
]
print("\nAdversarial topic sets")
bad = 0
for name, expect, ok, ans in ADVERSARIAL:
    items = [{"n": i + 1, "question": Q[i], "transcript": a, "words": words(a, 90), "keywords": KW[i]} for i, a in enumerate(ans)]
    r = examiner.mark_topic(items)
    c, q = r["communication"]["mark"], r["quality_of_language"]["mark"]
    flag = "ok " if ok(c, q) else "BAD"
    bad += flag == "BAD"
    print(f"{flag} {name:15} want {expect:9} | Comm {c:2} | QoL {q:2}")

RP = [  # (question, answer, expected mark)
 ("¿A qué hora quieres ir al cine?", "A las siete.", 2),
 ("¿A qué hora quieres ir al cine?", "Quiero ir al cine con mi hermano.", 1),
 ("¿Cuántos años tienes?", "Quince.", 2),
 ("¿Prefieres hacer proyectos en grupo o solo?", "Vivo en una casa grande.", 0),
 ("¿Prefieres hacer proyectos en grupo o solo?", "Prefiero trabajar en grupo.", 2),
 ("¿Qué deporte practicas?", "Me gusta el color azul.", 0),
 ("¿Qué deporte practicas?", "Juego al baloncesto.", 2),
 ("¿Qué hiciste ayer?", "Ayer jugamos al fútbol en el parque.", 2),
 ("¿Qué hiciste ayer?", "Juego al fútbol.", 1),
 ("¿Con quién vas a ir?", "Voy a ir con mi amiga María.", 2),
 ("¿Dónde vives?", "Vivo en Londres.", 2),
 ("¿Cómo es tu casa?", "Mi casa es grande y bonito.", 2),     # minor adjective slip is allowed for 2
 ("¿Qué te gusta comer?", "Yo gusta la pizza.", 1),
 # second review (marking council)
 ("¿Con quién vas al cine?", "El sábado.", 0),
 ("¿Adónde fuiste de vacaciones?", "España.", 2),
 ("¿Practicas algún deporte?", "Practicas tenis.", 1),
 ("¿Dónde prefieres dormir? [PAUSA] ¿Por qué?", "Un hotel porque es cómodo.", 2),
 ("¿Qué hiciste? [PAUSA] ¿Cómo fue?", "Fui al cine.", 1),
 ("¿Dónde te gustaría vivir?", "Vivo en Londres.", 1),
 ("¿Qué hiciste ayer?", "Ayer usé mi ordenador y me relajé.", 2),
 ("¿Qué haces por la mañana?", "Me ducho y desayuno cereales.", 2),
 ("¿Qué hacías cuando eras pequeño?", "Cuando era pequeño juego al fútbol.", 1),
 ("¿Qué hiciste el fin de semana pasado?", "Juego al fútbol todos los días.", 1),
 ("¿Cómo es tu casa?", "Mi casa es bonito y los cuartos es grandes.", 1),
]
print("\nRole-play probes")
for qn, a, want in RP:
    kw = {"¿Prefieres hacer proyectos en grupo o solo?": ["grupo", "solo", "proyecto", "trabajar", "equipo", "compañeros", "juntos"],
          "¿Qué deporte practicas?": ["fútbol", "tenis", "baloncesto", "nadar", "natación", "correr", "deporte", "jugar"],
          "¿Con quién vas al cine?": ["amigos", "amiga", "familia", "hermano", "hermana", "madre", "padre", "solo", "sola", "primo"]}.get(qn)
    got = examiner.mark_roleplay([{"n": 1, "question": qn, "transcript": a, "keywords": kw}])["responses"][0]["mark"]
    flag = "ok " if got == want else "BAD"
    bad += flag == "BAD"
    print(f"{flag} want {want} got {got} | {qn} → {a}")
u = examiner.mark_roleplay([{"n": 1, "question": "¿Cuántos años tiene?", "transcript": "Tiene quince años.", "register": "usted"}])["responses"][0]["mark"]
flag = "ok " if u == 1 else "BAD"; bad += flag == "BAD"
print(f"{flag} want 1 got {u} | (usted card) ¿Cuántos años tiene? → Tiene quince años.")
print(f"\n{bad} adversarial check(s) failed")
