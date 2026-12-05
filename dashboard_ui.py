"""UI styling, KPI cards, and Altair charts for the VoiceVault dashboard."""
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
            padding-top: 1.4rem;
            padding-bottom: 2.5rem;
            max-width: 1380px;
        }
        .vv-hero {
            background: linear-gradient(135deg, rgba(99, 102, 241, 0.16) 0%, rgba(6, 182, 212, 0.10) 100%);
            border: 1px solid rgba(99, 102, 241, 0.28);
            border-radius: 14px;
            padding: 1.15rem 1.4rem;
            margin-bottom: 1rem;
        }
        .vv-hero-title {
            font-size: 1.65rem;
            font-weight: 700;
            letter-spacing: -0.02em;
            color: #F8FAFC;
            margin: 0;
            line-height: 1.25;
        }
        .vv-hero-sub {
            color: #94A3B8;
            font-size: 0.93rem;
            margin-top: 0.3rem;
            margin-bottom: 0;
        }
        .vv-kpi {
            background: #111827;
            border: 1px solid #1F2937;
            border-radius: 12px;
            padding: 0.95rem 1.05rem;
            height: 100%;
        }
        .vv-kpi-label {
            font-size: 0.72rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            color: #94A3B8;
            margin-bottom: 0.3rem;
        }
        .vv-kpi-value {
            font-size: 1.6rem;
            font-weight: 700;
            color: #F8FAFC;
            line-height: 1.15;
        }
        .vv-kpi-sub {
            font-size: 0.78rem;
            color: #64748B;
            margin-top: 0.28rem;
        }
        .vv-badge {
            display: inline-block;
            padding: 0.15rem 0.55rem;
            border-radius: 999px;
            font-size: 0.73rem;
            font-weight: 600;
            margin-right: 0.35rem;
            vertical-align: middle;
        }
        .vv-badge-decision {
            background: rgba(16, 185, 129, 0.16);
            color: #34D399;
            border: 1px solid rgba(16, 185, 129, 0.35);
        }
        .vv-badge-task {
            background: rgba(99, 102, 241, 0.18);
            color: #A5B4FC;
            border: 1px solid rgba(99, 102, 241, 0.38);
        }
        .vv-badge-question {
            background: rgba(245, 158, 11, 0.16);
            color: #FBBF24;
            border: 1px solid rgba(245, 158, 11, 0.35);
        }
        .vv-badge-done {
            background: rgba(34, 197, 94, 0.14);
            color: #86EFAC;
            border: 1px solid rgba(34, 197, 94, 0.32);
        }
        .vv-badge-meta {
            background: rgba(148, 163, 184, 0.12);
            color: #CBD5E1;
            border: 1px solid rgba(148, 163, 184, 0.24);
        }
        .vv-card {
            background: #111827;
            border: 1px solid #1F2937;
            border-radius: 12px;
            padding: 0.9rem 1.05rem;
            margin-bottom: 0.6rem;
        }
        .vv-evidence {
            background: #0F172A;
            border: 1px solid #1E293B;
            border-left: 3px solid #6366F1;
            border-radius: 10px;
            padding: 0.85rem 1rem;
            margin-bottom: 0.55rem;
        }
        .vv-status-ok {
            color: #34D399;
            font-weight: 600;
            font-size: 0.82rem;
        }
        .vv-status-warn {
            color: #FBBF24;
            font-weight: 600;
            font-size: 0.82rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_header(summary):
    st.markdown(
        f"""
        <div class="vv-hero">
            <p class="vv-hero-title">🎙️ VoiceVault Intelligence Dashboard</p>
            <p class="vv-hero-sub">
                Meeting memory for Tanglish, Hinglish &amp; English calls —
                {summary['meetings']} meetings · {db.fmt_duration(summary['total_duration'])} audio ·
                {summary['segments']} verified transcript segments
            </p>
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
        ("Meetings", str(summary["meetings"]), f"{summary['speakers']} identified speakers"),
        ("Audio Indexed", db.fmt_duration(summary["total_duration"]), f"{summary['segments']} transcript lines"),
        ("Decisions", str(summary["decisions"]), "Verified from transcripts"),
        ("Action Items", str(summary["tasks"]), f"{summary['tasks_done']} done · {done_pct}"),
        ("Open Questions", str(summary["questions"]), "Unresolved items tracked"),
    ]
    for col, (label, val, sub) in zip(cols, cards):
        col.markdown(
            f"""
            <div class="vv-kpi">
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
    return (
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
            t_rows = []
            for t in tasks:
                t_rows.append(
                    {
                        "Owner": t["owner"] or "Unassigned",
                        "Status": "Done" if t.get("status") == "done" else "Open",
                    }
                )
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
        st.markdown("##### 🗣️ Speaker Participation")
        df_s = pd.DataFrame(speaker_stats)
        df_s["Minutes"] = (df_s["seconds"] / 60.0).round(2)
        c1, c2 = st.columns([2, 1])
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
                        alt.Tooltip("utterances:Q", title="Utterances"),
                        alt.Tooltip("seconds:Q", title="Seconds", format=".1f"),
                    ],
                )
                .properties(height=180)
            )
            st.altair_chart(chart_s, width="stretch")
        with c2:
            disp = df_s[["speaker", "utterances", "seconds"]].copy()
            disp["seconds"] = disp["seconds"].map(lambda x: db.fmt_duration(x))
            disp.columns = ["Speaker", "Turns", "Talk Time"]
            st.dataframe(disp, hide_index=True, width="stretch")
