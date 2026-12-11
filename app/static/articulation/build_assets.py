"""Rebuild svg/ and map.json for the "How to say it" panel.

    .venv/bin/python app/static/articulation/build_assets.py /path/to/phonetics-teaching-assets

Diagrams: Wright & McCloy, phonetics-teaching-assets (CC0), midsaggital_articulations/.
Tips, IPA and example words come from coach/phonemes.py (PHONEME_INFO), not rewritten here.
Every SVG is cleaned: no <script>/<foreignObject>/<metadata>, no on* attributes,
no links except same-file "#id" references.
"""
from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]  # pronunciacion/
sys.path.insert(0, str(ROOT))
from coach.phonemes import PHONEME_INFO  # noqa: E402

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)

# output name -> source file (relative to midsaggital_articulations/)
SOURCES = {
    "th": "consonants/svg/θ.svg", "dh": "consonants/svg/eth.svg",
    "f": "consonants/svg/f.svg", "v": "consonants/svg/v.svg",
    "p": "consonants/svg/p.svg", "b": "consonants/svg/b.svg", "m": "consonants/svg/m.svg",
    "t": "consonants/svg/t.svg", "d": "consonants/svg/d.svg", "n": "consonants/svg/n.svg",
    "k": "consonants/svg/k.svg", "g": "consonants/svg/g.svg", "ng": "consonants/svg/ŋ.svg",
    "s": "consonants/svg/s_laminal.svg", "z": "consonants/svg/z_laminal.svg",
    "sh": "consonants/svg/ʃ_laminal.svg", "zh": "consonants/svg/ʒ_apical.svg",
    "r": "consonants/svg/r_retroflex.svg",
    "iy": "vowels/svg/i.svg", "ih": "vowels/svg/ɪ.svg", "eh": "vowels/svg/ɛ.svg",
    "ae": "vowels/svg/æ.svg", "aa": "vowels/svg/a.svg", "uw": "vowels/svg/u.svg",
    "uh": "vowels/svg/ʊ.svg",
}
# ARPAbet -> frames [(svg name, label)]. Missing = text only (L, W, Y, HH, AH, AO, OW, OY).
FRAMES = {
    "TH": ["th"], "DH": ["dh"], "F": ["f"], "V": ["v"], "P": ["p"], "B": ["b"], "M": ["m"],
    "T": ["t"], "D": ["d"], "N": ["n"], "K": ["k"], "G": ["g"], "NG": ["ng"],
    "S": ["s"], "Z": ["z"], "SH": ["sh"], "ZH": ["zh"], "R": ["r"], "ER": ["r"],
    "IY": ["iy"], "IH": ["ih"], "EH": ["eh"], "AE": ["ae"], "AA": ["aa"], "UW": ["uw"], "UH": ["uh"],
    "CH": ["t", "sh"], "JH": ["d", "zh"],
    "AY": ["aa", "ih"], "EY": ["eh", "ih"], "AW": ["aa", "uh"],
}
LABEL = {"t": "t", "d": "d", "sh": "ʃ", "zh": "ʒ", "aa": "ɑ", "ih": "ɪ", "eh": "ɛ", "uh": "ʊ"}
CROP = "64 76 110 138"
DROP = {"script", "foreignObject", "metadata", "iframe", "object", "embed", "a"}


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def clean(src: Path) -> bytes:
    tree = ET.parse(src)
    root = tree.getroot()
    for parent in list(root.iter()):
        for child in list(parent):
            if not isinstance(child.tag, str) or local(child.tag) in DROP:
                parent.remove(child)
    for el in root.iter():
        for attr in list(el.attrib):
            name = local(attr)
            ns = attr[1:].split("}")[0] if attr.startswith("{") else ""
            val = el.attrib[attr]
            if ns not in ("", XLINK_NS):  # inkscape/sodipodi/rdf extras
                del el.attrib[attr]
            elif name.lower().startswith("on"):
                del el.attrib[attr]
            elif name == "href" and not val.startswith("#"):
                del el.attrib[attr]
            elif re.search(r"url\(\s*['\"]?(?!#)", val):  # external url() in style
                del el.attrib[attr]
    for a in ("width", "height"):  # scale with CSS
        root.attrib.pop(a, None)
    root.set("viewBox", CROP)  # mouth + tongue only (all files share one 173x245 frame)
    out = ET.tostring(root, encoding="utf-8")
    # calmer, higher-contrast lines in the app's palette
    out = out.replace(b"stroke:#666666", b"stroke:#3d4150").replace(b"fill:#e6e6e6", b"fill:#efefed")
    out = re.sub(rb"stroke-width:0\.3527[0-9]*", b"stroke-width:1.1", out)
    out = out.replace(b"stroke:#3d4150", b"stroke:#12131f")
    # same path ids in every file: path9 head, path13 palate + upper teeth/lip, path15 tongue + jaw
    for pid, fill in ((b"path9", b"#f4f4f3"), (b"path13", b"#dfe2ea"), (b"path15", b"#f59ea5")):
        out = re.sub(rb'(<path id="' + pid + rb'"[^>]*?style=")fill:#efefed', rb"\1fill:" + fill, out)
    assert b"<script" not in out and b"javascript:" not in out.lower()
    return out


def main(repo: Path) -> None:
    base = repo / "midsaggital_articulations"
    out_dir = HERE / "svg"
    out_dir.mkdir(exist_ok=True)
    for name, rel in SOURCES.items():
        (out_dir / f"{name}.svg").write_bytes(clean(base / rel))
    sounds = {}
    for arpa, (ipa, example, tip) in PHONEME_INFO.items():
        frames = FRAMES.get(arpa, [])
        sounds[arpa] = {
            "ipa": ipa, "example": example, "tip": tip,
            "frames": [{"svg": f"svg/{f}.svg", "label": LABEL.get(f, ipa)} for f in frames],
        }
    (HERE / "map.json").write_text(json.dumps(sounds, ensure_ascii=False, indent=1) + "\n")
    print(f"{len(SOURCES)} svg, {len(sounds)} sounds")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
