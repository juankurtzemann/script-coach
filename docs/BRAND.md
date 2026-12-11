# script coach · brand v1

A calm voice coach for the words you're about to say. Inspired by Calmi: white, airy, lowercase, one warm circle.

- **Visual board:** `/static/brand/index.html` (run the app, open it in the browser)
- **Code:** `app/static/brand/brand.css`. Tokens are `--sc-*`, components are `.sc-*`, so it collides with nothing.
- **Mark / favicon:** `app/static/brand/mark.svg`

```html
<link rel="stylesheet" href="/static/brand/brand.css">
<link rel="icon" href="/static/brand/mark.svg">
<body class="sc-body">
```

## 3 principles

1. **White first.** About 90% of every screen is white paper, 8% ink and soft gray, 2% yellow.
2. **One thing per screen.** Each screen has 3 layers at most: a status label, one big thing (a heading, the script, the orb, a word or the score) and one action.
3. **Yellow is your voice.** The orb is both the logo and the interface. Yellow only ever means "your voice" or "the next step".

## Color

| Token | Hex | Use |
|---|---|---|
| `--sc-paper` | `#ffffff` | Background, always. No dark mode in v1. |
| `--sc-ink` | `#12131f` | Text, icons, the "recording" state (button turns ink). |
| `--sc-ink-2` | `#3d4150` | Secondary text. |
| `--sc-muted` | `#6f7480` | Labels and hints (4.6:1 contrast on white). |
| `--sc-faint` | `#a3a7b0` | Placeholders and disabled states only. |
| `--sc-soft` / `--sc-soft-2` | `#f4f4f3` / `#ebebe9` | Inputs, chips, cards, round buttons / their hover. |
| `--sc-sun` | `#ffcc00` | The one main button per screen. |
| `--sc-sun-deep` | `#ffb800` | Hover and press. |
| `--sc-orb` | `#ffe680 → #ffcc00 → #ffb800` | The orb and the score circle. |
| `--sc-fix` on `--sc-fix-bg` | `#d93036` on `#ffecec` | A sound to fix (wrong, missing or unclear). |
| `--sc-polish` on `--sc-polish-bg` | `#b45f00` on `#fff3d6` | An accent that is still understandable. |
| `--sc-clear` on `--sc-clear-bg` | `#0b7a3c` on `#e6f7ed` | A word fixed in a drill, or a score of 92 or more. |

Rules:
- Red, amber and green describe **sounds only**. Never use them for buttons, errors or decoration. An app error is an ink toast.
- In the user's sentence, **fine words stay plain ink**. Only words with something to do get a tinted pill. Don't paint every word green.
- At most **2 yellow things** per screen: the orb or the score, plus the main button.
- No gray shadows and no borders on cards. Depth comes from soft fills and the yellow glow under yellow elements.

## Type

**DM Sans** (Google Fonts, falls back to the system font offline) for everything. **DM Mono** for sounds (IPA) only.

| Role | Size / weight | Class |
|---|---|---|
| Hero (one word or number) | 64–112 / 700, −0.055em | `.sc-hero` |
| H1 (question) | 40–64 / 700, −0.045em | `.sc-h1` |
| The user's script | 24–32 / 600, −0.025em | `.sc-read` |
| H2 (verdict) | 30 / 700 | `.sc-h2` |
| Lead (what happened) | 22 / 600 | `.sc-lead` |
| Body / buttons | 17 / 500–700 | `.sc-btn` |
| Hint | 15 / 500, muted | `.sc-hint` |
| Status label | 13 / 600, muted | `.sc-status` |
| IPA | DM Mono 22 | `.sc-ph`, `.sc-ipa` |

## Space and shape

