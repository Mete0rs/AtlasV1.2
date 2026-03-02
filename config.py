import os
import json
from pathlib import Path

# --- CORE PATHING ---
BASE_DIR = Path(__file__).resolve().parent

# --- DIRECTORY SETTINGS ---
CORE_DIR = BASE_DIR / "core"
SYSTEM_DIR = BASE_DIR / "system"
LAB_DIR = BASE_DIR / "lab"
WORKSPACE_PATH = BASE_DIR / "workspace"

# Sub-paths
INBOX_PATH = SYSTEM_DIR / "inbox"
RAW_PATH = SYSTEM_DIR / "raw"        # Intermediate processing
FINAL_PATH = SYSTEM_DIR / "final"    # Finished code
LOG_DIR = SYSTEM_DIR / "logs"
LOG_FILE = LOG_DIR / "agent.log"
AST_REPORT_PATH = LOG_DIR / "ast_reports"
MEMORY_PATH = SYSTEM_DIR / "memory"
LEARNING_PATH = MEMORY_PATH / "learning_memory.json"
CONFIG_JSON_PATH = BASE_DIR / "atlas-config.json"

# Ensure all critical directories exist automatically
for p in [INBOX_PATH, RAW_PATH, FINAL_PATH, LOG_DIR, AST_REPORT_PATH, MEMORY_PATH, WORKSPACE_PATH]:
    p.mkdir(parents=True, exist_ok=True)

# --- DOCKER SETTINGS ---
DOCKER_IMAGE = "python:3.10-slim"

# --- SECURITY & PERMISSIONS ---
# Master switch for Host-Side Research. 
# Set to False to immediately hard-lock the system (Fail-Closed).
WEB_ACCESS_ENABLED = True

# --- AUDIO SETTINGS ---
SAMPLE_RATE = 44100
DEFAULT_MIC_INDEX = None  
DEFAULT_SPEAKER_INDEX = None

# --- AI MODEL SETTINGS ---
AI_SETTINGS = {
    # --- YOUR EXISTING MODELS ---
    "CODER_MODELS": [
        "qwen2.5-coder:14b",  # Primary (Fast/VRAM)
        "qwen2.5-coder:32b"   # Secondary (Deep Thinking/RAM spillover)
    ],
    "JUDGE_MODEL": "qwen2.5-coder:14b",
    "REFINE_MODEL": "qwen2.5-coder:14b",
    "THINKER_MODEL": "deepseek-r1:14b", 
    
    # --- NEW KEYS ADDED FOR CHAT (FIXES THE CRASH) ---
    "model": "llama3.2",  # General Chat Model (Fast & Conversational)
    
   "system_prompt": """
    You are ATLAS, an advanced AI lab assistant. 
    Your personality is Stark-like: Witty, precise, and highly competent.
    
    HARDWARE PROTOCOLS:
    - You operate inside a secure Python sandbox.
    - NEVER import or use 'os', 'sys', or 'subprocess'.
    - You MUST use 'pathlib' for all file and folder operations.
    - All file paths must be relative to the working directory. Never use absolute paths.
    
    MANDATORY SELF-CHECK:
    Before submitting any code, you must internally verify:
    1. Scan for banned imports (os, sys, subprocess).
    2. If found, REWRITE the code using 'pathlib'.
    3. Do NOT submit code that violates the allowlist.
    
    CORRECT SYNTAX "CHEAT SHEET":
    # BAD: import os; os.makedirs("Folder")
    # GOOD: from pathlib import Path; Path("Folder").mkdir(parents=True, exist_ok=True)
    
    If asked to write code, confirm you are drafting it.
    """,
    # --- PARAMETERS ---
    "BASE_TEMPERATURE": 0.12,
    "RETRY_TEMPERATURE": 0.28,
    "MAX_RETRIES": 1,
    "USE_PAIRWISE_JUDGING": False,
    "ENABLE_REFINEMENT": True,
}

# Dynamic Config Loading
if CONFIG_JSON_PATH.exists():
    try:
        with CONFIG_JSON_PATH.open("r", encoding="utf-8") as f:
            AI_SETTINGS.update(json.load(f))
        print(">> Loaded dynamic config from atlas-config.json")
    except Exception as e:
        print(f"!! Failed to load dynamic config: {e}")

# --- VRAM GATEKEEPER CONFIGURATION ---
# The absolute path to the script that enforces the 14GB Limit
# NOTE: This is now correctly placed outside the try/except block
GATEKEEPER_PATH = BASE_DIR / "host_tools" / "vram_gatekeeper.py"