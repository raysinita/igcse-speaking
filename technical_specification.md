# Technical specification: IGCSE Spanish 0530 Speaking examiner

## Architecture
- `app.py`: Flask on 127.0.0.1:5055. Run with `.venv/bin/python app.py`.
  - `/api/bank`: topics (119), role plays (153), themes (14).
  - `/api/session/new`: session id.
  - `/api/transcribe`: saves `data/recordings/<sid>/q{n}_{attempt}.webm`; runs mlx-whisper large-v3 with `language=es, condition_on_previous_text=False, temperature=0, compression_ratio_threshold=2.2, word_timestamps=True`. Returns transcript plus word timings.
    - Repetition-loop guard.
    - Hallucination filter: drops segments with `no_speech_prob>0.6 and avg_logprob<-1.0`, and segments matching `HALLUCINATION_RE` ("Gracias.", "Subtitulado por …", etc.).
  - `/api/score`: `examiner.mark_roleplay` / `examiner.mark_topic`. Saves `data/sessions/<sid>.json`.
  - `warm_up()` loads spaCy and LanguageTool at startup (about 20 s).
- `analysis.py`: deterministic language analysis, no LLM.
  - spaCy `es_core_news_md`: sentences, main verbs, tense/mood/person.
  - LanguageTool 6.8 (local Java server, Homebrew `openjdk`; PATH set in-process).
    - Skipped: categories TYPOS, TYPOGRAPHY, PUNCTUATION, CASING, STYLE, REDUNDANCY, MISC, COLLOQUIALISMS; rules incl. `Y_E_O_U`; LanguageTool flags on gustar-type verbs.
  - Conjugator: `preterite(lemma, person, number)`, `ir_a()`, `yo_from_tu_preterite()`.
  - `question_frames()`: keywords first, then spaCy verb morphology fallback. `[PAUSA]` splits parts.
  - Error rules, each with exact span and suggestion:
    - Tense vs time marker in the same sentence (major).
    - tú preterite echo → yo (major).
    - gustar agreement.
    - a la + hour.
    - hace lluvia/nieve.
    - ser/estar.
    - bueno/bien.
    - Reflexive routine verbs and llamarse.
  - `dedupe()` keeps one issue per span.
  - `structures()`, `content_lemmas()`.
  - `fluency(words)`: wpm, pauses ≥1 s, fillers, low-confidence words (<0.5).
- `examiner.py`: marks and feedback.
  - Role play, 0–2 per question. 2 needs all of: answered, question word answered (`rubric.cue_present`), time frame, right subject, both parts (if two-part), errors don't impede.
  - Topic, Communication /15 = 15 × (0.25 relevance + 0.25 development + 0.20 reasons + 0.15 time frame + 0.15 question word).
    - Capped at 12 if one or more alternatives were used, and at 9 if three or more.
  - Topic, Quality of Language /15 = 15 × (0.30 accuracy [errors per 100 words, major = 2] + 0.30 structures/8 + 0.20 vocabulary [distinct content lemmas] + 0.20 fluency). Capped at 3 if under 10 words.
  - Output: per-question issues, a corrected version, notes, strengths, fixes, and a next-band plan.
- `rubric.py`: earlier rule scorer. Still provides `cue_present` and `REASON_RE`.
  - The "qué" cue now needs 2 content words.
  - `REASON_RE` widened (me gustaría, lo mejor, prefiero…).
- `static/index.html`: results view rewritten.
  - Hero score cards and a fluency card.
  - Highlighted error spans (`mark.err`) with inline fix.
  - Numbered issue list, corrected version, check tags, next-band panel, collapsible transcript editor, Recalculate.
  - Word timings per attempt are joined end to end by `joinWords()`.
- `tests/test_analysis.py`: 48 checks (32 correct answers with no flags, 14 known errors caught, 2 frame misses). All pass.

