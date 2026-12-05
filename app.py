"""VoiceVault Dashboard — Enterprise meeting intelligence for code-mixed teams.

Run with:
    streamlit run app.py
"""
import datetime
import hashlib
import html
import importlib
import io
import json
import os
import re

import pandas as pd
import streamlit as st

import ask as ask_mod
import batch_transcribe as bt
import dashboard_ui as ui
import db
import extract as extract_mod
import gnani_voice as gv
import ingest as ingest_mod
import llm
import load_samples

if getattr(ui, "UI_VERSION", None) != "2026.12.v3":
    ui = importlib.reload(ui)

st.set_page_config(
    page_title="VoiceVault · Meeting Intelligence",
    page_icon="VV",
    layout="wide",
    initial_sidebar_state="expanded",
)
db.init()
ui.inject_styles()

STARTER_QUESTIONS = [
    "Why did we switch from MongoDB to PostgreSQL, and who suggested it?",
    "What did Ananya and Kabir decide about pricing and UPI checkout?",
    "What tasks are pending before the November 18 customer beta?",
    "What was approved for the deployment budget?",
]


def tag(seg):
    return f"{seg['date']} {db.fmt_time(seg['start'])}"


def set_pos(key, start):
    st.session_state[key] = start


def ask_and_store(question, via_voice=False):
    st.session_state["voice_reply"] = None
    st.session_state["voice_error"] = None
    with st.spinner("Searching across your meetings..."):
        try:
            res = ask_mod.answer_smart(question)
            st.session_state["result"] = res
            st.session_state["last_question"] = question
            history = st.session_state.setdefault("qa_history", [])
            history.insert(0, {"question": question, "result": res})
            del history[10:]
        except Exception as exc:
            st.session_state["result"] = None
            st.error(f"Could not get an answer: {exc}")
            return
    if via_voice and gv.is_configured():
        make_voice_reply()


def make_voice_reply():
    res = st.session_state.get("result")
    if not res:
        return
    try:
        st.session_state["voice_reply"] = gv.synthesize(gv.speakable(res["answer"]))
        st.session_state["voice_error"] = None
        st.session_state["autoplay_once"] = True
    except Exception as exc:
        st.session_state["voice_error"] = str(exc)


def render_ingest_forms(key_prefix="main"):
    """Reusable ingestion UI for uploading audio or transcript JSON."""
    col_audio, col_json = st.columns(2)

    with col_audio:
        st.markdown("##### Upload Meeting Audio (Gnani Batch STT)")
        if not gv.is_configured():
            st.info("Configure `GNANI_API_KEY` in `.env` to transcribe uploaded audio files directly.")
        with st.form(f"{key_prefix}_audio_form", clear_on_submit=False):
            audio_file = st.file_uploader(
                "Audio recording (up to 10 MB)",
                type=["m4a", "wav", "mp3", "ogg", "flac", "aac"],
                key=f"{key_prefix}_audio_up",
            )
            title = st.text_input("Meeting title", placeholder="Mon 2 Nov - Sprint planning")
            c1, c2 = st.columns(2)
            date_val = c1.date_input("Meeting date", value=datetime.date.today())
            lang = c2.selectbox("Language", ["en-IN", "ta-IN", "hi-IN", "en-US"], index=0)
            c3, c4 = st.columns(2)
            speakers = c3.number_input("Speakers (0 = off)", min_value=0, max_value=8, value=2)
            denoise = c4.checkbox("Denoise audio", value=True)
            names_str = st.text_input("Speaker names (optional)", value="1=Ravi,2=Priya")
            default_bias = ",".join(
                sorted({g["canonical_form"] for g in db.list_glossary() if g["canonical_form"].isalpha()})
            )
            bias_str = st.text_input(
                "Word boost (single alpha words, comma-separated)",
                value=default_bias,
                placeholder="MongoDB,PostgreSQL,Razorpay,UPI",
            )
            auto_extract = st.checkbox("Auto-extract decisions & tasks after upload", value=True)
            submitted = st.form_submit_button("Transcribe & Save Meeting", type="primary")

        if submitted:
            if not audio_file or not title.strip():
                st.error("Please select an audio file and enter a meeting title.")
            else:
                status_box = st.empty()
                try:
                    raw_bytes = audio_file.getvalue()
                    os.makedirs("audio", exist_ok=True)
                    audio_path = os.path.join("audio", os.path.basename(audio_file.name))
                    with open(audio_path, "wb") as fh:
                        fh.write(raw_bytes)
                    data, _ = bt.transcribe_audio_bytes(
                        raw_bytes,
                        audio_file.name,
                        lang=lang,
                        speakers=int(speakers),
                        denoise=denoise,
                        bias=bias_str,
                        on_status=lambda msg: status_box.info(msg),
                    )
                    mid, _ = ingest_mod.ingest_data(
                        data,
                        title.strip(),
                        date_val.isoformat(),
                        audio_path=audio_path,
                        names=ingest_mod.parse_names(names_str),
                        replace=True,
                    )
                    db.normalize_transcripts_with_glossary()
                    if auto_extract and llm.get_config_status()["configured"]:
                        status_box.info("Extracting decisions, tasks, and open questions...")
                        extract_mod.extract_meeting(mid)
                    st.session_state["user_cleared_db"] = False
                    status_box.success(f"Saved '{title.strip()}'!")
                    st.rerun()
                except Exception as exc:
                    status_box.error(f"Audio ingestion failed: {exc}")

    with col_json:
        st.markdown("##### Import Gnani Transcript JSON")
        st.caption("Already have a transcript JSON from `batch_transcribe.py`? Import it directly.")
        with st.form(f"{key_prefix}_json_form", clear_on_submit=False):
            json_file = st.file_uploader(
                "Transcript JSON file",
                type=["json"],
                key=f"{key_prefix}_json_up",
            )
            opt_audio = st.file_uploader(
                "Optional matching audio file",
                type=["m4a", "wav", "mp3", "ogg", "flac", "aac"],
                key=f"{key_prefix}_json_audio",
            )
            j_title = st.text_input("Meeting title", placeholder="Wed 4 Nov - Check-in")
            jc1, jc2 = st.columns(2)
            j_date = jc1.date_input("Meeting date", value=datetime.date.today(), key=f"{key_prefix}_jdate")
            j_names = jc2.text_input("Speaker names", value="1=Ravi,2=Priya", key=f"{key_prefix}_jnames")
            j_extract = st.checkbox("Auto-extract notes with LLM", value=False, key=f"{key_prefix}_jext")
            j_sub = st.form_submit_button("Import Transcript", type="secondary")

        if j_sub:
            if not json_file or not j_title.strip():
                st.error("Please provide a JSON file and a meeting title.")
            else:
                try:
                    data = json.loads(json_file.getvalue().decode("utf-8"))
                    audio_path = None
                    if opt_audio:
                        os.makedirs("audio", exist_ok=True)
                        audio_path = os.path.join("audio", os.path.basename(opt_audio.name))
                        with open(audio_path, "wb") as fh:
                            fh.write(opt_audio.getvalue())
                    mid, _ = ingest_mod.ingest_data(
                        data,
                        j_title.strip(),
                        j_date.isoformat(),
                        audio_path=audio_path,
                        names=ingest_mod.parse_names(j_names),
                        replace=True,
                    )
                    db.normalize_transcripts_with_glossary()
                    if j_extract:
                        extract_mod.extract_meeting(mid)
                    st.session_state["user_cleared_db"] = False
                    st.success(f"Imported '{j_title.strip()}'!")
                    st.rerun()
                except Exception as exc:
                    st.error(f"JSON import failed: {exc}")