- 4-pt grid: 4 · 8 · 12 · 16 · 24 · 32 · 48 · 64 · 96 (`--sc-s1` to `--sc-s9`).
- 48 or more between groups, 24 inside a group.
- Text is never wider than 640 px (`--sc-measure`), and a screen is never wider than 760 px (`--sc-page`).
- Content sits in the vertical center of the screen (`.sc-screen`).
- Radius: 12 for sound chips, 20 for cards, 28 for inputs and frames, pill for every button, circle for the orb and round controls.

## The orb (`.sc-orb`)

| State | Class | Behavior |
|---|---|---|
| Idle, "your turn" | none | Breathes slowly (5.5 s). |
| Listening | `.is-live` | Morphs and scales with the mic. Set `--lvl` (0–1) from the analyser RMS every frame. |
| Checking | `.is-thinking` | Morphs fast and spins. |
| All clear | `.is-clear` | Turns green. |

The score uses the same circle at 132 px with the number inside (`.sc-score`, plus `.is-clear` at 92 or more).

## Components

- `.sc-btn`: the yellow pill, one per screen. `.sc-btn.sc-ghost`: the gray one next to it, at most one.
- `.sc-pill`: small header pill (e.g. the lock icon with "on-device", which opens the privacy and accuracy sheet).
- `.sc-chip` / `.is-on`: preset pickers (pitch · interview · class).
- `.sc-ctl` (56 px, gray) and `.sc-ctl.sc-main` (72 px, yellow): round controls in a row of 3 (hear it · record or try it · yours), each with a 12 px label underneath (`.sc-ctl-label`). While recording, the main one becomes ink with a pulse (`.is-on`) and its icon changes to a stop square.
- `.sc-field`: soft rounded box around the textarea. It turns white with an ink ring on focus.
- `.sc-word.is-fix / .is-polish / .is-clear`: words inside the sentence.
- `.sc-ph.is-fix / .is-polish / .is-clear`: one sound chip.
- `.sc-dot`: one dot per drill try (red, then green).
- `.sc-sheet` inside `.sc-scrim`: anything that needs more than one line (privacy, accuracy numbers).
- `.sc-toast`: an ink pill at the bottom for errors ("allow the microphone to practice").
- Icons: line SVGs, 1.9 stroke, round caps. **No emojis.**

## Motion

Ease `cubic-bezier(.2,.8,.2,1)`. Durations: 150 ms for a press, 250 ms for hover and fade, 550 ms for a screen entering (`.sc-enter`, which rises 14 px). Everything stops under `prefers-reduced-motion`.

## Voice (anti AI-slop)

- **lowercase** for all UI copy. The user's own script keeps its case.
- **8 words max** per line of UI copy, and one hint per screen at most.
- **No emojis, no "!".** Calm beats excited.
- **Digits:** "2 words to fix", "3 of 4 mistakes caught".
- **No AI words:** ai-powered, cutting-edge, seamless, unlock, elevate, journey, empower.
- **Jargon hides:** IPA and "phoneme" appear only on the fix-a-word screen.
- Say what happened, then what to do: "you said /t/, not /θ/", then "tongue between your teeth, then blow air."

| Say | Not |
|---|---|
| your turn | Click the button below to start recording your voice! 🎙️ |
| listening… / checking each sound | Our AI is analyzing your pronunciation… |
| you said /t/, not /θ/ | Our AI detected a mispronunciation of the phoneme /θ/. |
| nailed it | ✅ Amazing job! You've successfully mastered this word! |
| 2 words to fix | Great effort! Here are some areas for improvement. |
| stays on your laptop | 🔒 Enterprise-grade privacy. Your voice never leaves your device. |
| 3 of 4 real mistakes caught | Cutting-edge, AI-powered accuracy you can trust. |

## Screen recipe

```
status label        step 2 of 3 · your turn       (.sc-status)
one big thing       the script + the orb          (.sc-read / .sc-orb / .sc-hero / .sc-h1)
one action          [ edit ] ( mic ) [ hear it ]  (.sc-ctl row or one .sc-btn)
```

If it doesn't fit this recipe, split it into 2 screens or move it into a sheet.
