# IGCSE Spanish 0530 · Speaking examiner

Local practice app for Cambridge IGCSE Spanish (0530) Paper 3 Speaking. The examiner speaks the questions, you answer out loud, and at the end you get marks and detailed feedback in the style of an IGCSE examiner. Everything runs on this Mac. Marking uses no AI model, no API key and no Claude CLI.

## Run it

```bash
cd ~/Downloads/personal/igcse-speaking
.venv/bin/python app.py
```

Then open http://127.0.0.1:5055 in Chrome and allow the microphone. Startup takes about 20 seconds while the Spanish grammar tools and Whisper load.

Requirements (already installed): the project virtualenv `.venv` (flask, mlx-whisper, spaCy with `es_core_news_md`, language_tool_python), Homebrew `openjdk` for LanguageTool (the app adds it to PATH itself), `ffmpeg`, and the cached Whisper large-v3 model.

## How a practice works

1. **Pick a topic** (one of 14 themes), then a part of the exam:
   - **Topic conversation:** five questions from the real 2021–2026 papers, out of 30. Each set is built like a real one: two short present-tense questions first, then a past, a future or conditional, and an opinion question. Up to three come from one real paper topic, so the questions build on each other, but a whole past-paper set is never repeated.
   - **Role play:** one situation card with five questions, out of 10. The 280 cards are new, written in the style of the real cards (one named situation each, including police, lost property, pharmacy, taxi, airport, hire and bank).
   - **Full mock exam:** the whole Paper 3. A role play, then a conversation on your topic and on one other topic. Fifteen questions, about 15 minutes, out of 40.
2. **Talk.** The examiner reads each question aloud, and the exam runs without stopping.
   - Your answer ends after a 4-second pause, or when you press "I've finished my answer" (or Space).
   - If you say nothing, the question is repeated. In a topic conversation, the official alternative question comes next.
   - A very short answer to a longer question (Q3–Q5) gets one "¿Puedes darme más detalles?", as the exam allows.
   - "Repite, por favor" repeats the question.
   - "Show the question" displays it on screen, but that costs marks, because the real exam is listening only.
3. **Feedback** comes after the last question:
   - The score, with how many marks you need for the next band, and the change since your last practice of the same kind.
   - What to fix first.
   - Your answers as a marked script, with wrong words crossed out in red pen and the fix written above.
   - A top-band answer you can read or listen to.
   - Your recording, with "Try this question again" and "Something misheard?" (edit the transcript, then recalculate).

Past practices are listed on the start page. Opening one marks it again with the current marker. "Keeps coming up" shows the weaknesses that recur across your last 10 practices.

## How marking works

`analysis.py` analyses each answer, and `examiner.py` turns the analysis into marks using the official band descriptors (`data/mark_scheme.md`, `data/rubric.md`) and rules taken from the examiner reports (`data/examiner_guidance.md`).

- **Grammar:**
  - spaCy checks tense, person, subject–verb agreement, adjective and article agreement, and gustar.
  - LanguageTool adds further checks.
  - Rules from the examiner reports cover:
    - verbs left in the infinitive ("yo practicar");
    - yo with a 3rd-person verb ("yo va");
    - a la/a las with an hour;
    - hace lluvia;
    - ser and estar, tener años, and "es bien" for "es bueno";
    - missing reflexive pronouns;
    - echoing the examiner's tú or usted verb.
- **English:** a word is flagged when LanguageTool's Spanish dictionary does not know it and the Mac's English dictionary does. Loanwords such as picnic and pizza are allowed. English is never credited.
- **Time frame:** the time frame the question asks for (present, past, imperfect, future, conditional) is compared with the verbs you used.
- **Answering the question:**
  - Each question word needs its kind of information: ¿cuándo? needs a time, ¿dónde? a place, ¿cuántos? a number, ¿con quién? a person.
  - Each question has a prepared keyword list, so an answer about something else is off topic.
  - A learnt paragraph repeated across questions is detected.
- **Exact corrections:** a built-in conjugator supplies the right form (voy → fui, jugaste → jugué, fui → voy a ir).
- **Fluency:** Whisper word timings give words per minute, pauses of 1 s or more, fillers (eh, em), and words the recogniser was unsure of.
- **Role play:** each answer gets 0–2 marks.
  - 2 = the information asked for, in the right time frame, as yourself, with no basic verb errors.
  - 1 = partly answered, wrong time frame, wrong person, basic errors, or the question read on screen.
  - 0 = no answer, mostly English, or an answer that ignores the question.
- **Topic conversation:**
  - Communication /15 covers relevance, development, reasons, time frame, the question word and the alternatives needed.
  - Quality of Language /15 covers accuracy, range of structures, vocabulary and fluency.
  - Caps follow the band descriptors. For example, two answers in the wrong time frame cap Communication at 9, and three off-topic or repeated answers cap it at 3.

### Tests

```bash
.venv/bin/python tests/test_analysis.py        # 48 checks: correct answers get no flags, known errors are caught
.venv/bin/python tests/calibration.py          # graded sets land in their bands; adversarial sets and 25 role-play probes
.venv/bin/python tests/test_model_answers.py   # every model answer (about 2,000) must get no flags
```

## Data (under `data/`)

- `question_pool.json`: the real 2021–2026 questions, cleaned so each makes sense on its own.
- `topic_extras.json`: a model answer, keywords and an intent label for each topic question.
- `roleplay_cards.json`: the 280 role-play cards in use. `roleplay_cards.v1.json` is the first generated set, kept so old practices can still be marked.
- `mark_scheme.md`, `rubric.md`, `examiner_guidance.md`: the official bands and the examiner-report rules.
- `recordings/`, `sessions/`: your recordings and marked practices. `sessions_test_archive/` holds automated test runs, kept out of your history.

`scripts/generate_content.py` was run once, offline, with the Claude CLI to write the model answers, keywords and role-play cards. It is never used while marking.

## Limits

- Marks are estimates from the transcript, not official results. Pronunciation is not judged.
- **Whisper sometimes corrects your mistakes** as it transcribes (it wrote "me gustan" for "me gusta"), and it can mishear words. If the transcript isn't what you said, use "Something misheard?" and recalculate.
- The 14 themes are my own grouping, not Cambridge categories. Personal e identidad has only 14 real questions, so its sets repeat more often than the others.
- The past papers and examiner reports are copyrighted (UCLES; PapaCambridge licensing notice). Keep this folder for personal study and do not publish it.