# Auto-seed the 5 multilingual example meetings on initial workspace visit
meetings = db.list_meetings()
if not meetings and not st.session_state.get("user_cleared_db") and os.getenv("VV_NO_AUTOSEED") != "1":
    load_samples.load_demo_meetings(with_bundled_notes=True)
    meetings = db.list_meetings()

llm_status = llm.get_config_status()
gnani_ok = gv.is_configured()

# ------------------------------------------------------------------ Sidebar
with st.sidebar:
    st.markdown(
        """
        <div class="vv-brand">
            <div class="vv-brand-mark">VV</div>
            <div>
                <div class="vv-brand-name">VoiceVault</div>
                <div class="vv-brand-tag">Meeting Intelligence</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if meetings:
        scope_options = [None] + [m["id"] for m in meetings]
        scope_labels = {None: "All Meetings"}
        for m in meetings:
            scope_labels[m["id"]] = f"{m['date']} · {m['title']}"
        scope_mid = st.selectbox(
            "Dashboard Scope",
            scope_options,
            format_func=lambda mid: scope_labels[mid],
            help="Filter Overview, Action Board, and Digest metrics.",
        )
    else:
        scope_mid = None

    missing_extract = [m for m in meetings if not db.get_items(m["id"])]
    if missing_extract:
        st.warning(f"{len(missing_extract)} meeting(s) awaiting note extraction.")
        if st.button("Extract Missing Notes", type="primary", width="stretch"):
            with st.spinner("Extracting decisions, tasks & questions..."):
                try:
                    for m in missing_extract:
                        extract_mod.extract_meeting(m["id"])
                    st.rerun()
                except Exception as exc:
                    st.error(f"Extraction failed: {exc}")

    if meetings:
        digest_md = extract_mod.build_weekly_digest(scope_mid)
        st.download_button(
            "Download Executive Digest (.md)",
            data=digest_md,
            file_name="voicevault_executive_digest.md",
            mime="text/markdown",
            width="stretch",
        )

    with st.expander("Example Meetings (5 Calls)", expanded=not meetings):
        st.caption(
            "Includes 3 Tanglish engineering calls, 1 Hinglish product/pricing sync, "
            "and 1 customer beta & security review."
        )
        use_live_llm = st.checkbox(
            "Re-extract live via LLM",
            value=False,
            disabled=not llm_status["configured"],
            help="Unchecked uses bundled verified notes with zero API calls.",
        )
        if st.button("Load 5 Example Meetings", width="stretch"):
            load_samples.load_demo_meetings(with_bundled_notes=not use_live_llm)
            st.session_state["user_cleared_db"] = False
            if use_live_llm:
                with st.spinner("Running LLM extraction on example meetings..."):
                    try:
                        for m in db.list_meetings():
                            extract_mod.extract_meeting(m["id"])
                    except Exception as exc:
                        st.error(f"Live extraction failed: {exc}")
            st.rerun()

    st.divider()
    st.markdown("##### System Status")
    if gnani_ok:
        st.markdown('<div class="vv-status-ok">● Gnani Speech API connected</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="vv-status-warn">○ Gnani key unset (demo playback)</div>', unsafe_allow_html=True)

    if llm_status["configured"]:
        st.markdown(
            f'<div class="vv-status-ok">● LLM: {html.escape(llm_status["provider"])} '
            f'({html.escape(llm_status["model"])})</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown('<div class="vv-status-ok">● Local Retrieval Q&A active</div>', unsafe_allow_html=True)

    if meetings:
        st.divider()
        st.markdown("##### Meeting Roster")
        for m in meetings:
            has_items = bool(db.get_items(m["id"]))
            dot = "●" if has_items else "○"
            dot_color = "#10B981" if has_items else "#F59E0B"
            dur = db.fmt_duration(m["duration"]) if m.get("duration") else "—"
            st.markdown(
                f'<div style="margin-bottom:0.45rem;">'
                f'<span style="color:{dot_color};font-weight:700;">{dot}</span> '
                f'<strong style="color:#E2E8F0;font-size:0.86rem;">{html.escape(m["title"])}</strong><br>'
                f'<span style="color:#64748B;font-size:0.76rem;">{html.escape(m["date"])} · {dur}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )


# ------------------------------------------------------------------ Empty state
if not meetings:
    st.markdown(
        """
        <div class="vv-hero">
            <p class="vv-hero-title">VoiceVault Intelligence</p>
            <p class="vv-hero-sub">
                Turn Tanglish, Hinglish, and English team calls into verified decisions,
                action items, and voice-searchable meeting memory.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    c1, c2 = st.columns([1.2, 2])
    with c1:
        with st.container(border=True):
            st.markdown("#### Load Example Dataset")
            st.write(
                "Explore the full dashboard immediately with 5 multilingual team meetings "
                "(Tanglish engineering sprints, Hinglish pricing sync, and security review)."
            )
            if st.button("Load 5 Example Meetings", type="primary", width="stretch"):
                load_samples.load_demo_meetings(with_bundled_notes=True)
                st.session_state["user_cleared_db"] = False
                st.rerun()
    with c2:
        with st.container(border=True):
            st.markdown("#### Upload Your Own Recording")
            st.write(
                "Copy `.env.example` to `.env`, add your `GNANI_API_KEY` and LLM key, "
                "or upload an audio recording / transcript JSON below."
            )
    st.divider()
    render_ingest_forms(key_prefix="empty")
    st.stop()


# ------------------------------------------------------------------ Main Dashboard
summary = db.get_dashboard_summary()
ui.render_header(summary, gnani_ok=gnani_ok, llm_status=llm_status)
ui.render_kpi_cards(summary)
st.write("")

tab_overview, tab_ask, tab_time, tab_meet, tab_manage = st.tabs(
    [
        "Overview",
        "Ask AI & Voice",
        "Action Board & Timeline",
        "Meetings & Transcripts",
        "Glossary & Ingestion",
    ]
)

scoped_meetings = [m for m in meetings if scope_mid is None or m["id"] == scope_mid]
scoped_items = db.get_all_items(scope_mid)
scoped_speakers = db.get_speaker_stats(scope_mid)


# ------------------------------------------------------------------ Tab 1: Overview
with tab_overview:
    top_keywords = db.get_top_keywords(scope_mid, limit=14)
    if top_keywords:
        st.markdown('<div class="vv-section-title">Topic & Entity Pulse</div>', unsafe_allow_html=True)
        ui.render_keyword_pulse(top_keywords)
        st.write("")

    ui.render_overview_charts(scoped_meetings, scoped_items, scoped_speakers)

    st.divider()
    col_dec, col_task = st.columns(2)
    with col_dec:
        st.markdown('<div class="vv-section-title">Decision Evolution</div>', unsafe_allow_html=True)
        decisions = [i for i in scoped_items if i["kind"] == "decision"]
        if decisions:
            for d in decisions[-6:]:
                st.markdown(
                    f"""
                    <div class="vv-tl-item">
                        <span class="vv-tl-dot"></span>
                        <div>
                            {ui.render_kind_badge("decision")}
                            {ui.render_priority_badge(d.get("priority"))}
                            <span class="vv-badge vv-badge-meta">{html.escape(d["meeting_date"])}</span>
                        </div>
                        <div style="margin-top:0.35rem;color:#F1F5F9;font-size:0.9rem;">{html.escape(d["text"])}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            st.info("No decisions extracted for this scope yet.")

    with col_task:
        st.markdown('<div class="vv-section-title">Priority Open Action Items</div>', unsafe_allow_html=True)
        prio_rank = {"high": 0, "medium": 1, "low": 2}
        open_tasks = sorted(
            [i for i in scoped_items if i["kind"] == "task" and i.get("status") != "done"],
            key=lambda x: (prio_rank.get((x.get("priority") or "medium").lower(), 1), x["meeting_date"]),
        )
        if open_tasks:
            for t in open_tasks[:6]:
                owner = t["owner"] or "Unassigned"
                due = t["deadline"] or "No deadline"
                st.markdown(
                    f"""
                    <div class="vv-card">
                        {ui.render_priority_badge(t.get("priority"))}
                        {ui.render_speaker_pill(owner)}
                        <span class="vv-badge vv-badge-meta">Due: {html.escape(due)}</span>
                        <div style="margin-top:0.42rem;color:#F1F5F9;font-size:0.9rem;">{html.escape(t["text"])}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            st.success("All extracted action items are completed.")

    st.divider()
    st.markdown('<div class="vv-section-title">Global Transcript Search</div>', unsafe_allow_html=True)
    sc1, sc2 = st.columns([3, 1])
    search_q = sc1.text_input(
        "Search across transcript lines",
        placeholder="Try: PostgreSQL, Razorpay, UPI, pricing, budget, November...",
        key="overview_search",
    )
    speaker_names = sorted({s["speaker"] for s in db.get_segments(scope_mid) if s["speaker"]})
    search_spk = sc2.selectbox("Speaker", ["All Speakers"] + speaker_names, key="overview_spk")
    if search_q.strip() or search_spk != "All Speakers":
        hits = db.search_segments(
            query=search_q,
            meeting_id=scope_mid,
            speaker=None if search_spk == "All Speakers" else search_spk,
        )
        st.caption(f"Showing {min(len(hits), 25)} of {len(hits)} matching transcript line(s).")
        for sg in hits[:25]:
            with st.container(border=True):
                who = ui.render_speaker_pill(sg["speaker"])
                st.markdown(
                    f"**{html.escape(sg['title'])}** · `{sg['date']}` · {db.fmt_time(sg['start'])} {who}",
                    unsafe_allow_html=True,
                )
                st.write(f"“{sg['text']}”")
                if sg.get("audio_path"):
                    ui.play_audio(sg["audio_path"], sg["start"])


# ------------------------------------------------------------------ Tab 2: Ask AI & Voice
with tab_ask:
    if not llm_status["configured"]:
        st.info(
            "Running in **Local Retrieval Mode** (glossary-aware keyword & commitment matching with verified citations). "
            "Add `GEMINI_API_KEY` or `ANTHROPIC_API_KEY` to `.env` anytime for full LLM synthesis."
        )

    st.markdown('<div class="vv-section-title">Suggested Questions</div>', unsafe_allow_html=True)
    q_cols = st.columns(len(STARTER_QUESTIONS))
    for idx, sq in enumerate(STARTER_QUESTIONS):
        if q_cols[idx].button(sq, key=f"starter_{idx}", width="stretch"):
            st.session_state["heard"] = None
            ask_and_store(sq)

    st.write("")
    ask_col, voice_col = st.columns([3, 2])
    with ask_col:
        with st.form("ask_text_form"):
            q_input = st.text_input(
                "Ask anything across all meetings",
                value=st.session_state.get("last_question", ""),
                placeholder="Why did we switch from MongoDB to PostgreSQL, and who suggested it?",
            )
            ask_btn = st.form_submit_button("Ask VoiceVault", type="primary")
        if ask_btn and q_input.strip():
            st.session_state["heard"] = None
            ask_and_store(q_input.strip())

    with voice_col:
        st.markdown("**Ask by Voice** (Tanglish, Hinglish, or English · max 30s)")
        if not gnani_ok:
            st.caption("Configure `GNANI_API_KEY` in `.env` to enable Prisma voice questions & Timbre replies.")
        recording = st.audio_input("Record your question", disabled=not gnani_ok)
        if recording is not None and gnani_ok:
            data = recording.getvalue()
            digest = hashlib.md5(data).hexdigest()
            if st.session_state.get("last_audio") != digest:
                st.session_state["last_audio"] = digest
                try:
                    with st.spinner("Listening (Gnani Prisma)..."):
                        heard = gv.transcribe(data)
                    st.session_state["heard"] = heard
                    ask_and_store(heard, via_voice=True)
                except Exception as exc:
                    st.session_state["heard"] = None
                    st.error(str(exc))

    if st.session_state.get("heard"):
        st.info(f"Heard: “{st.session_state['heard']}”")

    res = st.session_state.get("result")
    if res:
        by_id = {c["id"]: c for c in res["citations"]}
        rendered = re.sub(
            r"\[S(\d+)\]",
            lambda m: f" `[{tag(by_id[int(m.group(1))])}]`" if int(m.group(1)) in by_id else "",
            res["answer"],
        )
        ans_col, ev_col = st.columns([3, 2])
        with ans_col:
            with st.chat_message("user"):
                st.write(st.session_state.get("last_question", ""))
            with st.chat_message("assistant"):
                st.markdown(rendered)
                v_count = len(res["citations"])
                r_count = len(res["removed"])
                mode_label = "LLM Synthesis" if res.get("mode") == "llm" else "Local Retrieval"
                st.caption(
                    f"{mode_label} · {v_count} verified transcript citation(s)"
                    + (f" · {r_count} unverified citation(s) removed" if r_count else "")
                )

                reply = st.session_state.get("voice_reply")
                if reply:
                    once = st.session_state.pop("autoplay_once", False)
                    try:
                        st.audio(reply, format="audio/mpeg", autoplay=once)
                    except TypeError:
                        st.audio(reply, format="audio/mpeg")
                else:
                    st.button(
                        "Speak Answer (Gnani Timbre)",
                        on_click=make_voice_reply,
                        disabled=not gnani_ok,
                    )
                if st.session_state.get("voice_error"):
                    st.warning(st.session_state["voice_error"])

        with ev_col:
            st.markdown('<div class="vv-section-title">Supporting Evidence</div>', unsafe_allow_html=True)
            if not res["citations"]:
                st.caption("No transcript lines were cited for this answer.")
            for c in res["citations"]:
                who = ui.render_speaker_pill(c["speaker"])
                st.markdown(
                    f"""
                    <div class="vv-evidence">
                        <div style="font-size:0.82rem;color:#94A3B8;margin-bottom:0.35rem;">
                            <strong>{html.escape(c["title"])}</strong> · {html.escape(c["date"])} · {db.fmt_time(c["start"])}
                            {who}
                        </div>
                        <div style="color:#F8FAFC;">“{html.escape(c["text"])}”</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                ui.play_audio(c.get("audio_path"), c["start"])

    history = st.session_state.get("qa_history") or []
    if len(history) > 1:
        with st.expander(f"Conversation History ({len(history) - 1})"):
            if st.button("Clear History", key="clear_qa"):
                st.session_state["qa_history"] = history[:1]
                st.rerun()
            for h in history[1:]:
                with st.chat_message("user"):
                    st.write(h["question"])
                with st.chat_message("assistant"):
                    st.write(h["result"]["answer"])


# ------------------------------------------------------------------ Tab 3: Action Board & Timeline
with tab_time:
    with st.expander("+ Add Manual Action Item, Decision, or Question", expanded=False):
        with st.form("manual_item_form", clear_on_submit=True):
            mc1, mc2, mc3, mc4 = st.columns([2, 1, 1, 1])
            m_mid = mc1.selectbox(
                "Meeting",
                [m["id"] for m in meetings],
                format_func=lambda mid: f"{next(x['date'] for x in meetings if x['id'] == mid)} · {next(x['title'] for x in meetings if x['id'] == mid)}",
            )
            m_kind = mc2.selectbox("Type", ["task", "decision", "question"], format_func=str.title)
            m_prio = mc3.selectbox("Priority", ["high", "medium", "low"], index=1, format_func=str.upper)
            m_owner = mc4.text_input("Owner", placeholder="Priya")
            mc5, mc6 = st.columns([3, 1])
            m_text = mc5.text_input("Description", placeholder="Follow up with Finance on annual discount")
            m_due = mc6.text_input("Deadline", placeholder="Monday")
            if st.form_submit_button("Add Item", type="primary"):
                if not m_text.strip():
                    st.error("Please enter a description.")
                else:
                    db.add_manual_item(m_mid, m_kind, m_text, m_owner, m_due, m_prio)
                    st.rerun()

    KINDS = {"Decisions": "decision", "Tasks": "task", "Open questions": "question"}
    f1, f2, f3, f4, f5 = st.columns([1.8, 1, 0.9, 0.9, 1.4])
    shown = f1.multiselect("Item types", list(KINDS), default=list(KINDS))
    owners = sorted({i["owner"] for i in scoped_items if i.get("owner")})
    owner_filter = f2.selectbox("Owner", ["All Owners", "Unassigned"] + owners)
    prio_filter = f3.selectbox("Priority", ["All", "High", "Medium", "Low"])
    status_filter = f4.selectbox("Status", ["All", "Open", "Done"])
    item_query = f5.text_input("Filter text", placeholder="e.g. PostgreSQL, UPI")

    wanted = {KINDS[k] for k in shown}
    filtered_items = []
    for it in scoped_items:
        if it["kind"] not in wanted:
            continue
        if owner_filter == "Unassigned" and it.get("owner"):
            continue
        if owner_filter not in ("All Owners", "Unassigned") and it.get("owner") != owner_filter:
            continue
        if prio_filter != "All" and (it.get("priority") or "medium").lower() != prio_filter.lower():
            continue
        if status_filter == "Open" and it.get("status") == "done":
            continue
        if status_filter == "Done" and it.get("status") != "done":
            continue
        if item_query.strip() and item_query.strip().lower() not in it["text"].lower():
            continue
        filtered_items.append(it)

    view_mode = st.radio(
        "View Mode",
        ["Action Board (Kanban)", "Chronological Timeline", "Data Table & Export"],
        horizontal=True,
        label_visibility="collapsed",
    )

    all_segs = {s["id"]: s for s in db.get_segments()}

    if view_mode == "Action Board (Kanban)":
        k_open, k_q, k_done = st.columns(3)
        open_tasks = [i for i in filtered_items if i["kind"] == "task" and i.get("status") != "done"]
        open_qs = [i for i in filtered_items if i["kind"] == "question" and i.get("status") != "done"]
        done_items = [i for i in filtered_items if i.get("status") == "done"]

        with k_open:
            st.markdown(f"##### Open Action Items ({len(open_tasks)})")
            if not open_tasks:
                st.caption("No open action items.")
            for it in open_tasks:
                with st.container(border=True):
                    badges = ui.render_priority_badge(it.get("priority"))
                    if it.get("owner"):
                        badges += ui.render_speaker_pill(it["owner"])
                    if it.get("deadline"):
                        badges += f'<span class="vv-badge vv-badge-meta">Due: {html.escape(it["deadline"])}</span>'
                    st.markdown(badges, unsafe_allow_html=True)
                    st.write(it["text"])
                    st.caption(f"{it['meeting_date']} · {it['meeting_title']}")
                    if st.button("Mark Done", key=f"kb_done_{it['id']}", width="stretch"):
                        db.set_item_status(it["id"], "done")
                        st.rerun()

        with k_q:
            st.markdown(f"##### Open Questions ({len(open_qs)})")
            if not open_qs:
                st.caption("No unresolved questions.")
            for it in open_qs:
                with st.container(border=True):
                    st.markdown(
                        ui.render_kind_badge("question") + ui.render_priority_badge(it.get("priority")),
                        unsafe_allow_html=True,
                    )
                    st.write(it["text"])
                    st.caption(f"{it['meeting_date']} · {it['meeting_title']}")
                    if st.button("Resolve", key=f"kb_res_{it['id']}", width="stretch"):
                        db.set_item_status(it["id"], "done")
                        st.rerun()

        with k_done:
            st.markdown(f"##### Completed & Resolved ({len(done_items)})")
            if not done_items:
                st.caption("Completed items appear here.")
            for it in done_items:
                with st.container(border=True):
                    st.markdown(
                        ui.render_kind_badge(it["kind"]) + '<span class="vv-badge vv-badge-done">Done</span>',
                        unsafe_allow_html=True,
                    )
                    st.markdown(f"~~{it['text']}~~")
                    st.caption(f"{it['meeting_date']} · {it['meeting_title']}")
                    if st.button("Reopen", key=f"kb_reopen_{it['id']}", width="stretch"):
                        db.set_item_status(it["id"], "open")
                        st.rerun()

    elif view_mode == "Chronological Timeline":
        if not filtered_items:
            st.info("No commitments match the current filters.")
        for m in scoped_meetings:
            m_items = [i for i in filtered_items if i["meeting_id"] == m["id"]]
            if not m_items:
                continue
            st.markdown(f"#### {m['date']} · {m['title']}")
            for it in m_items:
                row_c1, row_c2 = st.columns([0.5, 9.5])
                is_done = it.get("status") == "done"
                checked = row_c1.checkbox(
                    "Done",
                    value=is_done,
                    key=f"tl_done_{it['id']}",
                    label_visibility="collapsed",
                    help="Mark item completed / open",
                )
                if checked != is_done:
                    db.set_item_status(it["id"], "done" if checked else "open")
                    st.rerun()

                badges = ui.render_kind_badge(it["kind"]) + ui.render_priority_badge(it.get("priority"))
                if it.get("owner"):
                    badges += ui.render_speaker_pill(it["owner"])
                if it.get("deadline"):
                    badges += f'<span class="vv-badge vv-badge-meta">Due: {html.escape(it["deadline"])}</span>'
                if is_done:
                    badges += '<span class="vv-badge vv-badge-done">Done</span>'

                row_c2.markdown(
                    f"""
                    <div class="vv-tl-item">
                        <span class="vv-tl-dot"></span>
                        <div>{badges}</div>
                        <div style="margin-top:0.35rem;color:{'#94A3B8' if is_done else '#F8FAFC'};
                        {'text-decoration:line-through;' if is_done else ''}">{html.escape(it['text'])}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                proof = [all_segs[i] for i in it["seg_ids"] if i in all_segs][:2]
                if proof:
                    with row_c2.expander("Transcript & audio proof"):
                        for sg in proof:
                            who = f"**{sg['speaker']}:** " if sg["speaker"] else ""
                            st.write(f"{db.fmt_time(sg['start'])} · {who}“{sg['text']}”")
                            ui.play_audio(m.get("audio_path"), sg["start"])

    else:
        if filtered_items:
            export_df = pd.DataFrame(
                [
                    {
                        "Date": i["meeting_date"],
                        "Meeting": i["meeting_title"],
                        "Type": i["kind"].title(),
                        "Priority": (i.get("priority") or "medium").upper(),
                        "Item": i["text"],
                        "Owner": i["owner"] or "-",
                        "Deadline": i["deadline"] or "-",
                        "Status": i.get("status", "open").title(),
                    }
                    for i in filtered_items
                ]
            )
            t_head, t_exp = st.columns([4, 1])
            t_head.markdown(f"##### Commitments ({len(filtered_items)})")
            csv_buf = io.StringIO()
            export_df.to_csv(csv_buf, index=False)
            t_exp.download_button(
                "Export CSV",
                data=csv_buf.getvalue(),
                file_name="voicevault_commitments.csv",
                mime="text/csv",
                width="stretch",
            )
            st.dataframe(export_df, hide_index=True, width="stretch")
        else:
            st.info("No commitments match the current filters.")


# ------------------------------------------------------------------ Tab 4: Meetings & Transcripts
with tab_meet:
    labels = {m["id"]: f"{m['date']} · {m['title']}" for m in meetings}
    default_idx = 0
    meeting_ids = list(labels)
    if scope_mid in meeting_ids:
        default_idx = meeting_ids.index(scope_mid)

    sel_col, act1, act2 = st.columns([3, 1, 1])
    mid = sel_col.selectbox(
        "Select Meeting",
        meeting_ids,
        index=default_idx,
        format_func=lambda i: labels[i],
    )
    m = db.get_meeting(mid)
    segs = db.get_segments(mid)
    seg_by_id = {s["id"]: s for s in segs}
    pos_key = f"pos_{mid}"

    if act1.button("Re-extract AI Notes", key=f"reex_{mid}", width="stretch"):
        with st.spinner("Re-extracting meeting intelligence..."):
            try:
                extract_mod.extract_meeting(mid)
                st.rerun()
            except Exception as exc:
                st.error(f"Extraction failed: {exc}")

    if act2.button("Delete Meeting", key=f"del_ask_{mid}", width="stretch"):
        st.session_state[f"confirm_del_{mid}"] = True

    if st.session_state.get(f"confirm_del_{mid}"):
        dc1, dc2, _ = st.columns([1.2, 1, 3])
        if dc1.button("Confirm Delete", type="primary", key=f"del_yes_{mid}"):
            db.delete_meeting(mid)
            st.session_state.pop(f"confirm_del_{mid}", None)
            if not db.list_meetings():
                st.session_state["user_cleared_db"] = True
            st.rerun()
        if dc2.button("Cancel", key=f"del_no_{mid}"):
            st.session_state.pop(f"confirm_del_{mid}", None)
            st.rerun()

    speakers_in_meeting = sorted({s["speaker"] for s in segs if s["speaker"]})
    dur_str = db.fmt_duration(m["duration"]) if m.get("duration") else "—"
    st.markdown(
        f"**{m['title']}** · `{m['date']}` · Language: `{m.get('language') or 'en-IN'}` · "
        f"Duration: `{dur_str}` · {len(segs)} segments"
    )

    with st.container(border=True):
        mom_c1, mom_c2, mom_c3 = st.columns([3, 1, 1])
        mom_c1.markdown("##### Executive Brief & Shareable Minutes")
        if mom_c2.button("Generate Brief", key=f"sum_{mid}", width="stretch"):
            with st.spinner("Building meeting brief..."):
                try:
                    extract_mod.summarize_meeting(mid, force=True)
                    st.rerun()
                except Exception as exc:
                    st.error(f"Summary failed: {exc}")
        mom_md = extract_mod.build_shareable_minutes(mid)
        mom_c3.download_button(
            "Download MoM (.md)",
            data=mom_md,
            file_name=f"{m['date']}_{re.sub(r'[^a-zA-Z0-9_-]+', '_', m['title'])}.md",
            mime="text/markdown",
            width="stretch",
        )
        if m.get("summary"):
            st.write(m["summary"])
        else:
            st.caption("Click Generate Brief to create a concise summary, or copy/download the Markdown minutes below.")
        with st.expander("Copy Markdown Minutes (Slack / Notion ready)"):
            st.code(mom_md, language="markdown")

    current_pos = st.session_state.get(pos_key, 0)
    if m.get("audio_path") and os.path.exists(m["audio_path"]):
        st.caption(f"Audio player position: `{db.fmt_time(current_pos)}` — click any timestamp to jump.")
        ui.play_audio(m["audio_path"], current_pos)
    else:
        st.caption("No audio recording attached to this sample/transcript-only meeting.")

    left, right = st.columns([3, 2])
    with left:
        st.markdown("##### Transcript")
        tf1, tf2 = st.columns([2, 1])
        m_search = tf1.text_input("Search inside meeting", placeholder="Filter lines...", key=f"ms_{mid}")
        m_spk = tf2.selectbox("Speaker", ["All"] + speakers_in_meeting, key=f"mspk_{mid}")

        filtered_segs = [
            s
            for s in segs
            if (m_spk == "All" or s["speaker"] == m_spk)
            and (not m_search.strip() or m_search.strip().lower() in s["text"].lower())
        ]
        for s in filtered_segs:
            c1, c2 = st.columns([1.15, 6.85])
            c1.button(
                f"▶ {db.fmt_time(s['start'])}",
                key=f"seg_{s['id']}",
                on_click=set_pos,
                args=(pos_key, s["start"]),
                width="stretch",
            )
            pill = ui.render_speaker_pill(s["speaker"])
            c2.markdown(
                f'<div class="vv-utterance">{pill} <span style="color:#E2E8F0;">{html.escape(s["text"])}</span></div>',
                unsafe_allow_html=True,
            )

    with right:
        st.markdown("##### Decisions, Tasks & Questions")
        items = db.get_items(mid)
        if not items:
            st.info("No notes extracted for this meeting yet.")
            if st.button("Extract with AI", type="primary", key=f"ex_{mid}"):
                with st.spinner("Reading the meeting..."):
                    try:
                        extract_mod.extract_meeting(mid)
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Extraction failed: {exc}")

        for kind, heading in (
            ("decision", "Decisions"),
            ("task", "Action Items"),
            ("question", "Open Questions"),
        ):
            group = [i for i in items if i["kind"] == kind]
            if not group:
                continue
            st.markdown(f"**{heading} ({len(group)})**")
            for it in group:
                with st.container(border=True):
                    ic1, ic2 = st.columns([0.8, 9.2])
                    is_done = it.get("status") == "done"
                    checked = ic1.checkbox(
                        "Done",
                        value=is_done,
                        key=f"mt_done_{it['id']}",
                        label_visibility="collapsed",
                    )
                    if checked != is_done:
                        db.set_item_status(it["id"], "done" if checked else "open")
                        st.rerun()
                    meta = []
                    if it.get("owner"):
                        meta.append(f"owner: {it['owner']}")
                    if it.get("deadline"):
                        meta.append(f"due: {it['deadline']}")
                    suffix = f"  \n*({', '.join(meta)})*" if meta else ""
                    ic2.markdown(
                        ui.render_priority_badge(it.get("priority")),
                        unsafe_allow_html=True,
                    )
                    ic2.markdown(f"{'~~' if is_done else ''}{it['text']}{'~~' if is_done else ''}{suffix}")
                    valid_sids = [sid for sid in it["seg_ids"] if sid in seg_by_id]
                    if valid_sids:
                        btn_cols = st.columns(min(len(valid_sids), 3))
                        for b_idx, sid in enumerate(valid_sids):
                            btn_cols[b_idx % 3].button(
                                f"▶ {db.fmt_time(seg_by_id[sid]['start'])}",
                                key=f"it_{it['id']}_{sid}",
                                on_click=set_pos,
                                args=(pos_key, seg_by_id[sid]["start"]),
                            )


# ------------------------------------------------------------------ Tab 5: Glossary & Ingestion
with tab_manage:
    st.markdown("##### Team Glossary & ASR Auto-Normalization")
    st.caption(
        "Map split or misheard code-mixed ASR terms (e.g. `post gress ql` → `PostgreSQL`, `you pee eye` → `UPI`) "
        "to normalize stored transcripts and generate Gnani `--bias` word lists."
    )

    g_col1, g_col2 = st.columns([2, 1])
    with g_col1:
        glossary = db.list_glossary()
        if glossary:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "ID": g["id"],
                            "Spoken / ASR Form": g["spoken_form"],
                            "Canonical Term": g["canonical_form"],
                            "Category": g["category"],
                        }
                        for g in glossary
                    ]
                ),
                hide_index=True,
                width="stretch",
            )
        act_g1, act_g2 = st.columns(2)
        if act_g1.button("Normalize Stored Transcripts", type="primary", width="stretch", key="norm_btn"):
            changed = db.normalize_transcripts_with_glossary()
            st.success(f"Normalized {changed} transcript segment(s) using glossary rules.")
        bias_words = sorted({g["canonical_form"] for g in glossary if g["canonical_form"].isalpha()})
        act_g2.text_input("Gnani `--bias` list", value=",".join(bias_words), disabled=True)

    with g_col2:
        with st.form("glossary_add_form", clear_on_submit=True):
            st.markdown("**Add / Update Rule**")
            sp = st.text_input("Spoken / ASR form", placeholder="mongo db")
            ca = st.text_input("Canonical term", placeholder="MongoDB")
            cat = st.selectbox("Category", ["Database", "Payments", "Architecture", "Team", "Product"])
            if st.form_submit_button("Save Glossary Rule", width="stretch"):
                try:
                    db.upsert_glossary_term(sp, ca, cat)
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

        if glossary:
            del_id = st.selectbox(
                "Remove rule",
                [g["id"] for g in glossary],
                format_func=lambda gid: f"{next(x['spoken_form'] for x in glossary if x['id'] == gid)} -> {next(x['canonical_form'] for x in glossary if x['id'] == gid)}",
            )
            if st.button("Delete Selected Rule", width="stretch", key="del_gloss"):
                db.delete_glossary_term(del_id)
                st.rerun()

    st.divider()
    render_ingest_forms(key_prefix="manage")
    st.divider()
    st.markdown("##### Stored Meetings")
    rows = []
    for m in meetings:
        m_items = db.get_items(m["id"])
        m_segs = db.get_segments(m["id"])
        rows.append(
            {
                "ID": m["id"],
                "Date": m["date"],
                "Title": m["title"],
                "Language": m.get("language") or "-",
                "Duration": db.fmt_duration(m["duration"]) if m.get("duration") else "-",
                "Segments": len(m_segs),
                "Items": len(m_items),
                "Audio": "Attached" if (m.get("audio_path") and os.path.exists(m["audio_path"])) else "Transcript only",
            }
        )
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
