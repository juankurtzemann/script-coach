# Credits · "How to say it" panel

- **Mouth and tongue diagrams** (`svg/`): Richard Wright and Daniel McCloy, University of Washington, [phonetics-teaching-assets](https://github.com/drammock/phonetics-teaching-assets), `midsaggital_articulations/`. Public domain (CC0). Cleaned (no scripts, event attributes or external links), cropped to the mouth and recolored by `build_assets.py`.
- **Tips, IPA and example words** (`map.json`): generated from `coach/phonemes.py` (`PHONEME_INFO`).

Use: `<link rel="stylesheet" href="/static/articulation/articulation.css">` + `<script src="/static/articulation/articulation.js"></script>`, then `ScriptCoachArticulation.open({ arpabet: "TH", word: "think" })` / `.close()`. Demo: `/static/articulation/demo.html`.
