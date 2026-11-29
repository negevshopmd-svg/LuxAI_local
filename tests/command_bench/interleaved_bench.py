"""A fair time + accuracy comparison of a few recognition setups (dev only, 0.4.4e).

``accuracy_bench.py`` runs one variant after the other, so a background job on the PC can make one look slower.
Here every phrase is recognised by ALL variants in turn (order rotated), so they share the same moments of load.
Results go through the listener's own guards (loops / outro inventions → nothing heard).

Usage: python tests/command_bench/interleaved_bench.py <bench folder> <model> <lang> <variant> [<variant>...]
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import accuracy_bench as ab  # noqa: E402


def main():
    folder, name, language, labels = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4:]
    ab.LANGUAGE = language
    items = json.loads((folder / ("held_out_v2.json" if language == "ru" else f"held_out_{language}.json"))
                       .read_text(encoding="utf-8"))
    items += [i for i in json.loads((folder / "commands.json").read_text(encoding="utf-8")) if i["language"] == language]
    from faster_whisper import WhisperModel
    from luxai.voice import VoiceListener
    from luxai.voice_rules import is_hallucinated_outro, is_repetitive_transcript
    model = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=6, num_workers=1)
    model.transcribe(np.zeros(16000, dtype=np.float32), language=language)
    options = ab.variants(language)
    texts = {label: [] for label in labels}
    times = {label: [] for label in labels}
    for index, item in enumerate(items):
        audio = VoiceListener._normalize_audio(np.load(folder / item["file"]))
        order = labels[index % len(labels):] + labels[:index % len(labels)]
        for label in order:
            started = time.perf_counter()
            segments, _ = model.transcribe(audio, **options[label])
            text = " ".join(s.text.strip() for s in segments).strip()
            times[label].append(time.perf_counter() - started)
            texts[label].append("" if is_repetitive_transcript(text) or is_hallucinated_outro(text) else text)
    report = {}
    for label in labels:
        row = ab.score(items, texts[label], times[label])
        row["mean_s"] = round(float(np.mean(times[label])), 3)
        report[label] = row
        print(name, language, label, {k: row[k] for k in ("wer", "verb", "pass_s", "mean_s")}, flush=True)
    (folder / f"interleaved_{name}_{language}.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                                               encoding="utf-8")


if __name__ == "__main__":
    main()
