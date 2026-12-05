"""UI design system, KPI cards, topic pulse, and Altair visualizations for VoiceVault."""
import html
import os

import altair as alt
import pandas as pd
import streamlit as st

import db

MIME = {
    ".m4a": "audio/mp4",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".ogg": "audio/ogg",
    ".flac": "audio/flac",
    ".aac": "audio/aac",
}

SPEAKER_PALETTE = [
    "#6366F1",  # indigo
    "#06B6D4",  # cyan
    "#10B981",  # emerald
    "#F59E0B",  # amber
    "#EC4899",  # pink
    "#8B5CF6",  # violet
]


def speaker_color(name):
    if not name:
        return "#64748B"
    idx = sum(ord(ch) for ch in name) % len(SPEAKER_PALETTE)
    return SPEAKER_PALETTE[idx]


@st.cache_data
def load_audio(path):
    with open(path, "rb") as f:
        return f.read()


def play_audio(path, start=0, empty_label="Audio file not attached for this meeting."):
    if path and os.path.exists(path):
        mime = MIME.get(os.path.splitext(path)[1].lower(), "audio/wav")
        st.audio(load_audio(path), format=mime, start_time=int(start or 0))
    else:
        st.caption(f"🔇 {empty_label}")


def inject_styles():
    st.markdown(
        """
        <style>
        .block-container {
            padding-top: 1.25rem;
            padding-bottom: 3rem;
            max-width: 1420px;
        }
        /* Modern tab bar */
        .stTabs [data-baseweb="tab-list"] {
            gap: 0.4rem;
            background: rgba(15, 23, 42, 0.72);
            padding: 0.35rem;
            border-radius: 12px;
            border: 1px solid rgba(148, 163, 184, 0.14);
        }
        .stTabs [data-baseweb="tab"] {
            border-radius: 9px;
            padding: 0.45rem 0.95rem;
            font-weight: 600;
            font-size: 0.9rem;
            color: #94A3B8;
        }
        .stTabs [aria-selected="true"] {
            background: linear-gradient(135deg, rgba(99, 102, 241, 0.25), rgba(6, 182, 212, 0.18)) !important;
            color: #F8FAFC !important;
            border: 1px solid rgba(99, 102, 241, 0.4) !important;
        }
        /* Hero header */
        .vv-hero {
            background:
                radial-gradient(circle at 88% 20%, rgba(6, 182, 212, 0.16), transparent 45%),
                linear-gradient(135deg, rgba(99, 102, 241, 0.18) 0%, rgba(15, 23, 42, 0.92) 70%);
            border: 1px solid rgba(99, 102, 241, 0.32);
            border-radius: 16px;
            padding: 1.25rem 1.5rem;
            margin-bottom: 1rem;
            box-shadow: 0 12px 32px rgba(2, 6, 23, 0.45);
        }
        .vv-hero-row {
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            align-items: center;
            gap: 0.8rem;
        }
        .vv-hero-title {
            font-size: 1.7rem;
            font-weight: 700;
            letter-spacing: -0.025em;
            color: #F8FAFC;
            margin: 0;
            line-height: 1.2;
        }
        .vv-hero-sub {
            color: #94A3B8;
            font-size: 0.92rem;
            margin-top: 0.35rem;
            margin-bottom: 0;
        }
        .vv-pill-row {
            display: flex;
            flex-wrap: wrap;
            gap: 0.45rem;
            align-items: center;
        }
        .vv-status-pill {
            display: inline-flex;
            align-items: center;
            gap: 0.35rem;
            padding: 0.26rem 0.7rem;
            border-radius: 999px;
            font-size: 0.76rem;
            font-weight: 600;
            background: rgba(15, 23, 42, 0.78);
            border: 1px solid rgba(148, 163, 184, 0.24);
            color: #CBD5E1;
        }
        /* KPI cards */
        .vv-kpi {
            background: linear-gradient(180deg, rgba(17, 24, 39, 0.96) 0%, rgba(15, 23, 42, 0.92) 100%);
            border: 1px solid rgba(148, 163, 184, 0.16);
            border-top: 3px solid var(--accent, #6366F1);
            border-radius: 13px;
            padding: 0.95rem 1.05rem;
            height: 100%;
            transition: transform 0.15s ease, border-color 0.15s ease;
        }
        .vv-kpi:hover {
            transform: translateY(-2px);
            border-color: rgba(99, 102, 241, 0.42);
        }
        .vv-kpi-label {
            font-size: 0.71rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.07em;
            color: #94A3B8;
            margin-bottom: 0.32rem;
        }
        .vv-kpi-value {
            font-size: 1.65rem;
            font-weight: 700;
            color: #F8FAFC;
            line-height: 1.15;
        }
        .vv-kpi-sub {
            font-size: 0.77rem;
            color: #64748B;
            margin-top: 0.3rem;
        }
        /* Badges & cards */
        .vv-badge {
            display: inline-block;
            padding: 0.16rem 0.56rem;
            border-radius: 999px;
            font-size: 0.72rem;
            font-weight: 600;
            margin-right: 0.35rem;
            vertical-align: middle;
        }
        .vv-badge-decision {
            background: rgba(16, 185, 129, 0.16);
            color: #34D399;
            border: 1px solid rgba(16, 185, 129, 0.36);
        }
        .vv-badge-task {
            background: rgba(99, 102, 241, 0.18);
            color: #A5B4FC;
            border: 1px solid rgba(99, 102, 241, 0.38);
        }
        .vv-badge-question {
            background: rgba(245, 158, 11, 0.16);
            color: #FBBF24;
            border: 1px solid rgba(245, 158, 11, 0.36);
        }
        .vv-badge-done {
            background: rgba(34, 197, 94, 0.15);
            color: #86EFAC;
            border: 1px solid rgba(34, 197, 94, 0.34);
        }
        .vv-badge-meta {
            background: rgba(148, 163, 184, 0.12);
            color: #CBD5E1;
            border: 1px solid rgba(148, 163, 184, 0.24);
        }
        .vv-card {
            background: rgba(15, 23, 42, 0.88);
            border: 1px solid rgba(148, 163, 184, 0.15);
            border-radius: 12px;
            padding: 0.9rem 1.05rem;
            margin-bottom: 0.6rem;
            transition: border-color 0.15s ease;
        }
        .vv-card:hover {
            border-color: rgba(99, 102, 241, 0.36);
        }
        .vv-evidence {
            background: #0B1222;
            border: 1px solid #1E293B;
            border-left: 3px solid #6366F1;
            border-radius: 10px;
            padding: 0.85rem 1rem;
            margin-bottom: 0.55rem;
        }
        /* Speaker bubble row */
        .vv-utterance {
            background: rgba(15, 23, 42, 0.78);
            border: 1px solid rgba(148, 163, 184, 0.14);
            border-radius: 11px;
            padding: 0.65rem 0.85rem;
            margin-bottom: 0.45rem;
        }
        .vv-avatar {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 22px;
            height: 22px;
            border-radius: 999px;
            font-size: 0.72rem;
            font-weight: 700;
            color: #FFFFFF;
            margin-right: 0.45rem;
            vertical-align: middle;
        }
        /* Keyword pulse chips */
        .vv-chip-wrap {
            display: flex;
            flex-wrap: wrap;
            gap: 0.45rem;
            margin-top: 0.35rem;
            margin-bottom: 0.5rem;
        }
        .vv-chip {
            display: inline-flex;
            align-items: center;
            gap: 0.4rem;
            padding: 0.32rem 0.72rem;
            border-radius: 999px;
            background: rgba(99, 102, 241, 0.12);
            border: 1px solid rgba(99, 102, 241, 0.28);
            color: #E2E8F0;
            font-size: 0.8rem;
            font-weight: 500;
        }
        .vv-chip-cnt {
            background: rgba(99, 102, 241, 0.32);
            color: #C7D2FE;
            padding: 0.05rem 0.4rem;
            border-radius: 999px;
            font-size: 0.7rem;
            font-weight: 700;
        }
        /* Vertical timeline rail */
        .vv-tl-item {
            position: relative;
            padding-left: 1.25rem;
            border-left: 2px solid rgba(99, 102, 241, 0.35);
            margin-left: 0.4rem;
            padding-bottom: 0.75rem;
        }
        .vv-tl-dot {
            position: absolute;
            left: -6px;
            top: 0.45rem;
            width: 10px;
            height: 10px;
            border-radius: 999px;
            background: #6366F1;
            box-shadow: 0 0 0 3px rgba(99, 102, 241, 0.22);
        }
        .vv-status-ok { color: #34D399; font-weight: 600; font-size: 0.82rem; }
        .vv-status-warn { color: #FBBF24; font-weight: 600; font-size: 0.82rem; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_header(summary, gnani_ok=False, llm_status=None):
    llm_status = llm_status or {}
    speech_pill = (
        '<span class="vv-status-pill">🟢 Gnani Speech Ready</span>'
        if gnani_ok
        else '<span class="vv-status-pill">🟡 Gnani Key Unset</span>'
    )
    llm_pill = (
        f'<span class="vv-status-pill">🟢 LLM: {html.escape(llm_status.get("provider", "ready"))}</span>'
        if llm_status.get("configured")
        else '<span class="vv-status-pill">🟡 Demo Mode (No LLM Key)</span>'
    )
    pct = int(round(100 * summary["tasks_done"] / summary["tasks"])) if summary["tasks"] else 0
    progress_pill = f'<span class="vv-status-pill">⚡ {pct}% Tasks Done</span>'
    st.markdown(
        f"""
        <div class="vv-hero">
            <div class="vv-hero-row">
                <div>
                    <p class="vv-hero-title">🎙️ VoiceVault Intelligence Dashboard</p>
                    <p class="vv-hero-sub">
                        Code-mixed meeting memory (Tanglish · Hinglish · English) —
                        {summary['meetings']} meetings · {db.fmt_duration(summary['total_duration'])} audio ·
                        {summary['segments']} verified lines
                    </p>
                </div>
                <div class="vv-pill-row">
                    {speech_pill}
                    {llm_pill}
                    {progress_pill}
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_cards(summary):
    cols = st.columns(5)
    done_pct = (
        f"{int(round(100 * summary['tasks_done'] / summary['tasks']))}% completed"
        if summary["tasks"]
        else "No tasks yet"
    )
    cards = [
        ("Meetings", str(summary["meetings"]), f"{summary['speakers']} identified speakers", "#6366F1"),
        ("Audio Indexed", db.fmt_duration(summary["total_duration"]), f"{summary['segments']} transcript lines", "#06B6D4"),
        ("Decisions", str(summary["decisions"]), "Verified from transcripts", "#10B981"),
        ("Action Items", str(summary["tasks"]), f"{summary['tasks_done']} done · {done_pct}", "#8B5CF6"),
        ("Open Questions", str(summary["questions"]), "Unresolved items tracked", "#F59E0B"),
    ]
    for col, (label, val, sub, accent) in zip(cols, cards):
        col.markdown(
            f"""
            <div class="vv-kpi" style="--accent:{accent};">
                <div class="vv-kpi-label">{html.escape(label)}</div>
                <div class="vv-kpi-value">{html.escape(val)}</div>
                <div class="vv-kpi-sub">{html.escape(sub)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_speaker_pill(speaker):
    if not speaker:
        return ""
    color = speaker_color(speaker)
    safe = html.escape(speaker)
    initial = html.escape(speaker.strip()[0].upper())
    return (
        f'<span class="vv-avatar" style="background:{color};">{initial}</span>'
        f'<span class="vv-badge" style="background:{color}22;color:{color};'
        f'border:1px solid {color}55;">{safe}</span>'
    )


def render_kind_badge(kind):
    labels = {
        "decision": ("vv-badge-decision", "Decision"),
        "task": ("vv-badge-task", "Action Item"),
        "question": ("vv-badge-question", "Open Question"),
    }
    cls, text = labels.get(kind, ("vv-badge-meta", kind.title()))
    return f'<span class="vv-badge {cls}">{text}</span>'


def render_keyword_pulse(keywords):
    if not keywords:
        return
    chips = "".join(
        f'<span class="vv-chip">{html.escape(k["term"])}<span class="vv-chip-cnt">{k["count"]}</span></span>'
        for k in keywords
    )
    st.markdown(f'<div class="vv-chip-wrap">{chips}</div>', unsafe_allow_html=True)


def render_overview_charts(meetings, items, speaker_stats):
    col_a, col_b = st.columns(2)

    with col_a:
        st.markdown("##### 📊 Extracted Insights by Meeting")
        if meetings and items:
            kind_label = {"decision": "Decision", "task": "Task", "question": "Open Question"}
            rows = []
            for m in meetings:
                m_items = [i for i in items if i["meeting_id"] == m["id"]]
                for k in ("decision", "task", "question"):
                    rows.append(
                        {
                            "Meeting": f"{m['date']} · {m['title'][:22]}",
                            "Date": m["date"],
                            "Type": kind_label[k],
                            "Count": sum(1 for i in m_items if i["kind"] == k),
                        }
                    )
            df = pd.DataFrame(rows)
            chart = (
                alt.Chart(df)
                .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                .encode(
                    x=alt.X("Meeting:N", sort=alt.SortField("Date"), title=None, axis=alt.Axis(labelAngle=-15)),
                    y=alt.Y("Count:Q", title="Items", axis=alt.Axis(tickMinStep=1)),
                    color=alt.Color(
                        "Type:N",
                        scale=alt.Scale(
                            domain=["Decision", "Task", "Open Question"],
                            range=["#10B981", "#6366F1", "#F59E0B"],
                        ),
                        legend=alt.Legend(orient="bottom", title=None),
                    ),
                    tooltip=["Meeting", "Type", "Count"],
                )
                .properties(height=270)
            )
            st.altair_chart(chart, width="stretch")
        else:
            st.info("Extract meeting notes to view per-meeting insight charts.")

    with col_b:
        st.markdown("##### 👥 Action Items by Owner")
        tasks = [i for i in items if i["kind"] == "task"]
        if tasks:
            t_rows = [
                {
                    "Owner": t["owner"] or "Unassigned",
                    "Status": "Done" if t.get("status") == "done" else "Open",
                }
                for t in tasks
            ]
            df_t = pd.DataFrame(t_rows).groupby(["Owner", "Status"]).size().reset_index(name="Count")
            chart_t = (
                alt.Chart(df_t)
                .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
                .encode(
                    y=alt.Y("Owner:N", sort="-x", title=None),
                    x=alt.X("Count:Q", title="Tasks", axis=alt.Axis(tickMinStep=1)),
                    color=alt.Color(
                        "Status:N",
                        scale=alt.Scale(domain=["Open", "Done"], range=["#6366F1", "#10B981"]),
                        legend=alt.Legend(orient="bottom", title=None),
                    ),
                    tooltip=["Owner", "Status", "Count"],
                )
                .properties(height=270)
            )
            st.altair_chart(chart_t, width="stretch")
        else:
            st.info("No action items extracted yet.")

    if speaker_stats:
        st.markdown("##### 🗣️ Speaker Participation & Talk Share")
        df_s = pd.DataFrame(speaker_stats)
        total_sec = float(df_s["seconds"].sum() or 0)
        df_s["Share (%)"] = (
            (100.0 * df_s["seconds"] / total_sec).round(1) if total_sec > 0 else 0.0
        )
        c1, c2, c3 = st.columns([2, 1.2, 1.3])
        with c1:
            chart_s = (
                alt.Chart(df_s)
                .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
                .encode(
                    y=alt.Y("speaker:N", sort="-x", title=None),
                    x=alt.X("seconds:Q", title="Speaking Time (seconds)"),
                    color=alt.Color("speaker:N", legend=None, scale=alt.Scale(range=SPEAKER_PALETTE)),
                    tooltip=[
                        alt.Tooltip("speaker:N", title="Speaker"),
                        alt.Tooltip("utterances:Q", title="Turns"),
                        alt.Tooltip("seconds:Q", title="Seconds", format=".1f"),
                        alt.Tooltip("Share (%):Q", title="Share %", format=".1f"),
                    ],
                )
                .properties(height=180)
            )
            st.altair_chart(chart_s, width="stretch")
        with c2:
            donut = (
                alt.Chart(df_s)
                .mark_arc(innerRadius=42, outerRadius=72)
                .encode(
                    theta=alt.Theta("seconds:Q"),
                    color=alt.Color(
                        "speaker:N",
                        scale=alt.Scale(range=SPEAKER_PALETTE),
                        legend=alt.Legend(orient="bottom", title=None),
                    ),
                    tooltip=["speaker", "utterances", "Share (%)"],
                )
                .properties(height=180)
            )
            st.altair_chart(donut, width="stretch")
        with c3:
            disp = df_s[["speaker", "utterances", "seconds", "Share (%)"]].copy()
            disp["seconds"] = disp["seconds"].map(lambda x: db.fmt_duration(x))
            disp.columns = ["Speaker", "Turns", "Talk Time", "Share %"]
            st.dataframe(disp, hide_index=True, width="stretch")
