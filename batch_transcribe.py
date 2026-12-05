"""
Transcribe a meeting recording with Gnani Batch STT (timestamped segments).

Usage:
    python batch_transcribe.py meeting1.m4a
    python batch_transcribe.py meeting1.m4a --bias MongoDB,PostgreSQL,Priya,Ravi,Arun
    python batch_transcribe.py meeting1.m4a --lang en-IN --speakers 2 --denoise

Output: transcripts/<name>.json  (full transcript + segments with start/end times)
Direct upload limit is 10 MB per file. If a step fails, read the printed response.
"""
import argparse
import json
import os
import sys
import time

import requests
from env_loader import load_dotenv

load_dotenv()
BASE = "https://api.vachana.ai/stt/v3/batch/jobs"
TERMINAL = {"COMPLETED", "PARTIAL_FAILURE", "FAILED", "START_FAILED", "CANCELLED"}


def find_urls(obj):
    """Recursively collect every 'transcript_url' value in a JSON response."""
    urls = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "transcript_url" and isinstance(v, str):
                urls.append(v)
            else:
                urls += find_urls(v)
    elif isinstance(obj, list):
        for item in obj:
            urls += find_urls(item)
    return urls


def build_config(lang="en-IN", speakers=0, denoise=False, bias=""):
    """Build Gnani Batch STT job configuration dictionary."""
    cfg = {
        "model": "gnani-prisma-v2.5",
        "language_code": lang,
        "mode": "transcribe",
        "with_diarization": speakers > 0,
        "is_multi_channel": False,
        "with_denoise": denoise,
    }
    if speakers > 0:
        cfg["num_speakers"] = speakers

    wanted = [w.strip() for w in (bias or "").split(",") if w.strip()]
    words = [w for w in wanted if w.isalpha()][:100]
    skipped = [w for w in wanted if not w.isalpha()]
    if words:
        cfg["bias_list"] = words
        cfg["bias_score"] = 1.5
    return cfg, skipped


def transcribe_audio_bytes(
    audio_bytes,
    filename,
    lang="en-IN",
    speakers=0,
    denoise=False,
    bias="",
    on_status=None,
):
    """Submit an audio buffer to Gnani Batch STT, poll until complete, and return transcript JSON."""
    key = os.getenv("GNANI_API_KEY")
    if not key or key.startswith("paste-your"):
        raise RuntimeError("GNANI_API_KEY is missing in .env")

    headers = {"X-API-Key-ID": key}
    cfg, skipped = build_config(lang=lang, speakers=speakers, denoise=denoise, bias=bias)
    if skipped and on_status:
        on_status(f"Skipped non-alpha bias words: {', '.join(skipped)}")

    if on_status:
        on_status("Uploading audio to Gnani Batch STT...")
    r = requests.post(
        BASE,
        headers=headers,
        files=[
            ("config", (None, json.dumps(cfg), "application/json")),
            ("files", (os.path.basename(filename), audio_bytes)),
        ],
        timeout=300,
    )
    if r.status_code not in (200, 201):
        raise RuntimeError(f"Create failed ({r.status_code}): {r.text}")
    job_id = r.json()["job_id"]
    if on_status:
        on_status(f"Job created ({job_id}). Starting transcription...")

    r = requests.post(f"{BASE}/{job_id}/start", headers=headers, timeout=60)
    if r.status_code not in (200, 202):
        raise RuntimeError(f"Start failed ({r.status_code}): {r.text}")

    while True:
        r = requests.get(f"{BASE}/{job_id}", headers=headers, timeout=60)
        status = r.json().get("status")
        if on_status:
            on_status(f"Transcription status: {status}")
        if status in TERMINAL:
            break
        time.sleep(10)

    if status not in ("COMPLETED", "PARTIAL_FAILURE"):
        raise RuntimeError(f"Job ended with status {status}: {r.text}")

    r = requests.get(
        f"{BASE}/{job_id}/files",
        headers=headers,
        params={"status": "COMPLETED"},
        timeout=60,
    )
    urls = find_urls(r.json())
    if not urls:
        raise RuntimeError(f"No transcript_url found in response: {json.dumps(r.json(), indent=2)}")

    data = requests.get(urls[0], timeout=120).json()
    os.makedirs("transcripts", exist_ok=True)
    name = os.path.splitext(os.path.basename(filename))[0]
    out = os.path.join("transcripts", f"{name}.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    return data, out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("audio")
    p.add_argument("--lang", default="en-IN")
    p.add_argument("--speakers", type=int, default=0, help="turn on speaker labels; max speakers 1-8")
    p.add_argument("--denoise", action="store_true")
    p.add_argument("--bias", default="", help="comma-separated single words to boost, e.g. MongoDB,PostgreSQL")
    a = p.parse_args()

    with open(a.audio, "rb") as f:
        audio_bytes = f.read()

    try:
        data, out = transcribe_audio_bytes(
            audio_bytes,
            a.audio,
            lang=a.lang,
            speakers=a.speakers,
            denoise=a.denoise,
            bias=a.bias,
            on_status=print,
        )
    except Exception as exc:
        sys.exit(str(exc))

    print("Saved:", out)
    for seg in data.get("segments", [])[:10]:
        print(
            f"[{seg.get('start_time')}-{seg.get('end_time')}] "
            f"spk{seg.get('speaker_id')}: {seg.get('text')}"
        )


if __name__ == "__main__":
    main()
