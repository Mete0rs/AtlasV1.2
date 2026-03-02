import streamlit as st
import time
from pathlib import Path

# --- CONFIG ---
st.set_page_config(
    page_title="ATLAS | SYS.OVERRIDE",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# --- STARK CSS (The Design) ---
st.markdown("""
    <style>
        /* MAIN BACKGROUND - Dark Grey/Black */
        .stApp {
            background-color: #0e1117;
            color: #00ff41; /* Matrix Green Text */
        }
        
        /* SIDEBAR - Glassmorphism */
        section[data-testid="stSidebar"] {
            background-color: #161b22;
            border-right: 1px solid #30363d;
        }

        /* INPUT BOX - Terminal Style */
        .stTextInput > div > div > input {
            background-color: #0d1117;
            color: #58a6ff;
            border: 1px solid #30363d;
            font-family: 'Consolas', monospace;
        }

        /* LOGS - The "Matrix" Look */
        .log-box {
            background-color: #000000;
            border: 1px solid #30363d;
            padding: 10px;
            border-radius: 5px;
            font-family: 'Courier New', monospace;
            font-size: 14px;
            height: 400px;
            overflow-y: scroll;
            color: #b3b3b3;
        }
        
        /* HEADERS */
        h1, h2, h3 {
            color: #58a6ff !important;
            font-family: 'Segoe UI', sans-serif;
            text-transform: uppercase;
            letter-spacing: 2px;
        }
        
        /* STATUS INDICATORS */
        .status-good { color: #2ea043; font-weight: bold; }
        .status-warn { color: #d29922; font-weight: bold; }
        .status-bad { color: #da3633; font-weight: bold; }
    </style>
""", unsafe_allow_html=True)

# --- PATHS ---
INBOX = Path("system/inbox")
INBOX.mkdir(parents=True, exist_ok=True)
GUI_CMD = INBOX / "gui_cmd.txt"

# --- LAYOUT ---
col1, col2 = st.columns([3, 1])

with col1:
    st.title("PROTOCOL: ATLAS")
    st.caption("SYSTEM STATUS: ONLINE | AUDIO: VOSK+KOKORO | VISION: LLAVA")

    # --- LIVE TERMINAL FEED ---
    # In a real app, this would read from a log file. 
    # For now, we simulate the "Console" look.
    st.markdown("### 🖥️ NEURAL LOGS")
    
    # Placeholder for where we would pipe real logs
    log_content = """
    > [SYSTEM] Core initialized...
    > [VOICE] Kokoro Blend (Jarvis) loaded.
    > [EAR] Vosk Model active.
    > [VISION] Camera sensors standing by.
    > ... Waiting for command.
    """
    st.markdown(f'<div class="log-box">{log_content}</div>', unsafe_allow_html=True)

with col2:
    st.markdown("### ⚙️ CONTROLS")
    
    # Quick Actions
    if st.button("🛑 EMERGENCY STOP", type="primary"):
        with open(GUI_CMD, "w", encoding="utf-8") as f:
            f.write("STOP")
        st.toast("SIGNAL SENT: STOP")

    if st.button("👁️ ENGAGE VISION"):
        with open(GUI_CMD, "w", encoding="utf-8") as f:
            f.write("Look at this.")
        st.toast("SIGNAL SENT: VISION")
        
    if st.button("📝 STATUS REPORT"):
        with open(GUI_CMD, "w", encoding="utf-8") as f:
            f.write("Atlas, status report.")
        st.toast("SIGNAL SENT: STATUS")

# --- COMMAND LINE ---
st.markdown("---")
cmd = st.text_input("💻 TERMINAL INPUT", placeholder="Type a command or mission...", label_visibility="visible")

if cmd:
    # Write command to inbox for Atlas.py to read
    with open(GUI_CMD, "w", encoding="utf-8") as f:
        f.write(cmd)
    st.toast(f"COMMAND UPLOADED: {cmd}")
    time.sleep(1) # Debounce
    st.rerun()

# --- AUTO REFRESH (Keep UI Alive) ---
time.sleep(2)
st.rerun()