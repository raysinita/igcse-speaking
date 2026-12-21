"""Regression checks for the deterministic marker.

Run:  .venv/bin/python tests/test_analysis.py
- GOOD: correct answers must get no flags and no time-frame miss (false-positive check).
- BAD:  answers with a known error must flag that exact span with the expected fix.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import analysis as A  # noqa: E402

GOOD = [
    ("¿Qué hiciste el fin de semana pasado?", "El sábado pasado fui al centro comercial con mis amigos y compré una camiseta azul."),
    ("¿Qué hiciste ayer?", "Ayer me levanté temprano, desayuné cereales y luego estudié para un examen."),
    ("¿Qué vas a hacer mañana?", "Mañana voy a visitar a mis abuelos porque es el cumpleaños de mi abuela."),
    ("¿Dónde vives?", "Vivo en una casa bastante grande cerca del centro de la ciudad."),
    ("¿Cómo es tu mejor amigo?", "Mi mejor amigo es alto y muy simpático, y siempre está contento."),
    ("¿Qué te gusta comer?", "Me gustan mucho las verduras pero no me gusta nada el pescado."),
    ("¿Qué tiempo hace en tu país?", "En verano hace mucho calor y en invierno llueve bastante."),
    ("¿A qué hora te levantas?", "Normalmente me levanto a las siete y me acuesto a las diez."),
    ("¿Qué hacías cuando eras pequeño?", "Cuando era pequeño jugaba en el parque todos los días con mi hermano."),
    ("¿Te gustaría trabajar en el extranjero?", "Sí, me gustaría trabajar en Francia porque quiero mejorar mi francés."),
    ("¿Practicarías un deporte nuevo?", "Practicaría la natación porque es un deporte muy sano."),
    ("¿Qué planes tienes para las vacaciones?", "Quiero ir a la playa y espero que haga buen tiempo."),
    ("¿Prefieres el campo o la ciudad?", "Prefiero la ciudad porque hay más cosas que hacer que en el campo."),
    ("¿Qué asignatura te gusta más?", "Mi asignatura favorita es la historia porque el profesor es muy bueno."),
    ("¿Has visitado otro país?", "Sí, he visitado España dos veces y me encantó la comida."),
    ("¿Qué hiciste durante las vacaciones pasadas?", "Fuimos a la montaña y hicimos senderismo. Lo pasamos muy bien."),
    ("¿Cómo vas al colegio?", "Voy al colegio en autobús porque está lejos de mi casa."),
    ("¿Qué haces para ayudar en casa?", "Pongo la mesa y a veces lavo los platos después de cenar."),
    ("¿Qué tipo de música te gusta?", "Me encanta la música pop, sobre todo las canciones de Shakira."),
    ("¿Qué vas a estudiar en el futuro?", "En el futuro voy a estudiar medicina porque quiero ser médica."),
    ("¿Por qué es importante el deporte?", "Creo que el deporte es importante para la salud y para conocer a gente nueva."),
    ("¿Qué comiste en la fiesta?", "Comí pizza y bebí limonada, y después bailamos toda la noche."),
    ("¿Con quién fuiste?", "Fui con mi prima."),
    ("¿Cuánto cuesta la entrada?", "Cuesta diez euros."),
    ("¿Qué día prefieres?", "Prefiero el viernes."),
    ("¿Estás cansado hoy?", "Sí, estoy un poco cansada porque anoche me acosté tarde."),
    ("¿Cómo es tu ciudad?", "Mi ciudad es antigua y tiene muchos edificios bonitos."),
    ("¿Qué harás el año que viene?", "El año que viene iré a un colegio nuevo y estudiaré ciencias."),
    ("¿Qué hiciste la última vez que fuiste al cine?", "Vi una película de miedo y comí palomitas con mis amigas."),
    ("¿Qué tal fue el concierto?", "Fue muy bueno y la música era fantástica."),
    ("¿Qué te gusta hacer?", "Las películas de acción me gustan mucho."),
    ("¿Qué viste?", "Vi una película de acción. Las películas de acción me gustan mucho porque son emocionantes."),
]

# (question, answer, flagged text, expected suggestion)  suggestion None = just must be flagged
BAD = [
    ("¿Qué hiciste el año pasado?", "Voy con mi hermana el año pasado.", "Voy", "fui"),
    ("¿Qué hiciste ayer?", "Ayer jugaste al fútbol.", "jugaste", "jugué"),
    ("¿Qué hiciste ayer?", "Ayer hiciste los deberes.", "hiciste", "hice"),
    ("¿Qué te gusta?", "Las películas de acción me gusta mucho.", "gusta", "gustan"),
    ("¿Qué te gusta?", "Me gustan jugar al fútbol.", "gustan", "gusta"),
    ("¿A qué hora empieza?", "Empieza a la siete.", "a la siete", "a las siete"),
    ("¿Qué tiempo hace?", "En invierno hace lluvia.", "hace lluvia", "llueve"),
    ("¿Cómo estás?", "Soy muy cansado.", "Soy muy cansado", "estoy muy cansado"),
    ("¿Cómo es tu hermano?", "Mi hermano está alto.", "está alto", "es alto"),
    ("¿A qué hora te levantas?", "Levanto a las siete.", "Levanto", "me levanto"),
    ("¿Cómo te llamas?", "Llamo Ana.", "Llamo", "me llamo"),
    ("¿Cómo es tu hermana?", "Mi hermana es muy alto.", "alto", "alta"),
    ("¿Qué hiciste ayer?", "Ayer yo fue al cine con mis amigo.", "fue", "fui"),
    ("¿Qué vas a hacer mañana?", "Mañana fui a la playa.", "fui", "voy a ir"),
]

FRAME_MISS = [  # (question, answer, missing frame)
    ("¿Qué planes tienes para las vacaciones?", "Fui a la playa con mis padres.", "future"),
    ("¿Qué hiciste el fin de semana?", "Juego al fútbol con mis amigos.", "past"),
]


def main():
    fails = 0
    for q, a in GOOD:
        r = A.analyse_answer(q, a)
        if r["issues"] or not r["frame_ok"]:
            fails += 1
            print("FALSE FLAG:", a, [(i["text"], i["suggestion"], i["source"]) for i in r["issues"]],
                  "" if r["frame_ok"] else f"frame-miss {r['missing_frames']}")
    for q, a, span, fix in BAD:
        r = A.analyse_answer(q, a)
        hit = [i for i in r["issues"] if i["text"].lower() == span.lower()]
        if not hit or (fix and (hit[0]["suggestion"] or "").lower() != fix.lower()):
            fails += 1
            print("MISSED:", a, "expected", span, "->", fix, "got", [(i["text"], i["suggestion"]) for i in r["issues"]])
    for q, a, frame in FRAME_MISS:
        r = A.analyse_answer(q, a)
        if frame not in r["missing_frames"]:
            fails += 1
            print("FRAME NOT CAUGHT:", q, a, r["missing_frames"], r["a_frames"])
    total = len(GOOD) + len(BAD) + len(FRAME_MISS)
    print(f"{total - fails}/{total} checks passed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
