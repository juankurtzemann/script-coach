# Script Coach

**Practice the exact words you're about to say. Every sound checked. Runs on your laptop.**

**Live demo:** <https://script-coach-app.vercel.app> (a demo server for today; the product runs
on your laptop and your voice never leaves it) · **About:** <https://script-coach-app.vercel.app/about>

Paste your class presentation, your internship-interview answer or your pitch, read it out
loud, and Script Coach marks every mispronounced *sound* (phoneme), not just the word, on the
same 3-level scale pronunciation experts use: **red** = wrong sound, **amber** = accent but
understandable, **green** = clear. Then it drills each red word on its own, Duolingo style,
until it's green. At the end it names the pattern behind your errors ("'th' said as t/d") and
picks your next sentences from a catalog of 38, for exactly the sounds you missed.

![Script Coach: fixing one word, one sound at a time](docs/screenshot.jpg)

Built solo for **NY HACKS | TETR** (11 Dec 2026), theme: *make students' lives easier*.

---

## The problem

Millions of international students in US universities present in class and interview for
internships in English. What trips them up is usually a handful of specific sounds: the
*th* in "think", *v* vs *b*, the extra "e" a Spanish speaker puts before "students",
*ship* vs *sheep*.

Existing apps (ELSA Speak, BoldVoice) teach accent with **their** lessons and sentences,
process your voice **in the cloud**, and cost a **subscription**. The night before a
presentation you don't need a course. You need feedback on **your own script**.

## What it does

1. **Paste your script, or pick a situation.** Any English text works; unknown words (names,
   brands) get a guessed pronunciation. No script yet? Pick one of 7 student situations (class,
   interview, networking, office hours, group project, life in New York, pitch): 38 sentences.
