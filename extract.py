"""Use the LLM to pull decisions, tasks and open questions out of each meeting.

Usage:
  python extract.py            # meetings that have no items yet
  python extract.py --force    # redo all meetings
"""
import argparse
import json
import re

import db
import llm

SYSTEM = """You extract structured notes from one meeting transcript. The transcript is \
code-mixed (Tamil or Hindi with English, written in Latin script) and comes from speech \
recognition, so it has errors; infer the intended meaning. Use ONLY the transcript. \
Return ONLY valid JSON (no markdown) in exactly this shape:
{"decisions":[{"text":"...","segments":[12,13]}],
 "tasks":[{"text":"...","owner":"name or null","deadline":"as stated or null","segments":[14]}],
 "open_questions":[{"text":"...","segments":[15]}]}
"segments" lists the numbers N of the transcript lines [S N] that support the item. \
Write every "text" in clear English. Do not invent anything not in the transcript."""


def build_transcript(segs):
    lines = []
    for s in segs:
        who = f"{s['speaker']}: " if s["speaker"] else ""
        lines.append(f"[S{s['id']}] {db.fmt_time(s['start'])} {who}{s['text']}")
    return "\n".join(lines)


def parse_json(text):
    a, b = text.find("{"), text.rfind("}")
    if a == -1 or b == -1:
        raise ValueError("no JSON object in model output")
    return json.loads(text[a : b + 1])


def _valid_ids(raw_ids, valid):
    out = []
    for x in raw_ids or []:
        m = re.search(r"\d+", str(x))
        if m and int(m.group()) in valid and int(m.group()) not in out:
            out.append(int(m.group()))
    return out


def extract_meeting(mid):
    segs = db.get_segments(mid)
    if not segs:
        return 0
    valid = {s["id"] for s in segs}
    prompt = "TRANSCRIPT:\n" + build_transcript(segs)
    data = None
    for attempt in range(2):
        raw = llm.call_llm(SYSTEM, prompt if attempt == 0 else prompt + "\n\nReturn valid JSON only.")
        try:
            data = parse_json(raw)
            break
        except (ValueError, json.JSONDecodeError):
            continue
    if data is None:
        raise RuntimeError("The model did not return valid JSON twice. Try again.")
    items = []
    for key, kind in (("decisions", "decision"), ("tasks", "task"), ("open_questions", "question")):
        for it in data.get(key) or []:
            text = str(it.get("text") or "").strip()
            if not text:
                continue
            owner = it.get("owner")
            deadline = it.get("deadline")
            items.append({
                "kind": kind, "text": text,
                "owner": None if owner in (None, "", "null") else str(owner),
                "deadline": None if deadline in (None, "", "null") else str(deadline),
                "segments": _valid_ids(it.get("segments"), valid),
            })
    db.save_items(mid, items)
    return len(items)


SUMMARY_SYSTEM = """Write a crisp 2-3 sentence executive summary of this code-mixed \
team meeting in clear English. Highlight the main outcome, key owners, and unresolved \
points. Use ONLY facts present in the transcript."""


def summarize_meeting(mid, force=False):
    """Return a cached or freshly generated executive summary for a meeting."""
    m = db.get_meeting(mid)
    if not m:
        return ""
    if m.get("summary") and not force:
        return m["summary"]
    segs = db.get_segments(mid)
    if not segs:
        return ""
    if llm.get_config_status()["configured"]:
        summary = llm.call_llm(SUMMARY_SYSTEM, "TRANSCRIPT:\n" + build_transcript(segs), max_tokens=400).strip()
    else:
        items = db.get_items(mid)
        decs = [i["text"] for i in items if i["kind"] == "decision"]
        tasks = [i for i in items if i["kind"] == "task"]
        speakers = sorted({s["speaker"] for s in segs if s["speaker"]})
        parts = [f"Meeting with {', '.join(speakers) or 'the team'} ({len(segs)} transcript segments)."]
        if decs:
            parts.append(f"Key decision: {decs[0]}")
        if tasks:
            parts.append(f"{len(tasks)} action item(s) tracked.")
        summary = " ".join(parts)
    db.save_meeting_summary(mid, summary)
    return summary


