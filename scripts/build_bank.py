"""Build data/bank.json: grouped topic conversations + role plays from data/questions.json."""
import json, os, re
ROOT = os.path.expanduser("~/Downloads/personal/igcse-speaking")
src = json.load(open(os.path.join(ROOT, "data", "questions.json"), encoding="utf-8"))

TOPIC_GROUPS = [  # (group, keywords matched against lowercase topic name; first match wins)
    ("Familia y amigos", ["familia", "amigos", "relaciones", "personas importantes"]),
    ("Ropa y compras", ["ropa", "compras"]),
    ("Comida y bebida", ["comida", "comer"]),
    ("Salud y deporte", ["salud", "sana", "deporte"]),
    ("Tiempo libre y ocio", ["tiempo libre", "televisi", "cine", "música", "musica"]),
    ("Viajes y transporte", ["viaj", "transporte", "vacaciones"]),
    ("Personal e identidad", ["información personal", "informacion personal", "famosa"]),
    ("Estudios y colegio", ["instituto", "colegio", "estudios", "educaci", "exámenes", "examenes", "profesores", "fin de curso"]),
    ("Trabajo y futuro", ["trabajo", "profesiones", "futuro"]),
    ("Idiomas y cultura", ["idioma", "lengua", "cultura"]),
    ("Fiestas y celebraciones", ["cumplea", "fiesta", "celebra", "tradici", "festival", "eventos"]),
    ("Tecnología", ["tecnolog", "móvil", "movil", "teléfono", "telefono"]),
    ("Medio ambiente y naturaleza", ["medio ambiente", "clima", "tiempo", "natural", "animal"]),
    ("Casa y lugar donde vives", ["casa", "zona", "ciudad", "pueblo", "país", "pais", "región", "region", "vives", "lugar", "en casa", "vida en casa", "dormitorio"]),
]

def topic_group(name):
    low = name.lower()
    for g, kws in TOPIC_GROUPS:
        if any(k in low for k in kws):
            return g
    return "Otros temas"

ROLE_SETTINGS = [  # (setting label, keywords in partner text); checked in order
    ("En el trabajo o una entrevista", ["empleado", "empleada", "jefe", "jefa", "personal", "recepcionista", "estación", "estacion"]),
    ("En una tienda o un restaurante", ["dependiente", "dependienta", "vendedor", "vendedora", "camarero", "camarera"]),
    ("En el colegio", ["profesor", "profesora", "instituto"]),
    ("En el médico o la farmacia", ["médic", "medic", "doctor", "farmacéutic", "farmaceut", "veterinari"]),
    ("Con un amigo, familiar o compañero", ["amigo", "amiga", "primo", "prima", "hermano", "hermana", "tío", "tía", "compañer", "estudiante", "tu amigo"]),
    ("En casa de familia", ["padre", "madre"]),
    ("Con la policía o en un viaje", ["policía", "policia", "taxista", "chico", "chica"]),
    ("Con el entrenador", ["entrenador", "entrenadora"]),
]

def rp_setting(partner):
    low = (partner or "").lower()
    for label, kws in ROLE_SETTINGS:
        if any(k in low for k in kws):
            return label
    return "Otra situación"

bank = {"topics": [], "roleplays": []}
for sess, v in sorted(src.items()):
    for t in v["topics"]:
        bank["topics"].append({
            "id": f"{sess}-t{t['name'].lower().replace(' ', '-')[:40]}",
            "session": sess,
            "group": topic_group(t["name"]),
            "name": t["name"],
            "questions": t["questions"],
        })
    for r in v["roleplays"]:
        bank["roleplays"].append({
            "id": f"{sess}-rp{r['card']}",
            "session": sess,
            "card": r["card"],
            "setting": rp_setting(r["partner"]),
            "partner": r["partner"],
            "context": r["context"],
            "questions": r["questions"],
        })

json.dump(bank, open(os.path.join(ROOT, "data", "bank.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
from collections import Counter
print("topic sets:", len(bank["topics"]), Counter(t["group"] for t in bank["topics"]).most_common())
print("role plays:", len(bank["roleplays"]), Counter(r["setting"] for r in bank["roleplays"]).most_common())
