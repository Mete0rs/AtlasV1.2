import subprocess
import json
import time
import sys
import os
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError

# ================= CONFIGURATION & CONSTITUTION =================
# [Rule 6] Environment Isolation (Hardcoded for Security)
os.environ["OLLAMA_MODELS"] = r"C:\Ollama_Models"
os.environ["OLLAMA_HOST"] = "127.0.0.1:11434"

OLLAMA_API = "http://127.0.0.1:11434"
VRAM_SAFE_LIMIT_GB = 14.0
COOLDOWN_SECONDS = 3

# [Rule 8] Paths (Windows System Format)
LOCK_FILE = Path(r"C:\Dev\Atlas\workspace\.vram_lock")
LOG_FILE = Path(r"C:\Dev\Atlas\logs\vram_gatekeeper.log")

# [Rule 4] Strict Command Whitelist
ALLOWED_COMMANDS = ["load", "unload"]

# [Rule 7] Model Whitelist (Prevent unauthorized heavy models)
APPROVED_MODELS = [
    "llama3.2:latest", 
    "llama3.1:8b", 
    "deepseek-r1:14b", 
    "qwen2.5-coder:14b", 
    "qwen2.5-coder:32b-instruct-q5_K_M",
    "mistral:7b-instruct",
    "llava:7b",
    "gemma3:4b"
]

# ================= UTILITIES =================
def immutable_log(msg: str):
    """[Rule 3] Writes timestamped, append-only logs."""
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    try:
        # Ensure log directory exists
        if not LOG_FILE.parent.exists():
            LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        
        with open(LOG_FILE, "a", encoding='utf-8') as f:
            f.write(line + "\n")
    except Exception as e:
        print(f"[WARN] Logging failed: {e}")

def is_pid_running(pid: int) -> bool:
    """[Rule 2] Checks if a PID is actually running on Windows."""
    try:
        # tasklist /FI "PID eq 1234"
        output = subprocess.check_output(
            f'tasklist /FI "PID eq {pid}"', 
            shell=True, 
            stderr=subprocess.DEVNULL
        ).decode()
        return str(pid) in output
    except Exception:
        return False

def acquire_lock():
    """[Rule 2] Robust locking with Stale Lock Detection."""
    if LOCK_FILE.exists():
        try:
            old_pid = int(LOCK_FILE.read_text().strip())
            if is_pid_running(old_pid):
                immutable_log(f"[BLOCK] VRAM gate locked by active PID {old_pid}. Aborting.")
                sys.exit(2)
            else:
                immutable_log(f"[INFO] Found stale lock from dead PID {old_pid}. Overriding.")
        except Exception:
            immutable_log("[WARN] Lock file corrupted. Overriding.")
            
    try:
        LOCK_FILE.write_text(str(os.getpid()))
    except Exception as e:
        immutable_log(f"[CRITICAL] Failed to acquire lock: {e}")
        sys.exit(1)

def release_lock():
    if LOCK_FILE.exists():
        try:
            LOCK_FILE.unlink()
        except Exception:
            pass

def get_vram_usage_gb():
    """[Rule 1] Reads GPU VRAM using nvidia-smi."""
    try:
        # query-gpu=memory.used returns output in MiB
        result = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            stderr=subprocess.DEVNULL
        )
        used_mb = int(result.decode("utf-8").strip().splitlines()[0])
        return used_mb / 1024.0
    except FileNotFoundError:
        immutable_log("[WARN] nvidia-smi not found. Assuming VRAM is 0 (Risk Mode).")
        return 0.0
    except Exception as e:
        immutable_log(f"[WARN] VRAM check failed: {e}")
        return 0.0

def get_running_models():
    """[Rule 5] Queries Ollama API for active models."""
    try:
        req = Request(f"{OLLAMA_API}/api/ps")
        with urlopen(req, timeout=2) as resp:
            data = json.loads(resp.read().decode())
            return data.get("models", [])
    except Exception:
        return []

# ================= CORE LOGIC =================
def unload_all_models(force=False):
    """[Rule 1 & 5] Safely unloads models, forcing if necessary."""
    immutable_log("[INFO] Initiating VRAM purge...")
    models = get_running_models()

    # 1. Polite API Request
    for m in models:
        try:
            # keep_alive: 0 forces immediate unload
            data = json.dumps({"model": m["name"], "keep_alive": 0}).encode()
            req = Request(f"{OLLAMA_API}/api/generate", data=data)
            urlopen(req, timeout=2)
        except Exception:
            pass

    time.sleep(1)

    # 2. The Hammer (Windows Taskkill)
    remaining = get_running_models()
    if remaining and force:
        immutable_log(f"[CRITICAL] Soft unload failed for {remaining}. Force terminating process...")
        try:
            subprocess.run(
                "taskkill /IM ollama_llama_server.exe /F",
                shell=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            time.sleep(COOLDOWN_SECONDS)
        except Exception as e:
            immutable_log(f"[ERROR] Force kill failed: {e}")

def load_model_securely(model_name: str):
    # [Rule 7] Whitelist Check
    if model_name not in APPROVED_MODELS:
        # Check for partial matches (e.g. ignoring tags) or strict match
        # For security, we stick to strict whitelist or simple substring if user prefers.
        # Allowing if the base name is in list for flexibility:
        is_allowed = any(m in model_name for m in APPROVED_MODELS)
        if not is_allowed:
            immutable_log(f"[DENY] Model '{model_name}' is not on the Approved List.")
            sys.exit(1)

    # [Rule 1] VRAM Pre-Check
    vram = get_vram_usage_gb()
    if vram >= VRAM_SAFE_LIMIT_GB:
        immutable_log(f"[BLOCK] VRAM usage {vram:.2f}GB exceeds limit ({VRAM_SAFE_LIMIT_GB}GB). Purging...")
        unload_all_models(force=True)

    # Ensure Clean Slate
    unload_all_models()

    # [Rule 5] Load via API
    immutable_log(f"[INFO] Loading authorized model: {model_name}")
    try:
        # Sending empty prompt triggers load
        data = json.dumps({"model": model_name, "prompt": ""}).encode()
        req = Request(f"{OLLAMA_API}/api/generate", data=data)
        urlopen(req, timeout=5) # Short timeout, we just want to trigger it
    except Exception:
        # Timeout expected on large models
        pass

    immutable_log(f"[SUCCESS] Load command issued for: {model_name}")

# ================= MAIN EXECUTION =================
def main():
    acquire_lock()
    try:
        if len(sys.argv) < 2:
            immutable_log("Usage: python vram_gatekeeper.py [load <model>|unload]")
            sys.exit(1)

        cmd = sys.argv[1].lower()
        
        # [Rule 4] Command Validation
        if cmd not in ALLOWED_COMMANDS:
            immutable_log(f"[CRITICAL] Invalid command: {cmd}")
            sys.exit(1)

        if cmd == "unload":
            unload_all_models(force=True)
            
        elif cmd == "load":
            if len(sys.argv) != 3:
                immutable_log("[CRITICAL] Syntax error. Usage: load <model_name>")
                sys.exit(1)
            model_name = sys.argv[2]
            load_model_securely(model_name)

    except Exception as e:
        immutable_log(f"[FATAL] System error: {e}")
        sys.exit(1)
    finally:
        release_lock()

if __name__ == "__main__":
    main()