## Environment
- `.venv` (Python 3.13): flask, mlx-whisper, spacy 3.8.21 + `es_core_news_md`, language_tool_python. LanguageTool 6.8 is downloaded to the language_tool_python cache.
- Homebrew `openjdk` 27 (keg-only), used only through PATH inside the app process.

## Decisions
- No LLM at marking time (user requirement).
- Whisper initial prompt: tested three variants. No consistent gain (it helped on one clip and hurt on another), so it was not adopted.
- LanguageTool is not trusted for gustar agreement: it gave a false positive across a sentence boundary.

## Testing done
- Regression suite: 48/48.
- API: synthetic TTS audio (macOS `say -v Monica`) through `/api/transcribe` (word timings returned) and `/api/score`.
- Headless Chrome (Playwright, `channel="chrome"`): both results views render with no JS errors. Recalculate picks up an edited transcript.
- Not tested: live microphone, TTS and VAD in a real browser session (Claude in Chrome extension not connected).

## Rounds 4–6: realistic sets, harsher marking, three council reviews (2026-12-19)

The sections above describe the first version. Where they conflict with this section, this section is current.

### Content (one-off, offline, Claude CLI `--model sonnet`; never used at marking time)
- `scripts/generate_content.py`:
  - Job A wrote `data/topic_extras.json`: model answer, keywords, intent group and theme for each of the 595 topic questions.
  - Job B wrote the first card set, now archived as `data/roleplay_cards.v1.json`.
  - Job C (`cards2`) writes `data/roleplay_cards.v2.json`, which becomes `roleplay_cards.json`. It produces 280 cards, 20 per theme. Each card has its own named situation from `SITUATIONS`, including police, lost property, pharmacy, taxi, airport, hire and bank. Stricter rules apply:
    - Q1 and Q2 are about the situation.
    - Every question is answerable from the card.
    - One register per card.
    - No subjunctive in the examiner's questions.
    - Content suits 15–16-year-olds.
    - Keywords are single, specific words.
    - The register is checked against the situation.
- Cost: about $14.77 for jobs A and B together; job C is in `data/generate.log`.
- `data/question_pool.json`: the real questions, rewritten to stand alone. One label fixed: "debería" is present, not conditional.

### Set building (`static/index.html`)
- `buildTopicSet()`:
  - Q1–Q2 are short present questions.
  - Q3–Q5 are a past question, a future or conditional question (skipped half the time when the theme has fewer than 3 of them), and an opinion question.
  - No two questions share an intent group or have word overlap of 0.6 or more.
  - Each set is anchored on one real source topic, taking at most 3 of its questions.
  - Simulation, 200 sets per theme: never short, always contains a past question, 103–199 distinct sets.
- `pickCard()` avoids the last 40 cards used (`localStorage.recentCards`).
- **Mock mode:**
  - A role-play card on the chosen theme.
  - `buildTopicSet(theme)` plus `buildTopicSet(theme2)`, with spoken section intros.
  - Items carry `section` (`rp` or `topic`) and `intro`.
  - `/api/score` with `mode: "mock"` returns `{roleplay, topic, total, max: 40}`.

### Marking (`analysis.py`, `examiner.py`)
- **New analysis rules:**
  - `verb_form_issues`: subject followed by an infinitive ("yo practicar", "mis amigos jugar"; a noun subject needs a determiner), and "yo" followed by a 3rd-person present or preterite verb.
  - `person_issues`: echoing the question's tú verb, or the examiner's usted verb when the card register is usted.
  - Determiner + noun agreement, with `GENDER_EXCEPTIONS`.
  - "fue muy bien", unless preceded by me/te/le/nos/les.
  - tener + años; "la gente son"; ser used for location.
- **English detection:** a word counts as English if it is in the `ENGLISH` list, or if LanguageTool's Spanish spell-checker marks it unknown and it appears in `/usr/share/dict/words`. Loanwords are excluded via `SPANISH_OVERLAP`. LanguageTool results are cached per text in `_LT_CACHE`.
- **Time-frame handling:**
  - A time marker only governs its own clause (`governs()`).
  - Imperfect and conditional forms are never flagged as a wrong person.
  - In "Cuando era pequeño…", the time clause does not count as the answer's frame.
  - Nosotros forms (-amos/-imos) count as both present and past.
  - A future question whose only signal is a time word ("future-soft") accepts the present.
