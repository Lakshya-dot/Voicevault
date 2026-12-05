"""SQLite helpers for VoiceVault."""
import json
import os
import sqlite3
from contextlib import contextmanager

DB_PATH = os.getenv("VV_DB", "voicevault.db")


@contextmanager
def db():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init():
    with db() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS meetings(
                id INTEGER PRIMARY KEY, title TEXT, date TEXT,
                audio_path TEXT, language TEXT, duration REAL,
                summary TEXT);
            CREATE TABLE IF NOT EXISTS segments(
                id INTEGER PRIMARY KEY, meeting_id INTEGER, idx INTEGER,
                start REAL, end REAL, speaker TEXT, text TEXT);
            CREATE TABLE IF NOT EXISTS items(
                id INTEGER PRIMARY KEY, meeting_id INTEGER, kind TEXT,
                text TEXT, owner TEXT, deadline TEXT, seg_ids TEXT,
                status TEXT DEFAULT 'open',
                priority TEXT DEFAULT 'medium');
            CREATE TABLE IF NOT EXISTS glossary(
                id INTEGER PRIMARY KEY,
                spoken_form TEXT UNIQUE,
                canonical_form TEXT,
                category TEXT DEFAULT 'Technical');
            """
        )
        m_cols = {r["name"] for r in c.execute("PRAGMA table_info(meetings)")}
        if "summary" not in m_cols:
            c.execute("ALTER TABLE meetings ADD COLUMN summary TEXT")
        cols = {r["name"] for r in c.execute("PRAGMA table_info(items)")}
        if "status" not in cols:
            c.execute("ALTER TABLE items ADD COLUMN status TEXT DEFAULT 'open'")
        if "priority" not in cols:
            c.execute("ALTER TABLE items ADD COLUMN priority TEXT DEFAULT 'medium'")

        if c.execute("SELECT COUNT(*) FROM glossary").fetchone()[0] == 0:
            defaults = [
                ("mongo db", "MongoDB", "Database"),
                ("post gress ql", "PostgreSQL", "Database"),
                ("postgres ql", "PostgreSQL", "Database"),
                ("razor pay", "Razorpay", "Payments"),
                ("you pee eye", "UPI", "Payments"),
            ]
            c.executemany(
                "INSERT OR IGNORE INTO glossary(spoken_form, canonical_form, category) VALUES (?,?,?)",
                defaults,
            )


def fmt_time(sec):
    sec = int(sec or 0)
    return f"{sec // 60:02d}:{sec % 60:02d}"


def fmt_duration(sec):
    sec = int(round(sec or 0))
    if sec < 60:
        return f"{sec}s"
    mins, rem = divmod(sec, 60)
    if mins < 60:
        return f"{mins}m {rem:02d}s"
    hrs, mins = divmod(mins, 60)
    return f"{hrs}h {mins:02d}m"


def add_meeting(title, date, audio_path, language, duration, segments):
    with db() as c:
        cur = c.execute(
            "INSERT INTO meetings(title,date,audio_path,language,duration) VALUES (?,?,?,?,?)",
            (title, date, audio_path, language, duration),
        )
        mid = cur.lastrowid
        for i, s in enumerate(segments):
            c.execute(
                "INSERT INTO segments(meeting_id,idx,start,end,speaker,text) VALUES (?,?,?,?,?,?)",
                (mid, i, s["start"], s["end"], s["speaker"], s["text"]),
            )
    return mid


def find_meeting_by_title(title):
    with db() as c:
        r = c.execute("SELECT * FROM meetings WHERE title=?", (title,)).fetchone()
        return dict(r) if r else None


def delete_meeting(mid):
    with db() as c:
        c.execute("DELETE FROM items WHERE meeting_id=?", (mid,))
        c.execute("DELETE FROM segments WHERE meeting_id=?", (mid,))
        c.execute("DELETE FROM meetings WHERE id=?", (mid,))


def list_meetings():
    with db() as c:
        return [dict(r) for r in c.execute("SELECT * FROM meetings ORDER BY date, id")]


def get_meeting(mid):
    with db() as c:
        r = c.execute("SELECT * FROM meetings WHERE id=?", (mid,)).fetchone()
        return dict(r) if r else None


def get_segments(meeting_id=None):
    """Segments (with meeting info), oldest meeting first, in spoken order."""
    q = (
        "SELECT s.id, s.meeting_id, s.idx, s.start, s.end, s.speaker, s.text,"
        " m.title, m.date, m.audio_path"
        " FROM segments s JOIN meetings m ON m.id = s.meeting_id"
    )
    args = ()
    if meeting_id is not None:
        q += " WHERE s.meeting_id=?"
        args = (meeting_id,)
    q += " ORDER BY m.date, m.id, s.idx"
    with db() as c:
        return [dict(r) for r in c.execute(q, args)]


def search_segments(query="", meeting_id=None, speaker=None):
    """Filter transcript segments by keyword, meeting, and/or speaker."""
    q = (
        "SELECT s.id, s.meeting_id, s.idx, s.start, s.end, s.speaker, s.text,"
        " m.title, m.date, m.audio_path"
        " FROM segments s JOIN meetings m ON m.id = s.meeting_id WHERE 1=1"
    )
    args = []
    if meeting_id is not None:
        q += " AND s.meeting_id=?"
        args.append(meeting_id)
    if speaker:
        q += " AND s.speaker=?"
        args.append(speaker)
    if query and query.strip():
        q += " AND (LOWER(s.text) LIKE ? OR LOWER(COALESCE(s.speaker, '')) LIKE ?)"
        like = f"%{query.strip().lower()}%"
        args.extend([like, like])
    q += " ORDER BY m.date, m.id, s.idx"
    with db() as c:
        return [dict(r) for r in c.execute(q, args)]


def save_items(mid, items):
    with db() as c:
        c.execute("DELETE FROM items WHERE meeting_id=?", (mid,))
        for it in items:
            c.execute(
                "INSERT INTO items(meeting_id,kind,text,owner,deadline,seg_ids,status,priority)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (
                    mid,
                    it["kind"],
                    it["text"],
                    it.get("owner"),
                    it.get("deadline"),
                    json.dumps(it.get("segments", [])),
                    it.get("status") or "open",
                    it.get("priority") or "medium",
                ),
            )


def get_items(mid):
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM items WHERE meeting_id=? ORDER BY id", (mid,))]
    for r in rows:
        r["seg_ids"] = json.loads(r["seg_ids"] or "[]")
        r["status"] = r.get("status") or "open"
        r["priority"] = r.get("priority") or "medium"
    return rows


def get_all_items(meeting_id=None):
    """All extracted items joined with meeting metadata, in meeting date order."""
    q = (
        "SELECT i.*, m.title AS meeting_title, m.date AS meeting_date, m.audio_path"
        " FROM items i JOIN meetings m ON m.id = i.meeting_id"
    )
    args = ()
    if meeting_id is not None:
        q += " WHERE i.meeting_id=?"
        args = (meeting_id,)
    q += " ORDER BY m.date, m.id, i.id"
    with db() as c:
        rows = [dict(r) for r in c.execute(q, args)]
    for r in rows:
        r["seg_ids"] = json.loads(r["seg_ids"] or "[]")
        r["status"] = r.get("status") or "open"
        r["priority"] = r.get("priority") or "medium"
    return rows


def add_manual_item(meeting_id, kind, text, owner=None, deadline=None, priority="medium"):
    """Insert a single user-created decision, action item, or open question."""
    with db() as c:
        cur = c.execute(
            "INSERT INTO items(meeting_id,kind,text,owner,deadline,seg_ids,status,priority)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (
                meeting_id,
                kind,
                text.strip(),
                owner.strip() if owner and owner.strip() else None,
                deadline.strip() if deadline and deadline.strip() else None,
                "[]",
                "open",
                priority if priority in ("high", "medium", "low") else "medium",
            ),
        )
        return cur.lastrowid


def set_item_status(item_id, status):
    status = "done" if status == "done" else "open"
    with db() as c:
        c.execute("UPDATE items SET status=? WHERE id=?", (status, item_id))


def set_item_priority(item_id, priority):
    priority = priority if priority in ("high", "medium", "low") else "medium"
    with db() as c:
        c.execute("UPDATE items SET priority=? WHERE id=?", (priority, item_id))


def list_glossary():
    with db() as c:
        return [dict(r) for r in c.execute("SELECT * FROM glossary ORDER BY category, canonical_form")]


def upsert_glossary_term(spoken_form, canonical_form, category="Technical"):
    spoken = spoken_form.strip().lower()
    canonical = canonical_form.strip()
    if not spoken or not canonical:
        raise ValueError("Both spoken form and canonical form are required.")
    with db() as c:
        c.execute(
            "INSERT INTO glossary(spoken_form, canonical_form, category) VALUES (?,?,?)"
            " ON CONFLICT(spoken_form) DO UPDATE SET canonical_form=excluded.canonical_form, category=excluded.category",
            (spoken, canonical, (category or "Technical").strip()),
        )


def delete_glossary_term(term_id):
    with db() as c:
        c.execute("DELETE FROM glossary WHERE id=?", (term_id,))


def normalize_transcripts_with_glossary():
    """Replace ASR-split spoken forms in stored segments with canonical glossary terms."""
    import re

    terms = list_glossary()
    if not terms:
        return 0
    # Longest spoken phrases first so multi-word terms replace cleanly
    terms.sort(key=lambda t: len(t["spoken_form"]), reverse=True)
    patterns = [
        (re.compile(r"\b" + re.escape(t["spoken_form"]) + r"\b", re.IGNORECASE), t["canonical_form"])
        for t in terms
    ]
    updated = 0
    with db() as c:
        rows = list(c.execute("SELECT id, text FROM segments"))
        for r in rows:
            txt = r["text"]
            new_txt = txt
            for pat, repl in patterns:
                new_txt = pat.sub(repl, new_txt)
            if new_txt != txt:
                c.execute("UPDATE segments SET text=? WHERE id=?", (new_txt, r["id"]))
                updated += 1
    return updated


def get_speaker_stats(meeting_id=None):
    """Aggregate utterance count and speaking time per speaker."""
    q = (
        "SELECT COALESCE(NULLIF(TRIM(speaker), ''), 'Unassigned') AS speaker,"
        " COUNT(*) AS utterances,"
        " SUM(MAX(0, COALESCE(end, 0) - COALESCE(start, 0))) AS seconds"
        " FROM segments"
    )
    args = ()
    if meeting_id is not None:
        q += " WHERE meeting_id=?"
        args = (meeting_id,)
    q += " GROUP BY COALESCE(NULLIF(TRIM(speaker), ''), 'Unassigned') ORDER BY seconds DESC, utterances DESC"
    with db() as c:
        return [dict(r) for r in c.execute(q, args)]


def save_meeting_summary(mid, summary_text):
    with db() as c:
        c.execute("UPDATE meetings SET summary=? WHERE id=?", (summary_text, mid))


def get_top_keywords(meeting_id=None, limit=12):
    """Extract frequent meaningful terms across English and code-mixed transcripts."""
    import re
    from collections import Counter

    stopwords = {
        "the", "and", "for", "that", "this", "with", "from", "have", "will", "what",
        "when", "where", "which", "who", "are", "was", "were", "been", "being", "can",
        "could", "would", "should", "about", "into", "more", "some", "also", "just",
        "okay", "yeah", "yes", "one", "two", "both", "same", "lot", "very", "good",
        "thing", "small", "ready", "start", "need", "use", "fix", "set", "change",
        # Common Tanglish / Hinglish conversational fillers
        "namma", "naan", "nee", "adha", "idhu", "ellam", "oru", "aana", "seri", "aama",
        "illa", "illai", "iruku", "irukku", "irukum", "irundhuchu", "kulla", "kitta",
        "kooda", "innum", "appo", "romba", "eppadi", "evlo", "yaaru", "pathi", "panna",
        "pannalam", "pannidren", "panniten", "panniru", "pannu", "panni", "paathen",
        "paathukuren", "poitu", "pochu", "thonudhu", "sonnaru", "sollren", "pesalam",
        "pesinen", "venam", "varaikum", "thevai", "kashtam", "mudichiduven",
        "mudichitten", "aagudhu", "maaralama", "maarrom", "kettu", "la", "ku", "ah",
        "nu", "um", "hai", "hain", "kya", "nahi", "kar", "karna", "ki", "ka", "ke",
    }
    segs = get_segments(meeting_id)
    counts = Counter()
    display_form = {}
    for s in segs:
        for tok in re.findall(r"[A-Za-z][A-Za-z0-9_+-]{2,}", s["text"] or ""):
            low = tok.lower()
            if low in stopwords:
                continue
            counts[low] += 1
            if low not in display_form or (tok[0].isupper() and not display_form[low][0].isupper()):
                display_form[low] = tok
    return [{"term": display_form[k], "count": v} for k, v in counts.most_common(limit)]


def get_dashboard_summary():
    """Aggregate workspace metrics for KPI cards."""
    with db() as c:
        m_row = c.execute(
            "SELECT COUNT(*) AS meetings, COALESCE(SUM(duration), 0) AS total_duration FROM meetings"
        ).fetchone()
        s_row = c.execute("SELECT COUNT(*) AS segments FROM segments").fetchone()
        spk_row = c.execute(
            "SELECT COUNT(DISTINCT speaker) AS speakers FROM segments WHERE TRIM(COALESCE(speaker, '')) != ''"
        ).fetchone()
        items = [dict(r) for r in c.execute("SELECT kind, COALESCE(status, 'open') AS status FROM items")]
    return {
        "meetings": m_row["meetings"],
        "total_duration": float(m_row["total_duration"] or 0),
        "segments": s_row["segments"],
        "speakers": spk_row["speakers"],
        "decisions": sum(1 for i in items if i["kind"] == "decision"),
        "tasks": sum(1 for i in items if i["kind"] == "task"),
        "tasks_done": sum(1 for i in items if i["kind"] == "task" and i["status"] == "done"),
        "questions": sum(1 for i in items if i["kind"] == "question"),
    }
