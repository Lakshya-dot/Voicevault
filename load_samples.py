"""Load 3 ready-made demo meetings (no audio) so you can test the whole pipeline
before recording anything.   python load_samples.py"""
import json
import os

import db
from ingest import ingest

SAMPLES = [
    ("sample_transcripts/meeting1.json", "Mon 2 Nov - Sprint planning", "2026-11-02"),
    ("sample_transcripts/meeting2.json", "Wed 4 Nov - Check-in", "2026-11-04"),
    ("sample_transcripts/meeting3.json", "Fri 6 Nov - Decision meeting", "2026-11-06"),
]
DEFAULT_NAMES = {"1": "Ravi", "2": "Priya"}


def load_demo_meetings(with_bundled_notes=False, base_dir=None):
    """Load the 3 sample meetings and optionally attach pre-extracted demo notes."""
    root = base_dir or os.path.dirname(os.path.abspath(__file__))
    mids = []
    for rel_path, title, date in SAMPLES:
        path = os.path.join(root, rel_path)
        mid = ingest(path, title, date, None, DEFAULT_NAMES, True)
        mids.append((mid, title))

    if with_bundled_notes:
        notes_path = os.path.join(root, "sample_transcripts", "demo_notes.json")
        if os.path.exists(notes_path):
            with open(notes_path, encoding="utf-8") as f:
                notes_by_title = json.load(f)
            for mid, title in mids:
                segs = db.get_segments(mid)
                by_idx = {s["idx"]: s["id"] for s in segs}
                items = []
                for it in notes_by_title.get(title, []):
                    seg_ids = [by_idx[i] for i in it.get("seg_idxs", []) if i in by_idx]
                    items.append(
                        {
                            "kind": it["kind"],
                            "text": it["text"],
                            "owner": it.get("owner"),
                            "deadline": it.get("deadline"),
                            "segments": seg_ids,
                            "status": it.get("status", "open"),
                        }
                    )
                db.save_items(mid, items)
    return [mid for mid, _ in mids]


if __name__ == "__main__":
    load_demo_meetings(with_bundled_notes=False)
