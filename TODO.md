# IGCSE Spanish 0530 Speaking Helper — To-do

Scope (confirmed): topic conversation + role play modes. Local web app. Feedback via Claude Code CLI (`claude -p`), no API key.

- [x] 1. Tooling: check ffmpeg, install mlx-whisper + flask, confirm Whisper model cache
- [x] 2. Extract text from all PDFs (raw/cambridge + raw/papacambridge) into txt/
- [x] 3. Parse role-play cards (scenario + 5 questions + alternatives) from all sessions
- [x] 4. Parse topic conversations (topic name + 5 questions + alternatives) from all sessions
- [x] 5. Parse mark schemes (role play 0-2; topic Communication & Quality of Language bands) and examiner guidance
- [x] 6. Build data/questions.json; group topic-conversation questions by topic, group role plays by setting
- [x] 7. Build examiner feedback prompt (mark-scheme bands + examiner report points)
- [x] 8. Backend: Flask server — /api/questions, /api/transcribe (mlx-whisper), /api/feedback (claude -p), session log
- [x] 9. Frontend: pick mode + topic, TTS reads question in Spanish, record answer (MediaRecorder), show marks + feedback
- [x] 10. (transcription, role-play marking, topic marking tested; browser UI NOT visually tested: Chrome extension not connected) Test each endpoint end-to-end (synthetic audio, claude -p call, transcript sanity checks)
- [x] 11. Review pass: re-read code, check against the mark schemes, fix issues
- [x] 12. Final website: README with run instructions, `python3 app.py` opens localhost

Progress log below.

## Progress log
- Scope decision: pre-2021 sessions (2003–2020) use the OLD exam format (role play A/B, topic presentation, general conversation). Excluded: they do not match the current topic + role play format. Current format = 2021–2026 (17 sessions, 9 role-play cards and 7 topics each).
- Sources: PapaCambridge (robots.txt permits; only /pdfs/ path style disallowed on SaveMyExams; pastpapers.co disallows crawling and was NOT used for bulk downloads).
- Files: 82 rp/tn PDFs (2003–2026) in raw/papacambridge; 10 examiner reports (2021–2026) in raw/er; Cambridge official files in raw/cambridge.
- data/questions.json = parsed scripts (17 sessions). data/bank.json = grouped topics (14 themes, 119 topic sets) and role plays (153, by setting).
- data/mark_scheme.md = official mark bands. data/examiner_guidance.md = distilled examiner points. data/examiner_speaking_sections.txt = raw extracted report sections.
- Copyright note: these files are for personal study. The PapaCambridge reports carry a "licensed for hosting on papacambridge.com only" notice, so the tool runs locally and does not publish the papers.
- Built: app.py (Flask, 127.0.0.1:5055), static/index.html (UI), README.md, data/*.
- Tested: bank endpoint (119 topics, 153 role plays); Whisper transcription of synthetic Spanish audio; role-play marking (15 s) and topic marking (35 s) via `claude -p`; JS syntax check.
- Not tested: microphone recording and browser speech playback (needs a real browser session).

## Round 2 (requested)
- [x] R1. Read ALL 2021–2026 examiner reports (speaking sections), write data/rubric.md with exact, checkable criteria per band
- [x] R2. Tag every role-play question with a theme (14 themes) — one-off classification via claude CLI, verify by spot-check
- [x] R3. Rubric scorer in Python (no CLI at feedback time): role play 0–2 per response, topic Communication /15 and QoL /15, per-question notes
- [x] R4. Conversation engine: pick theme → mode (topic conversation / role play) → examiner asks 5 questions back to back, auto-advance, silence-based stop, exam rules for no answer (repeat, then alternative)
- [x] R5. Detailed end-of-session feedback (per question, bands, strengths, fixes, better Spanish answer, marks)
- [x] R6. New UI (topic/mode picker, conversation view, results view)
- [x] R7. (partly: scorer and transcription tested via API; browser flow NOT tested, Chrome extension not connected) Test: scorer on sample answers, transcription path, JS syntax; state what is untested
- R1 done: data/rubric.md (bands + proxies), read 2021–2026 speaking sections.
- R2 done: 765/765 role-play questions labelled with 14 themes (data/rp_topic_labels.json). Spot check: mostly right; some misfits (e.g. "¿Cómo vamos a ir?" labelled as party).
- R3 done: rubric.py (no CLI). Fixed: per-sentence time frame, accent false positives ("sé"), development thresholds, distinct-word vocabulary.
- R4–R6 done: new static/index.html (continuous exam with silence detection, repeat/alternative/extension rules), new results view with editable transcripts.
- Known limits: rule-based marks are estimates; Whisper mishears (e.g. "me gusta" -> "mi gusto").

## Round 3: high-quality feedback without any LLM (requested 2026-12-19)
- [x] F1. LanguageTool 6.8 (local, Java from Homebrew openjdk) + spaCy es_core_news_md in a project .venv
- [x] F2. analysis.py: per-verb time frame vs question, tú→yo echo, gustar agreement, ser/estar, a la/a las, hace lluvia, bueno/bien, reflexives, LanguageTool agreement; each issue has the exact span + suggestion
- [x] F3. Built-in conjugator for exact corrections (preterite, ir a + inf)
- [x] F4. Whisper word timestamps → wpm, pauses, fillers, low-confidence words
- [x] F5. examiner.py: role play 0–2 with checks, topic Communication/QoL with band caps for alternatives, next-band plan
- [x] F6. Results UI: highlighted errors in the transcript, fix list, corrected version, fluency card, next-band panel
- [x] F7. tests/test_analysis.py: 48/48 (32 correct answers no flags, 14 errors caught, 2 frame misses)
- [x] F8. Whisper silence hallucination filter ("Gracias.", "Subtitulado por…")
- [ ] F9. Live browser test with a real microphone (Chrome extension not connected; headless render check only)
- Finding: Whisper large-v3 sometimes normalises learner grammar ("me gusta" → "me gustan", "a la siete" → "a las 8"). Tried a verbatim-style initial prompt: helped on one clip, hurt on another; not adopted. Mitigation: edit transcript + Recalculate.

## Round 4–6: realistic sets, harsher marking, councils (2026-12-19)
- [x] Question clean-up (stand-alone wording), real-paper set shape, no exact past-paper repeats
- [x] Model answers + keywords for 595 topic questions (one-off CLI run)
- [x] Harsher marking: caps per band descriptors, repeat/off-topic detection, padding, English, reasons with content
- [x] Council 1 (marking + UX) → fixes; Council 2 (marking + UX/code) → fixes; Council 3 (content realism + product/features) → fixes
- [x] Role-play cards v2: 280 cards, one named situation each, real-paper scenario mix, stricter rules
- [x] Full mock exam (role play + two topics, /40)
- [x] Re-mark old practices with the current marker; test sessions moved to data/sessions_test_archive
- [ ] Real-microphone run by the user (echo from speakers, silence detection on real speech)
