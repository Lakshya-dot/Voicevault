# VoiceVault

**Meeting intelligence dashboard for how Indian teams actually talk.**  
Upload team calls in Tanglish / Hinglish / English, explore decisions and action items across meetings, and ask questions by typing or by voice. Every answer comes with verified transcript citations and the exact audio moment behind it.

Built for the Great Indian AI Internship Challenge by Gnani.ai.

## Dashboard Features
- **Overview (`Overview`)**: Executive KPI cards (meetings, audio duration, decisions, task completion rate, open questions), code-mixed **Topic & Entity Pulse**, Altair charts (insights by meeting, action items by owner & status, speaker participation bar + talk-share donut), **Decision Evolution** timeline, **Priority Open Action Items**, and global keyword/speaker transcript search.
- **Cross-Meeting Q&A (`Ask AI & Voice`)**: Suggested questions, chat-style Q&A thread with verified citations (works both with LLM synthesis and offline **Local Retrieval Mode** when no LLM key is set), voice questions via Gnani Prisma REST STT, and spoken answers via Gnani Timbre TTS.
- **Action Board & Timeline (`Action Board & Timeline`)**: Quick-add manual items with `HIGH`/`MEDIUM`/`LOW` priority, switch between a 3-column **Kanban Action Board**, a **Chronological Timeline**, and a **Data Table with CSV export**, filterable by type, owner, priority, status, and keyword.
- **Meeting Explorer (`Meetings & Transcripts`)**: **Executive Brief & Shareable Minutes (MoM)** generator with one-click Markdown download/copy, timestamped transcript viewer with speaker avatars, in-meeting search/filter, clickable `▶ MM:SS` audio jump buttons, and side-by-side extracted intelligence.
- **Glossary & Ingestion (`Glossary & Ingestion`)**: **Team Glossary & ASR Auto-Normalization** (maps misheard speech-to-text terms like `post gress ql` → `PostgreSQL` and generates Gnani `--bias` word lists), browser audio upload (Gnani Batch STT), transcript JSON import, and **5 auto-seeded multilingual example meetings** (Tanglish, Hinglish, English).

## Gnani Models Used
| Model | Used for |
|---|---|
| Prisma v2.5 (Batch STT) | Timestamped transcripts of meeting recordings (code-mixed speech, optional denoise and speaker labels) |
| Prisma v2.5 (REST STT) | Voice questions in the app |
| Timbre v2.5 (TTS) | Spoken answers |

An external LLM (`gemini`, `anthropic`, or `openai`-compatible, configured in `.env`) reads the transcripts for extraction and question answering.

## Architecture
```text
audio -> Gnani Prisma (Batch STT) -> transcript JSON -> SQLite (voicevault.db)
voice question -> Gnani Prisma (REST STT) -> question
question + transcripts -> LLM -> cited answer -> citations verified against SQLite
answer -> Gnani Timbre (TTS) -> spoken reply
Streamlit Dashboard: Overview | Ask AI & Voice | Commitments & Timeline | Meetings & Transcripts | Add & Manage
```

## Quick Start
```bash
python -m venv venv
venv\Scripts\activate          # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file from `.env.example` (never commit `.env`):
```bash
cp .env.example .env
```
Fill in your keys in `.env`:
```ini
GNANI_API_KEY=your-gnani-key
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-gemini-key
# LLM_MODEL=gemini-2.5-flash    # run: python check_llm.py --models
```

### Option 1: Launch the Dashboard Directly (Includes One-Click Demo Data)
```bash
streamlit run app.py
```
Click **Load 3 Demo Meetings Now** on the welcome screen to explore the full dashboard with bundled Tanglish sample meetings—no API keys required to preview the demo workspace.

### Option 2: CLI Workflow
With the bundled demo meetings:
```bash
python load_samples.py
python extract.py
streamlit run app.py
```
With your own recordings:
```bash
python batch_transcribe.py meeting1.m4a --bias MongoDB,PostgreSQL --speakers 2 --denoise
python ingest.py transcripts/meeting1.json --audio meeting1.m4a --title "Mon 2 Nov - Sprint planning" --date 2026-11-02 --names "1=Ravi,2=Priya"
python extract.py
streamlit run app.py
```

## Tests
```bash
python -m unittest discover -s tests -v
```

## Data
All demo recordings and bundled transcripts in `sample_transcripts/` are synthetic scripted meetings. No real calls or personal data are included.

## Limitations
- Speech recognition errors remain on code-mixed technical words; the LLM compensates in most cases but not all.
- The full transcript set is sent to the LLM, which fits small-to-medium meeting sets rather than hundreds of hours.
- Voice questions via REST STT are limited to 30 seconds.

## Team
Built by Lakshya Yarlagadda and Laasya Yarlagadda.
