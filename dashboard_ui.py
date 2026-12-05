"""Executive UI design system, KPI cards, topic pulse, and Altair charts for VoiceVault."""
import html
import os

import altair as alt
import pandas as pd
import streamlit as st

import db

UI_VERSION = "2026.12.v3"

MIME = {
    ".m4a": "audio/mp4",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".ogg": "audio/ogg",
    ".flac": "audio/flac",
    ".aac": "audio/aac",
}

SPEAKER_PALETTE = [
    "#4F46E5",  # indigo
    "#0EA5E9",  # sky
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


def play_audio(path, start=0, empty_label="No audio recording attached to this sample transcript."):
    if path and os.path.exists(path):
        mime = MIME.get(os.path.splitext(path)[1].lower(), "audio/wav")
        st.audio(load_audio(path), format=mime, start_time=int(start or 0))
    else:
        st.caption(empty_label)


def inject_styles():
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

        html, body, [class*="css"] {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
        }
        .block-container {
            padding-top: 1.15rem;
            padding-bottom: 3rem;
            max-width: 1440px;
        }
        /* Clean Sidebar */
        section[data-testid="stSidebar"] {
            background: #0B111E;
            border-right: 1px solid rgba(148, 163, 184, 0.12);
        }
        .vv-brand {
            display: flex;
            align-items: center;
            gap: 0.65rem;
            padding: 0.25rem 0 0.5rem 0;
        }
        .vv-brand-mark {
            width: 34px;
            height: 34px;
            border-radius: 10px;
            background: linear-gradient(135deg, #4F46E5 0%, #0EA5E9 100%);
            display: inline-flex;
            align-items: center;
            justify-content: center;
            font-weight: 800;
            font-size: 0.95rem;
            color: #FFFFFF;
            letter-spacing: -0.04em;
            box-shadow: 0 4px 14px rgba(79, 70, 229, 0.35);
        }
        .vv-brand-name {
            font-size: 1.08rem;
            font-weight: 700;
            color: #F8FAFC;
            line-height: 1.1;
        }
        .vv-brand-tag {
            font-size: 0.74rem;
            color: #94A3B8;
        }
        /* Executive Tab Navigation */
        .stTabs [data-baseweb="tab-list"] {
            gap: 0.35rem;
            background: #0F1623;
            padding: 0.35rem;
            border-radius: 12px;
            border: 1px solid rgba(148, 163, 184, 0.14);
        }
        .stTabs [data-baseweb="tab"] {
            border-radius: 8px;
            padding: 0.48rem 1rem;
            font-weight: 600;
            font-size: 0.87rem;
            color: #94A3B8;
            transition: background 0.15s ease, color 0.15s ease;
        }
        .stTabs [data-baseweb="tab"]:hover {
            color: #E2E8F0;
        }
        .stTabs [aria-selected="true"] {
            background: rgba(79, 70, 229, 0.22) !important;
            color: #F8FAFC !important;
            border: 1px solid rgba(99, 102, 241, 0.45) !important;
        }
        /* Hero Banner */
        .vv-hero {
            background:
                radial-gradient(circle at 92% 15%, rgba(14, 165, 233, 0.14), transparent 42%),
                linear-gradient(135deg, rgba(79, 70, 229, 0.16) 0%, #0F1623 68%);
            border: 1px solid rgba(148, 163, 184, 0.16);
            border-radius: 14px;
            padding: 1.2rem 1.45rem;
            margin-bottom: 1rem;
        }
        .vv-hero-row {
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            align-items: center;
            gap: 0.9rem;
        }
        .vv-hero-title {
            font-size: 1.5rem;
            font-weight: 700;
            letter-spacing: -0.025em;
            color: #F8FAFC;
            margin: 0;
            line-height: 1.2;
        }
        .vv-hero-sub {
            color: #94A3B8;
            font-size: 0.88rem;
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
            gap: 0.4rem;
            padding: 0.28rem 0.72rem;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 600;
            background: rgba(9, 13, 22, 0.75);
            border: 1px solid rgba(148, 163, 184, 0.2);
            color: #CBD5E1;
        }
        .vv-dot {
            width: 7px;
            height: 7px;
            border-radius: 999px;
            display: inline-block;
        }
        /* KPI Cards */
        .vv-kpi {
            background: #0F1623;
            border: 1px solid rgba(148, 163, 184, 0.14);
            border-top: 2px solid var(--accent, #4F46E5);
            border-radius: 12px;
            padding: 0.95rem 1.05rem;
            height: 100%;
            transition: transform 0.15s ease, border-color 0.15s ease;
        }
        .vv-kpi:hover {
            transform: translateY(-2px);
            border-color: rgba(99, 102, 241, 0.4);
        }
        .vv-kpi-label {
            font-size: 0.7rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.07em;
            color: #94A3B8;
            margin-bottom: 0.32rem;
        }
        .vv-kpi-value {
            font-size: 1.62rem;
            font-weight: 700;
            color: #F8FAFC;
            line-height: 1.15;
            letter-spacing: -0.02em;
        }
        .vv-kpi-sub {
            font-size: 0.76rem;
            color: #64748B;
            margin-top: 0.3rem;
        }
        /* Badges & Cards */
        .vv-badge {
            display: inline-block;
            padding: 0.15rem 0.54rem;
            border-radius: 6px;
            font-size: 0.71rem;
            font-weight: 600;
            margin-right: 0.35rem;
            vertical-align: middle;
        }
        .vv-badge-decision {
            background: rgba(16, 185, 129, 0.14);
            color: #34D399;
            border: 1px solid rgba(16, 185, 129, 0.3);
        }
        .vv-badge-task {
            background: rgba(79, 70, 229, 0.18);
            color: #A5B4FC;
            border: 1px solid rgba(99, 102, 241, 0.34);
        }
        .vv-badge-question {
            background: rgba(245, 158, 11, 0.15);
            color: #FBBF24;
            border: 1px solid rgba(245, 158, 11, 0.32);
        }
        .vv-badge-done {
            background: rgba(34, 197, 94, 0.14);
            color: #86EFAC;
            border: 1px solid rgba(34, 197, 94, 0.3);
        }
        .vv-badge-meta {
            background: rgba(148, 163, 184, 0.11);
            color: #CBD5E1;
            border: 1px solid rgba(148, 163, 184, 0.22);
        }
        .vv-prio-high {
            background: rgba(244, 63, 94, 0.15);
            color: #FDA4AF;
            border: 1px solid rgba(244, 63, 94, 0.32);
        }
        .vv-prio-medium {
            background: rgba(245, 158, 11, 0.12);
            color: #FCD34D;
            border: 1px solid rgba(245, 158, 11, 0.28);
        }
        .vv-prio-low {
            background: rgba(100, 116, 139, 0.16);
            color: #94A3B8;
            border: 1px solid rgba(100, 116, 139, 0.28);
        }
        .vv-card {
            background: #0F1623;
            border: 1px solid rgba(148, 163, 184, 0.14);
            border-radius: 11px;
            padding: 0.88rem 1rem;
            margin-bottom: 0.55rem;
            transition: border-color 0.15s ease;
        }
        .vv-card:hover {
            border-color: rgba(99, 102, 241, 0.36);
        }
        .vv-evidence {
            background: #0B1220;
            border: 1px solid rgba(148, 163, 184, 0.14);
            border-left: 3px solid #4F46E5;
            border-radius: 10px;
            padding: 0.82rem 0.98rem;
            margin-bottom: 0.55rem;
        }
        .vv-utterance {
            background: #0F1623;
            border: 1px solid rgba(148, 163, 184, 0.12);
            border-radius: 10px;
            padding: 0.65rem 0.85rem;
            margin-bottom: 0.42rem;
        }
        .vv-avatar {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 22px;
            height: 22px;
            border-radius: 999px;
            font-size: 0.7rem;
            font-weight: 700;
            color: #FFFFFF;
            margin-right: 0.4rem;
            vertical-align: middle;
        }
        .vv-chip-wrap {
            display: flex;
            flex-wrap: wrap;
            gap: 0.42rem;
            margin-top: 0.3rem;
            margin-bottom: 0.5rem;
        }
        .vv-chip {
            display: inline-flex;
            align-items: center;
            gap: 0.38rem;
            padding: 0.28rem 0.68rem;
            border-radius: 999px;
            background: rgba(79, 70, 229, 0.12);
            border: 1px solid rgba(99, 102, 241, 0.25);
            color: #E2E8F0;
            font-size: 0.78rem;
            font-weight: 500;
        }
        .vv-chip-cnt {
            background: rgba(99, 102, 241, 0.3);
            color: #C7D2FE;
            padding: 0.05rem 0.38rem;
            border-radius: 999px;
            font-size: 0.69rem;
            font-weight: 700;
        }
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
            background: #4F46E5;
            box-shadow: 0 0 0 3px rgba(79, 70, 229, 0.22);
        }
        .vv-section-title {
            font-size: 0.96rem;
            font-weight: 600;
            color: #E2E8F0;
            margin-bottom: 0.45rem;
        }
        .vv-status-ok { color: #34D399; font-weight: 600; font-size: 0.81rem; }
        .vv-status-warn { color: #FBBF24; font-weight: 600; font-size: 0.81rem; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_header(summary, gnani_ok=False, llm_status=None):
    llm_status = llm_status or {}
    speech_dot = "#10B981" if gnani_ok else "#F59E0B"
    speech_txt = "Gnani Speech Ready" if gnani_ok else "Gnani Key Unset"
    llm_dot = "#10B981" if llm_status.get("configured") else "#38BDF8"
    llm_txt = (
        f"LLM: {html.escape(llm_status.get('provider', 'ready'))}"
        if llm_status.get("configured")
        else "Local Retrieval Mode"
    )
    pct = int(round(100 * summary["tasks_done"] / summary["tasks"])) if summary["tasks"] else 0
    st.markdown(
        f"""
        <div class="vv-hero">
            <div class="vv-hero-row">
                <div>
                    <p class="vv-hero-title">VoiceVault Intelligence</p>
                    <p class="vv-hero-sub">
                        Code-mixed meeting memory across Tanglish, Hinglish &amp; English —
                        {summary['meetings']} meetings · {db.fmt_duration(summary['total_duration'])} indexed ·
                        {summary['segments']} verified transcript lines
                    </p>
                </div>
                <div class="vv-pill-row">
                    <span class="vv-status-pill"><span class="vv-dot" style="background:{speech_dot};"></span>{speech_txt}</span>
                    <span class="vv-status-pill"><span class="vv-dot" style="background:{llm_dot};"></span>{llm_txt}</span>
                    <span class="vv-status-pill"><span class="vv-dot" style="background:#6366F1;"></span>{pct}% Tasks Completed</span>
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
        ("Meetings", str(summary["meetings"]), f"{summary['speakers']} identified speakers", "#4F46E5"),
        ("Audio Indexed", db.fmt_duration(summary["total_duration"]), f"{summary['segments']} transcript lines", "#0EA5E9"),
        ("Decisions", str(summary["decisions"]), "Verified from transcripts", "#10B981"),
        ("Action Items", str(summary["tasks"]), f"{summary['tasks_done']} done · {done_pct}", "#8B5CF6"),
        ("Open Questions", str(summary["questions"]), "Tracked across meetings", "#F59E0B"),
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


def render_priority_badge(priority):
    p = (priority or "medium").lower()
    cls = {"high": "vv-prio-high", "medium": "vv-prio-medium", "low": "vv-prio-low"}.get(p, "vv-prio-medium")
    return f'<span class="vv-badge {cls}">{p.upper()}</span>'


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
        st.markdown('<div class="vv-section-title">Extracted Insights by Meeting</div>', unsafe_allow_html=True)
        if meetings and items:
            kind_label = {"decision": "Decision", "task": "Task", "question": "Open Question"}
            rows = []
            for m in meetings:
                m_items = [i for i in items if i["meeting_id"] == m["id"]]
                for k in ("decision", "task", "question"):
                    rows.append(
                        {
                            "Meeting": f"{m['date']} · {m['title'][:20]}",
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
                            range=["#10B981", "#4F46E5", "#F59E0B"],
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
        st.markdown('<div class="vv-section-title">Action Items by Owner & Status</div>', unsafe_allow_html=True)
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
                        scale=alt.Scale(domain=["Open", "Done"], range=["#4F46E5", "#10B981"]),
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
        st.markdown('<div class="vv-section-title">Speaker Participation & Talk Share</div>', unsafe_allow_html=True)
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
                .properties(height=185)
            )
            st.altair_chart(chart_s, width="stretch")
        with c2:
            donut = (
                alt.Chart(df_s)
                .mark_arc(innerRadius=44, outerRadius=72)
                .encode(
                    theta=alt.Theta("seconds:Q"),
                    color=alt.Color(
                        "speaker:N",
                        scale=alt.Scale(range=SPEAKER_PALETTE),
                        legend=alt.Legend(orient="bottom", title=None),
                    ),
                    tooltip=["speaker", "utterances", "Share (%)"],
                )
                .properties(height=185)
            )
            st.altair_chart(donut, width="stretch")
        with c3:
            disp = df_s[["speaker", "utterances", "seconds", "Share (%)"]].copy()
            disp["seconds"] = disp["seconds"].map(lambda x: db.fmt_duration(x))
            disp.columns = ["Speaker", "Turns", "Talk Time", "Share %"]
            st.dataframe(disp, hide_index=True, width="stretch")
