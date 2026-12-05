"""Ask a question across all meetings. Answers cite transcript lines like [S12];
every citation is checked against the database and invented ones are removed.

Usage:  python ask.py "Why did we switch from MongoDB to PostgreSQL?"
"""
import re
import sys

import db
import llm

SYSTEM = """You answer questions about a team's recorded meetings. Use ONLY the transcript \
excerpts provided. The transcripts are code-mixed (Tamil or Hindi with English, in Latin \
script) from speech recognition, so they contain errors; infer meaning carefully. \
After every claim, cite the supporting lines like [S12] or [S12][S15]. If the transcripts \
do not contain the answer, say so plainly and cite nothing. Answer in English, concisely. \
When something changed over time, explain the sequence by meeting date."""

MAX_CHARS = 150_000

QUERY_STOPWORDS = {
    "what", "why", "who", "when", "where", "which", "how", "did", "does", "do",
    "was", "were", "is", "are", "the", "and", "for", "with", "about", "from",
    "that", "this", "there", "have", "has", "had", "our", "we", "they", "still",
    "any", "all", "can", "will", "should", "into", "over", "tell", "me",
}


def build_context(segs):
    out, current = [], None
    for s in segs:
        if s["meeting_id"] != current:
            current = s["meeting_id"]
            out.append(f"\n=== Meeting: {s['title']} ({s['date']}) ===")
        who = f"{s['speaker']}: " if s["speaker"] else ""
        out.append(f"[S{s['id']}] {db.fmt_time(s['start'])} {who}{s['text']}")
    return "\n".join(out)


def _expand_query_terms(question):
    tokens = [
        t.lower()
        for t in re.findall(r"[A-Za-z0-9_+-]{2,}", question or "")
        if t.lower() not in QUERY_STOPWORDS
    ]
    terms = set(tokens)
    q_low = (question or "").lower()
    for g in db.list_glossary():
        spoken = g["spoken_form"].lower()
        canon = g["canonical_form"].lower()
        if canon in q_low or spoken in q_low or any(t in canon or t in spoken for t in tokens):
            terms.add(spoken)
            terms.add(canon)
            terms.update(spoken.split())
    # Common ASR stems for database & payment questions
    if "postgres" in q_low or "postgresql" in q_low:
        terms.update({"postgres", "postgresql", "post", "gress"})
    if "mongo" in q_low or "mongodb" in q_low:
        terms.update({"mongo", "mongodb"})
    if "upi" in q_low:
        terms.update({"upi", "you", "pee", "eye", "intent"})
    if "budget" in q_low or "pricing" in q_low or "price" in q_low:
        terms.update({"budget", "pricing", "plan", "rupees", "discount", "starter", "team"})
    return terms


def rank_segments(question, segs=None, top_k=8):
    """Rank transcript segments by lexical + glossary + speaker relevance."""
    segs = segs if segs is not None else db.get_segments()
    terms = _expand_query_terms(question)
    if not terms:
        return []
    scored = []
    for s in segs:
        text_low = (s.get("text") or "").lower()
        spk_low = (s.get("speaker") or "").lower()
        title_low = (s.get("title") or "").lower()
        score = 0.0
        for term in terms:
            if len(term) < 2:
                continue
            if term in text_low:
                score += 2.0 if len(term) >= 5 else 1.2
            if term == spk_low:
                score += 2.5
            if term in title_low:
                score += 0.6
        if score > 0:
            scored.append((score, s))
    scored.sort(key=lambda pair: (-pair[0], pair[1]["date"], pair[1]["id"]))
    return scored[:top_k]


def _verify_citations(raw, by_id):
    cited, removed = [], []

    def repl(m):
        toks = re.findall(r"S(\d+)", m.group(1))
        if not toks:
            return m.group(0)
        keep = []
        for t in toks:
            sid = int(t)
            if sid in by_id:
                keep.append(sid)
                if sid not in cited:
                    cited.append(sid)
            else:
                removed.append(sid)
        return "".join(f"[S{k}]" for k in keep)

    clean = re.sub(r"\[([^\]]*)\]", repl, raw).strip()
    return clean, [by_id[i] for i in cited], removed


def answer(question):
    segs = db.get_segments()
    if not segs:
        return {"answer": "No meetings are loaded yet.", "citations": [], "removed": [], "mode": "llm"}
    by_id = {s["id"]: s for s in segs}
    ctx = build_context(segs)[-MAX_CHARS:]
    raw = llm.call_llm(SYSTEM, f"TRANSCRIPTS:\n{ctx}\n\nQUESTION: {question}")
    clean, citations, removed = _verify_citations(raw, by_id)
    return {"answer": clean, "citations": citations, "removed": removed, "mode": "llm"}


def answer_smart(question):
    """Use LLM when configured; otherwise return ranked local retrieval with verified citations."""
    segs = db.get_segments()
    if not segs:
        return {"answer": "No meetings are loaded yet.", "citations": [], "removed": [], "mode": "local"}

    if llm.get_config_status()["configured"]:
        return answer(question)

    ranked = rank_segments(question, segs, top_k=5)
    terms = _expand_query_terms(question)
    matching_items = []
    for it in db.get_all_items():
        hay = f"{it['text']} {it.get('owner') or ''} {it.get('deadline') or ''}".lower()
        if any(t in hay for t in terms if len(t) >= 3):
            matching_items.append(it)

    if not ranked and not matching_items:
        return {
            "answer": "No matching transcript lines were found for that question in the current meetings.",
            "citations": [],
            "removed": [],
            "mode": "local",
        }

    lines = ["Here is what was found across your meetings (local retrieval mode):"]
    for it in matching_items[:4]:
        owner = f" — **{it['owner']}**" if it.get("owner") else ""
        due = f" (due {it['deadline']})" if it.get("deadline") else ""
        refs = "".join(f"[S{sid}]" for sid in it.get("seg_ids", [])[:2])
        lines.append(f"- **{it['kind'].title()}** ({it['meeting_date']}): {it['text']}{owner}{due} {refs}".strip())

    citations = []
    seen_ids = set()
    by_id = {s["id"]: s for s in segs}
    for it in matching_items[:4]:
        for sid in it.get("seg_ids", [])[:2]:
            if sid in by_id and sid not in seen_ids:
                seen_ids.add(sid)
                citations.append(by_id[sid])

    for _, seg in ranked:
        if seg["id"] not in seen_ids:
            seen_ids.add(seg["id"])
            citations.append(seg)
        if not matching_items:
            who = f"**{seg['speaker']}**: " if seg["speaker"] else ""
            lines.append(f"- ({seg['date']} @ {db.fmt_time(seg['start'])}) {who}“{seg['text']}” [S{seg['id']}]")

    return {
        "answer": "\n".join(lines),
        "citations": citations[:6],
        "removed": [],
        "mode": "local",
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit('Usage: python ask.py "your question"')
    res = answer(" ".join(sys.argv[1:]))
    print("\n" + res["answer"] + "\n")
    for c in res["citations"]:
        print(f"  [S{c['id']}] {c['title']} @ {db.fmt_time(c['start'])}: {c['text']}")
    if res["removed"]:
        print(f"\n(removed {len(res['removed'])} citation(s) that matched no transcript line)")