- **LanguageTool suggestions:** applied only when they change a small word (article, determiner, preposition). Noun and verb rewrites are dropped.
- **Relevance (`examiner.relevant`):** an answer counts as relevant if any of these holds:
  - It shares a content lemma with the question.
  - It hits at least 2 keyword stems, or 1 hit when the answer has at most 6 content words. `stem()` takes the first 5 letters without accents; phrases are split into words; `GENERIC_STEMS` are removed.
  - `open_answer()` accepts it: a country or person via entities or capitalised names, a sport via vector similarity of 0.33 or more to "deporte", or a size.
  - The question word is satisfied and the answer is a fragment (2 content words or fewer) or has a keyword hit.
  - The question is "¿Qué … hacer?" and the answer contains any activity verb.
  - It answers a yes/no question with sí/no.
  - "porque" alone no longer counts. A place answer needs a place word or a place name.
- **Question-word checks:** "¿Cuántos…?" needs a real number, or un/una followed by the asked noun. Plural weekdays count as a time.
- **Role play:**
  - Basic errors cap the answer at 1.
  - An answer that is at least half English scores 0.
  - Reading the question on screen caps the answer at 1.
  - A wrong person is reported instead of a wrong time frame.
- **Topic conversation:**
  - Repeats: lemma Jaccard of 0.85 or more, or 0.6 or more when the answer also fails `relevant()`.
  - Off-topic or repeated answers cap Communication: 3 such answers cap it at 3, 2 at 6, 1 at 9.
  - Each question read on screen costs 1 Communication mark, at most 2.
  - QoL is capped at 6 when fewer than 3 structures are used, and at 5 when answers average under 5 words.
  - The QoL major-error cap ignores English, which has its own cap.
  - Reasons are counted only when followed by content ("porque sí" and "creo que no" don't count), at most 2 per answer.
- **Feedback text:**
  - The corrected line is shown only when the re-check is clean.
  - Fixes are de-duplicated.
  - The complex-structure tip names only the structures that are missing.

### Server (`app.py`)
- `answer_support(key)` returns keywords, the model answer and the register. It searches the live cards and the v1 cards, so old practices still work.
- Practices with fewer than 2 answers heard are not saved.
- Re-marking keeps the original date.
- The history skips unmarked entries.
- `/api/patterns` handles mock exams.
- Whisper output: a short leading question segment is dropped, because it is either an echo of the examiner or invented on silence.

### Front end
- **Exam:**
  - Retries use attempt numbers 10, 20, … so the original recording is never overwritten.
  - Only one retry can run at a time, with an "I've finished" button.
  - The dead-mic handler is `track.onended`.
  - A hidden tab pauses the countdowns.
  - Space never scrolls the page.
  - `stage()` writes only when the text changes.
  - The status line sits 44px below the ring.
- **Results:**
  - Score, distance to the next band, and change since the last practice.
  - Fix list with the next-band items merged in.
  - Marked script, with the examiner checks and extra notes in a `details` element.
  - Model answer behind "See a top-band answer", with "Hear it".
  - Recordings labelled.
  - Old practices are re-marked when opened.

### Tests
- `tests/test_analysis.py` 48/48.
- `tests/calibration.py`: 5 graded sets all in band, 0 adversarial failures, 25 role-play probes plus 1 usted probe.
- `tests/test_model_answers.py`: 1,995 model answers, 0 flags, 0 time-frame misses (before the v2 cards).
- End to end in headless Chrome with a fake microphone (`scratchpad/e2e2.py`): topic, role play and mock all complete with no console errors.
- Not tested: a real microphone and real speakers (echo).
