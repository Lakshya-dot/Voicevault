@echo off
cd /d "%~dp0"
if exist "venv\Scripts\streamlit.exe" (
    "venv\Scripts\streamlit.exe" run app.py --server.port 8501
) else (
    streamlit run app.py --server.port 8501
)
