# What this tool is and what changed (plain English)

This is a practice app for the IGCSE Spanish speaking exam. It runs on your Mac. You pick a topic and choose either a topic conversation or a role play. A voice asks you five real exam questions, one after another. You answer out loud, and at the end you get marks and feedback.

## Where the questions came from
I downloaded the official speaking papers and examiner reports for 2021–2026 from PapaCambridge and Cambridge's own website. I pulled out every topic-conversation question and role-play question, and sorted them into 14 topics such as "Food and drink" and "Travel and transport".

## What changed in this round: the feedback
You asked for high-quality feedback without using Claude or any other AI. The marking now uses ordinary language tools that run on your computer:

- **A Spanish grammar checker** (LanguageTool) finds agreement mistakes such as "mi hermana es alto".
- **A Spanish sentence analyser** (spaCy) works out which tense each verb is in. It checks whether you answered a past question in the past, and whether you said "you did" when you meant "I did".
- **Hand-written rules from the examiner reports** cover the mistakes examiners complain about every year: "a la siete" instead of "a las siete", "hace lluvia" instead of "llueve", "soy cansado" instead of "estoy cansado", and "me gusta las películas".
- **A verb conjugator** gives the exact correct form: "voy" becomes "fui", and "jugaste" becomes "jugué".
- **Timing from your recording** measures how fast you speak, how often you pause for a second or more, and how many "eh"/"em" fillers you use.

## What the results page shows
- Your marks, set out the way Cambridge sets them out. Role play is 2 marks per question. Topic conversation is Communication out of 15 and Quality of Language out of 15.
- Your own words, with the mistakes highlighted and the correct version next to each one.
- A fully corrected version of each answer.
- Ticks and crosses for each examiner check (right tense, answered the question word, gave a reason, and so on).
- Speaking speed, pauses and fillers.
- "How to reach the next band": specific steps, such as "add a past tense" or "give a reason in every answer".

## Things to know
- The marks are estimates, not official results, and pronunciation isn't judged.
- The speech-to-text tool sometimes corrects your grammar as it writes your words down. If the transcript isn't what you said, edit it and press Recalculate.
- I've tested the marking against 48 example answers, and all of them were marked correctly. I couldn't test the live microphone in your browser myself, so please do one practice run.

## Latest round (19 December): realistic sets, harsher marking, three rounds of review

**What you asked for:** questions that make sense and feel like a real exam (never an exact past paper), harsher marking, and review rounds that check features and improve the design.

**How I did it:**
- Three rounds of independent reviewers. One acted as an IGCSE examiner and checked the content against the real papers. Another tested the app and the marking like a demanding student or teacher. I fixed what they found after each round.
- Every real past-paper question now has a top-band model answer and a list of the words a relevant answer would use. These were written once, in advance; marking still uses no AI.
- All the role-play cards were rewritten as 280 new cards, 20 per topic. Each card is a different situation: at the doctor's, losing your passport, a job interview, buying a train ticket. The reviewer had found too many job interviews and no police, lost property or pharmacy scenes, so those are now included.
- Topic conversations are built like a real paper. Two short warm-up questions come first, then a past question, a future question and an opinion question. Each set is anchored on one real exam topic, so the questions follow on from each other.

**The marking is much stricter now:**
- Saying the same learnt paragraph for every question gets about 3/15 for Communication. Before, it got full marks.
- Basic verb errors are caught, such as "yo practicar", "yo va" or answering "tiene" instead of "tengo". In role play, they cost the mark.
- English words are caught even when nobody listed them in advance. The app checks whether a word is unknown in Spanish but is a real English word.
- An answer about the wrong thing scores 0 in role play and is capped in the conversation.
- Looking at the written question costs marks, because the real exam is listening only.

**What's new:**
- **Full mock exam:** a role play plus conversations on two topics, marked out of 40 like the real Paper 3.
- The results page is simpler. It shows your score, how many marks you need to reach the next band, and how you did compared with last time. Then come the fixes, and your answers as a marked script with red-pen corrections. A top-band answer is there to read or listen to.
- Opening an old practice marks it again with the current, stricter marker, so your scores can be compared.
- I moved my automated test runs out of your practice history, so they no longer appear there. They're kept in `data/sessions_test_archive`, not deleted.

**Things to know:**
- The marks are still estimates from the transcript, and pronunciation isn't judged.
- I tested everything with a simulated microphone in a hidden browser. A run with your real microphone and speakers is still the final check.
