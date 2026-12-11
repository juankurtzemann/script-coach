# Script Coach: 8-slide deck skeleton

The finished deck is `docs/ScriptCoach_deck.pdf` (8 pages, 16:9). It is rendered from
`docs/deck/deck.html` with `docs/deck/build.sh`, using the app's brand (`docs/BRAND.md`): white,
lowercase, the yellow circle, red/amber/green for sounds only. The outline and speaker notes
(in Spanish) for each slide are below.

---

### 1. Title
**Script Coach: practice the exact words you're about to say.**
- Every sound checked, not just every word
- Runs on your laptop. Your voice never leaves it.
- Juan Kurtzemann · NY HACKS | TETR · 11 Dec 2026

*Visual:* the sentence from the demo with "think" in red and the /θ/ chip highlighted.
*Nota (es):* Arrancá con la frase del demo leída en voz alta, con tu acento, antes de decir el nombre.

---

### 2. Problem
**International students are judged by a handful of sounds.**
- 1,146,163 international students in the US in 2025/26 (IIE Open Doors, Nov 2026); they present in class and interview in English every week
- The giveaways are a few sounds: *th*, *v/b*, the "e" before *students*, *ship/sheep*
- Existing apps drill canned lessons, in the cloud, behind a subscription

*Visual:* 3 red chips: /θ/ → /t/, /v/ → /b/, +/e/ before "students".
*Nota (es):* Contá tu caso: argentino, en Tetr, casi todos tus compañeros son internacionales.

---

### 3. Solution
**Paste your script. Read it. Fix every red sound.**
- Your own text: class presentation, interview answer, pitch
- Phoneme-level feedback with a one-line tip per error
- Hear it right, hear your version, drill until it's green

*Visual:* screenshot of the result card (score ring + colored words).
*Nota (es):* La diferencia clave es «tu guion»: no practicás frases de la app, practicás lo que vas a decir mañana.

---

### 4. Live demo
**60 seconds, live.**
- Paste: "I think this app can help three thousand students speak with confidence."
- Read it → score 87 → "think": you said /t/, not /θ/ → hear it → try only "think" → nailed it → next word → your pattern
- (Backup: the 60 s video)

*Visual:* just the app on screen.
*Nota (es):* Seguí el paso a paso de PARA_JUAN.md. Si algo falla, poné el video sin pedir perdón.

---

### 5. How it works
**A phoneme model that doesn't auto-correct you.**
- Script → expected sounds (CMU Pronouncing Dictionary)
- Voice → wav2vec2 phoneme recognizer → what you actually said, with timestamps
- Align both → wrong / missing / extra sound, with native-speech leniency (schwa, flap, weak forms)
- Red vs amber learned from experts' 0-1-2 scale (wrong vs accented-but-clear)

*Visual:* the pipeline diagram from the README as 3 boxes and arrows.
*Nota (es):* Si preguntan por Whisper: Whisper corrige tus errores, nosotros necesitamos escucharlos tal cual.

---

### 6. Measured against human experts
**We catch 3 out of 4 mistakes that 5 experts flag.**
- speechocean762: 300 test sentences, ~6,000 sounds, each scored by 5 experts
- Recall 75% (86% when all 5 agree) · AUC 0.83 · red-flag precision 24% (4.8× chance)
- Everything tuned on the train split; test untouched

*Visual:* big "3 of 4" and a small table (numbers from README, block RESULTS).
*Nota (es):* Decí la precisión vos antes de que te la pregunten: «today it's strict and flags too much; that's our next fix».

---

### 7. Why us / differentiation
**Your script. Local. Free.**
- vs ELSA / BoldVoice: their lessons, cloud, subscription; BoldVoice stores voice samples to train its models
- Built by an international student, for international students
- "Accent fingerprint": the patterns behind your errors and who usually has them (BoldVoice guesses your accent; we tell you what to fix)

*Visual:* 3-column comparison table (Script Coach vs ELSA vs BoldVoice).
*Nota (es):* No hables mal de la competencia: «they're great for courses; we're for tomorrow's presentation».

---

### 8. Next steps / ask
**From hackathon to every international student office.**
- Fine-tune on expert-scored data to cut false alarms; word stress and rhythm
- Pilot with Tetr students: presentations and internship interviews
- Ask: 10 students to test it this week + intros to career centers

*Visual:* roadmap with 3 dots (now / 1 month / 3 months) + QR to the repo.
*Nota (es):* Cerrá con la frase del principio, ahora en verde.