def build_shareable_minutes(mid):
    """Build clean Markdown Minutes of Meeting (MoM) ready for Slack, Notion, or email."""
    m = db.get_meeting(mid)
    if not m:
        return ""
    segs = db.get_segments(mid)
    items = db.get_items(mid)
    speakers = sorted({s["speaker"] for s in segs if s["speaker"]})
    lines = [
        f"# {m['title']}",
        f"**Date:** {m['date']} | **Duration:** {db.fmt_duration(m.get('duration'))} | "
        f"**Participants:** {', '.join(speakers) if speakers else 'Unlabeled'}",
        "",
    ]
    if m.get("summary"):
        lines.extend(["## Executive Summary", m["summary"], ""])

    for kind, heading in (
        ("decision", "Decisions"),
        ("task", "Action Items"),
        ("question", "Open Questions"),
    ):
        group = [i for i in items if i["kind"] == kind]
        if not group:
            continue
        lines.append(f"## {heading}")
        for it in group:
            box = "[x]" if it.get("status") == "done" else "[ ]"
            meta = []
            if it.get("owner"):
                meta.append(f"Owner: {it['owner']}")
            if it.get("deadline"):
                meta.append(f"Due: {it['deadline']}")
            suffix = f" _({', '.join(meta)})_" if meta else ""
            prefix = f"- {box} " if kind == "task" else "- "
            lines.append(f"{prefix}{it['text']}{suffix}")
        lines.append("")

    return "\n".join(lines).strip()


def build_weekly_digest(meeting_id=None):
    """Combine decisions, action items, and open questions across scope into one digest."""
    meetings = db.list_meetings()
    if meeting_id is not None:
        meetings = [m for m in meetings if m["id"] == meeting_id]
    if not meetings:
        return "# VoiceVault Executive Digest\n\nNo meetings found."

    items = db.get_all_items(meeting_id)
    decisions = [i for i in items if i["kind"] == "decision"]
    open_tasks = [i for i in items if i["kind"] == "task" and i.get("status") != "done"]
    done_tasks = [i for i in items if i["kind"] == "task" and i.get("status") == "done"]
    questions = [i for i in items if i["kind"] == "question" and i.get("status") != "done"]

    lines = [
        "# VoiceVault Executive Digest",
        f"**Meetings Covered:** {len(meetings)} ({meetings[0]['date']} to {meetings[-1]['date']})",
        f"**Summary:** {len(decisions)} decision(s) · {len(open_tasks)} open task(s) · "
        f"{len(done_tasks)} completed task(s) · {len(questions)} unresolved question(s)",
        "",
        "## Key Decisions",
    ]
    if decisions:
        for d in decisions:
            lines.append(f"- [{d['meeting_date']}] {d['text']}")
    else:
        lines.append("- None recorded.")

    lines.extend(["", "## Open Action Items"])
    if open_tasks:
        for t in open_tasks:
            owner = t.get("owner") or "Unassigned"
            due = f" (Due: {t['deadline']})" if t.get("deadline") else ""
            prio = (t.get("priority") or "medium").upper()
            lines.append(f"- [{prio}] **{owner}**: {t['text']}{due} _({t['meeting_date']})_")
    else:
        lines.append("- All tasks completed.")

    lines.extend(["", "## Open Questions & Blockers"])
    if questions:
        for q in questions:
            lines.append(f"- [{q['meeting_date']}] {q['text']}")
    else:
        lines.append("- None unresolved.")

    return "\n".join(lines).strip()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--force", action="store_true")
    a = p.parse_args()
    db.init()
    for m in db.list_meetings():
        if db.get_items(m["id"]) and not a.force:
            print(f"Skipping '{m['title']}' (already extracted)")
            continue
        n = extract_meeting(m["id"])
        print(f"'{m['title']}': {n} items")