2. **Read it out loud.** Tap the yellow circle (it moves with your voice), tap again when done.
3. **See your score** (0–100) and your sentence with the words to fix in red.
4. **Fix it word by word, Duolingo style.** A progress bar, one word per screen: the word, its
   sounds in IPA, what went wrong ("you said /t/, not /θ/") and a tip ("tongue between your
   teeth, blow air").
   - **hear it**: the word said right by a natural local voice (Kokoro-82M), at teaching pace
   - **yours**: your own audio for that word, cut by timestamps
   - **say it**: say just that word. A green bar ("nailed it", continue) or a red one
     ("almost", try again with one tap). You never re-read the whole sentence, so a new slip
     somewhere else can't block you. Skip appears after 3 tries.
5. **Your pattern and what to practice next.** Errors are grouped into known first-language
   transfer patterns, so you fix the pattern, not 20 separate words (we name patterns; we do
   not guess nationality). Then 3 catalog sentences that train exactly your weak sounds.

Keyboard: space starts and stops the mic, enter continues.

## Practice mode (word by word)

`/api/assess` returns `practice[]`: every red word in reading order, with the indices of the
sounds that failed (`focus`) and one ready-to-show line per problem. Each attempt goes to
`/api/practice` with just that word. Only the focus sounds decide the result, and the audio is
padded with 0.5 s of silence because a lone word gives the recognizer little context.

Checked with synthetic voices (Samantha, Daniel, Karen): the word said right passes 14 of 15
times. The typical mistake ("tink", "tree", "estudents") is blocked 10 of 12 times.

## Practice catalog, personalized

No script yet? `coach/phrases.json` has 38 short sentences (11 to 19 words, the length where the
model is reliable). They are grouped by student situation: class presentation, internship
interview, networking and career fair, office hours, group project, life in New York, and pitch.
The hard sounds each sentence trains (th, v, short i, r/l, final consonants, z, s + consonant,
sh/ch, j, h) are computed from the dictionary pronunciation, not tagged by hand, so a new
sentence needs no extra work.

After each read, `/api/assess` also returns `focus_sounds` (your weakest sounds: red sounds,
amber sounds and accent patterns) and `next`, 3 catalog sentences that train exactly those
sounds. Sentences from your chosen `situation` come first, and the sentence you just read is
never repeated. `GET /api/phrases?situation=daily&sounds=th,v` browses the catalog.

## Privacy

- Everything runs **locally**: the phoneme model, the dictionary and the web server.
- Audio is processed **in memory** and is **never stored or sent anywhere**. No account, no API key.
- Internet is needed only once, on first run: the phoneme model (~1.2 GB) and the natural
  voice (Kokoro-82M, ~340 MB, saved in `~/.cache/script-coach/kokoro`). After that it works offline.
- "Hear it said right" is generated on your laptop too (`GET /api/tts`); if the voice model is
  missing it falls back to the macOS voice, then to the browser's.

## Quick start

**macOS, one click:** double-click `start.command`. The first run installs everything
(2–3 min), then opens <http://localhost:8765>. Allow microphone access in the browser.

**Manual:**

```bash
uv venv --python 3.13 .venv            # or: python3 -m venv .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m uvicorn app.server:app --port 8765
```

Then open <http://localhost:8765> (Chrome recommended).

**Tests:**

```bash
.venv/bin/python -m pytest
```

## How it works

```
your script ──► CMUdict (+ g2p_en for unknown words) ──► expected phonemes (ARPAbet)
                                                              │
your voice ──► 16 kHz WAV (encoded in the browser)            │
            ──► wav2vec2 CTC phoneme recognizer               │
                 └─ greedy decoding ─► phonemes you said (IPA → ARPAbet) ──► Levenshtein alignment
                                                              │
                                    ok / wrong / missing / extra  + timestamps + confidence
                                                              │
                     leniency rules for normal native speech ─┤
                     accent pairs learned from experts (train) ┴─► green / amber / red per sound
```

- **Recognizer:** `mrrubino/wav2vec2-large-xlsr-53-l2-arctic-phoneme` (Apache-2.0), wav2vec2
  XLSR-53 fine-tuned on **L2-ARCTIC, i.e. non-native English speakers**, to transcribe the sounds
  people actually make. Its IPA output is mapped to ARPAbet to compare with CMUdict. About
  0.1 s per sentence on an M-series Mac CPU. A smaller native-speech alternative
  (`mostafaashahin/wav2vec2-base-timit-phoneme-arpa-39`, ARPAbet, with CTC forced alignment) is
  supported via `COACH_MODEL=…` and benchmarked below.
- **Alignment:** classic edit distance between expected and heard phonemes gives, per sound,
  "you said /t/ instead of /θ/", "the /k/ was missing" or "you added an extra /ɪ/".
- **Reference voice:** "hear it" uses Kokoro-82M (Apache-2.0), run locally with ONNX, about
  0.15 s per new word. On 10 hard words, our own detector scores it 93/100, against 80/100 for
  the macOS voice. It falls back to macOS `say`, then to the browser's voice.
- **Timestamps:** every heard phoneme keeps its time, so "Hear my version" plays your own
  audio for that word. (For the ARPAbet model a CTC Viterbi forced alignment does this.)
- **Don't punish native speech.** We accept normal reductions:
  - unstressed vowels reduced to schwa ("about", "students");
  - weak forms of function words ("can" → /kən/, "to" → /tə/);
  - syllabic n / l / m ("students" /ˈstudn̩ts/, "simple");
  - the American flap, T ≈ D ("better", "city");
  - the raised vowel before /ŋ/ ("think", "sing"); linking sounds ("simple_app",
    "students_speak"); the natural /t/ in "confidence" /-nts/;
  - word-final stops heard as another stop are amber, not red (they are often unreleased).
- **Red vs amber, learned from experts:** speechocean762 experts score each sound 2 (right),
  1 (accented) or 0 (wrong). On the **train** split we find which substitutions experts almost
  never call wrong (< 15% of the time, seen ≥ 5 times, e.g. /ð/→/d/, /z/→/s/) and show those in
  amber. Everything else is red. The flag threshold is tuned there too (F0.5). The **test**
  split is never used for tuning. Stored per model in `coach/calibration.json`.

## Measured against human experts

Benchmark: **speechocean762** (`mispeech/speechocean762`, Apache-2.0), 5,000 English
sentences read by 250 non-native speakers, where **every phoneme was scored 0–2 by 5 experts**.
We run the exact detector the app uses on a fixed random sample of the **test** split, using the
dataset's canonical phonemes, and compare our flags with the experts' verdict
("mispronounced" = mean expert score below 1).

<!-- RESULTS:START -->
| Metric (test split, 300 sentences, 5,974 phonemes, seed 762) | Script Coach |
|---|---|
| **Recall**: share of expert-flagged errors (mean score < 1) we mark red | **74.8%** |
| **Recall** on sounds **all 5 experts** scored 0 | **86.0%** |
| **Precision** of red flags (experts agree it's wrong) | **23.7%**, base rate 4.9% → **4.8× chance** |
| Red or amber vs. "at least one expert docked points" | precision 42.4% (base rate 19.1%), recall 60.7% |
| AUC, our score ranks wrong vs. right sounds | **0.83** |
| Pearson correlation with experts' sentence accuracy | **0.55** |
| Pearson correlation with experts' phoneme score | 0.38 |
| Speed | 300 sentences in 32 s on a laptop CPU (≈0.11 s each) |

Model: `mrrubino/wav2vec2-large-xlsr-53-l2-arctic-phoneme`. Full numbers: [`eval/results.json`](eval/results.json).
Threshold and accent pairs learned on 600 **train** sentences ([`eval/calibrate_log_l2.txt`](eval/calibrate_log_l2.txt)).

**Why this model.** Same pipeline, same test sentences, two recognizers:

| Recognizer | Recall | Recall (all 5 agree) | Red precision | Sentence r | Phoneme r |
|---|---|---|---|---|---|
| **L2-ARCTIC XLSR-53 (non-native speech), default** | **74.8%** | **86.0%** | **23.7%** | **0.55** | **0.38** |
| TIMIT wav2vec2-base (native speech) | 61.6% | 71.3% | 21.7% | 0.52 | 0.34 |

([`eval/results_wav2vec2-base-timit-phoneme-arpa-39.json`](eval/results_wav2vec2-base-timit-phoneme-arpa-39.json))
<!-- RESULTS:END -->

**Word level**, which is what the drill works on (`eval/word_level.py`, same 300 test
sentences, 1,994 words). A word counts as flagged when the app marks any of its sounds red.
- It flags **96.6%** of the words where all 5 experts scored a sound 0 (85 of 88).
- It flags **89.5%** of the words with any sound the experts call wrong (153 of 171).
- A generic native-speech model (TIMIT) gets 86.4% and 83.6% at a similar flag rate (30.6%).
- **The cost:** it flags about 1 word in 3 (30.2%), while only 8.6% of words are mispronounced.
  About 1 in 4 flagged words (25%, about 3× chance) has an expert-confirmed error.

Counting extra sounds too, as the drill does, it's 90.6% of words with an error, flagging 33%.
([`eval/word_level_results.json`](eval/word_level_results.json),
[`…_wav2vec2-base-timit-phoneme-arpa-39.json`](eval/word_level_results_wav2vec2-base-timit-phoneme-arpa-39.json))

We also tried detector variants, tuned on train and measured once on test
([`eval/experiments.py`](eval/experiments.py)). None beat the one the app uses, so the app is unchanged.

**Reproduce** (downloads the dataset, ~640 MB, the first time; about 30 s each on an M-series Mac):

```bash
.venv/bin/python -m eval.calibrate --n 600          # tune threshold + accent pairs on TRAIN
.venv/bin/python -m eval.eval_speechocean --n 300   # measure on TEST
```

## Honest limitations

- **Still too many red flags.** Recall is good; precision is about 1 in 4. Part of that is
  by design (we flag sounds experts call "accented"), part is recognizer noise. Next: fine-tune
  on speechocean762 train + L2-ARCTIC, per-phoneme thresholds.
- **Single words** give the recognizer little context. The drill pads them with silence and
  judges only the sound being practiced. The 14 of 15 figure comes from synthetic voices, not
  real students.
- **Benchmark bias.** speechocean762 speakers are mostly Mandarin L1, including children.
  We have not measured Spanish, Hindi or Portuguese speakers yet.
- **Accent fingerprint** uses textbook L1-transfer patterns; it is not a validated L1 classifier.
- **No prosody yet.** Word stress, rhythm and intonation are not scored.
- **Unknown words** use a neural guess (g2p_en) that can be wrong for names and brands.
- The reference voice is synthetic (Kokoro-82M, American English). It is clear, but it is one
  accent and one speaker.

## How it compares

| | Script Coach | ELSA Speak / BoldVoice |
|---|---|---|
| What you practice | **Your own script**, or 38 student situations picked for your weak sounds | Their lessons and sentences |
| Where your voice goes | **Stays on your laptop** | Cloud. BoldVoice's privacy policy says it stores voice samples and uses them to improve its ML models |
| Price | **Free, open source** | Subscription after a trial |
| Feedback | Per phoneme, with timestamps and drill | Per sound, plus courses and coaches |

Not affiliated with BoldVoice or ELSA.

## Project layout

```
coach/
  phonemes.py     text → words → ARPAbet (CMUdict + g2p_en), IPA and tips for all 39 sounds
  recognizer.py   wav2vec2 CTC: log-probs, greedy decoding, CTC Viterbi forced alignment
  align.py        Levenshtein alignment: ok / sub / del / ins
  scorer.py       leniency rules, red/amber/green, per-word report card
  patterns.py     accent fingerprint: errors → L1-transfer patterns
  phrases.json    practice catalog: 38 student sentences in 7 situations
  phrases.py      sound tags for each sentence + "practice next" for your weak sounds
  tts.py          natural local voice for "hear it": Kokoro-82M, falls back to macOS say
  audio.py        any recording → 16 kHz mono float32
  calibration.json  per model: threshold + accent pairs learned on the train split
app/
  server.py       FastAPI: /api/assess, /api/practice, /api/phrases, /api/tts, /api/benchmark, /api/health
  static/v2/      the app at "/": script → read → score → fix each word (progress bar) → done
  static/         first version of the screens (still at /static/index.html)
  static/brand/   brand v1: tokens and components (see docs/BRAND.md)
  static/articulation/  "how to say it": mouth and tongue diagram per sound (credits inside)
eval/
  calibrate.py          tune threshold + learn accent pairs on speechocean762 train
  eval_speechocean.py   precision / recall / AUC / correlation on test
  results.json          latest numbers (shown in the app)
tests/            unit tests (no model needed)
docs/             pitch material: deck (ScriptCoach_deck.pdf), demo guide, video script, brand
site/             public page (/about) and vercel.json for the hosted demo
start.command     one-click launcher (macOS)
```

## Credits and licenses

Script Coach's own code is MIT-licensed (see `LICENSE`). The models and data it uses keep
their own licenses:

- **speechocean762**: Zhang et al., 2021, Apache-2.0 (`mispeech/speechocean762` on Hugging Face).
  Used to measure and calibrate (the eval scripts download it). Two of its recordings are in
  `site/about/audio/` for the demo page, with credits in `site/about/audio/CREDITS.txt`.
- **CMU Pronouncing Dictionary**: BSD-style license, via the `cmudict` package.
- **g2p_en**: Apache-2.0.
- **Phoneme model** `mrrubino/wav2vec2-large-xlsr-53-l2-arctic-phoneme`: Apache-2.0. Built on
  wav2vec2 XLSR-53 (Meta AI), fine-tuned on L2-ARCTIC (Zhao et al., 2018).
- **Alternative model** `mostafaashahin/wav2vec2-base-timit-phoneme-arpa-39`: no license is
  declared on its Hugging Face page; research use only.
- **Voice** Kokoro-82M (hexgrad, Apache-2.0), run with `kokoro-onnx` (MIT). Its phonemizer
  dependencies (`phonemizer`, espeak-ng) are GPL-3.0; they are installed from PyPI, not included here.
- **Mouth and tongue diagrams:** Richard Wright and Daniel McCloy (University of Washington),
  phonetics-teaching-assets, public domain (CC0). See `app/static/articulation/CREDITS.md`.
- **Accent patterns:** after Swan & Smith, *Learner English* (2nd ed., 2001).
