import config
import subprocess
import datetime
import ast
import sys
import json
import time
from pathlib import Path
from typing import Dict, Any, Set, List, Optional

# --- PATH SETUP ---
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.append(str(BASE_DIR))

from config import LOG_FILE, WORKSPACE_PATH, DOCKER_IMAGE

# Try importing search tool (Graceful fallback if missing)
try:
    from duckduckgo_search import DDGS
    HAS_SEARCH = True
except ImportError:
    HAS_SEARCH = False

class Architect:
    """
    ARCHITECT (The Body) - Version 1.2 [FINAL POLISH]
    
    Role: Execution Engine.
    Responsibilities:
      1. Execute Python code in strict air-gapped Docker sandbox.
      2. Provide safe host-side tools (Research) to Controller.
      3. Enforce AST safety and immutable security constraints.
    
    Constraints: 
      - NO Reasoning. NO Internet in Docker. NO Self-Modification.
    """

    # IMMUTABLE ALLOWLIST (Frozen per Manifest)
    ALLOWED_MODULES: Set[str] = {
        # Core Logic & Math
        'math', 'random', 'time', 'datetime', 'json', 'uuid', 're', 'platform',
        'statistics', 'decimal', 'fractions', 'numbers', "sys",
        
        # Data Structures & Functional
        'collections', 'itertools', 'functools', 'operator', 
        'typing', 'enum', 'dataclasses', 'copy', 'string',
        
        # Text Processing
        'textwrap', 'difflib',

        # --- SAFE FILE OPERATIONS ---
        'pathlib'  # Allowed: Handles file paths without exposing OS commands
    }

    def __init__(self, voice_module, silent_mode: bool = False):
        self.voice = voice_module
        self.silent_mode = silent_mode
        self.workspace = WORKSPACE_PATH 
        self.workspace.mkdir(parents=True, exist_ok=True)

        # --- WEB ACCESS SAFETY GATE ---
        self.web_enabled = getattr(config, 'WEB_ACCESS_ENABLED', False)
        self.log_event("BOOT", f"Architect Online. Web Access: {self.web_enabled}")

    def _speak(self, text: str):
        if not self.silent_mode and self.voice:
            self.voice.speak(text)

    def log_event(self, event_type: str, message: str, task_id: Optional[str] = None, metrics: Optional[Dict] = None):
        timestamp = datetime.datetime.now().isoformat()
        print(f"[ARCHITECT] [{event_type}] {message}")
        
        log_entry = {
            "timestamp": timestamp,
            "module": "ARCHITECT",
            "type": event_type,
            "task_id": task_id,
            "message": message,
            "metrics": metrics
        }
        
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(log_entry) + "\n")
        except IOError:
            print(f"⚠️ LOGGING ERROR: Could not write to {LOG_FILE}")

    # --- HOST CAPABILITIES (Research Airlock) ---
    
    def research(self, query: str, max_results: int = 3) -> str:
        if not self.web_enabled:
            self._speak("Web access is disabled by security policy.")
            self.log_event("BLOCK", "Research denied: Web access disabled.")
            return "Error: Web access is disabled in system config."

        if not HAS_SEARCH:
            self._speak("Search module missing.")
            return "Error: duckduckgo-search library not installed."

        current_time = time.time()
        if not hasattr(self, '_research_state'):
            self._research_state = {'last_time': 0, 'cooldown': 5.0}
        
        time_since_last = current_time - self._research_state['last_time']
        if time_since_last < self._research_state['cooldown']:
            wait_time = int(self._research_state['cooldown'] - time_since_last)
            self._speak(f"Research rate limit. Please wait {wait_time} seconds.")
            self.log_event("BLOCK", f"Rate limit hit. Query: {query[:20]}...")
            return f"Error: Rate limit exceeded. Wait {wait_time}s."

        if len(query) > 150:
            self._speak("Query too long.")
            self.log_event("BLOCK", "Query length violation.")
            return "Error: Query exceeds 150 characters."
        
        if any(char in query for char in [';', '`', '{', '}', '\\']): 
             self._speak("Invalid characters in query.")
             self.log_event("BLOCK", f"Malicious chars detected: {query}")
             return "Error: Query contains invalid characters."

        self._research_state['last_time'] = current_time
        self.log_event("RESEARCH", f"Searching: {query}")
        
        try:
            results = DDGS().text(query, max_results=max_results)
            
            if not results: 
                self._speak("No search results found.")
                return "No results found."
            
            sanitized_output = "WEB RESEARCH REPORT:\n"
            total_chars = 0
            MAX_OUTPUT_CHARS = 2000
            
            for r in results:
                title = str(r.get('title', 'Unknown')).replace('\n', ' ').strip()
                body = str(r.get('body', 'No content')).replace('\n', ' ').strip()
                url = str(r.get('href', 'No URL')).strip()
                
                if len(body) > 300:
                    body = body[:300] + "..."

                if "ignore previous instructions" in body.lower():
                    body = "[REDACTED: Unsafe Content]"

                entry = f"\nSOURCE: {title}\nURL: {url}\nSUMMARY: {body}\n{'-'*20}\n"
                
                if total_chars + len(entry) > MAX_OUTPUT_CHARS:
                    break
                
                sanitized_output += entry
                total_chars += len(entry)

            self.log_event("SUCCESS", f"Research returned {len(results)} results.", metrics={"count": len(results)})
            return sanitized_output

        except Exception as e:
            self._speak("Search failed.")
            safe_err = str(e).replace('\n', ' ')[:100]
            self.log_event("ERROR", f"Search failed: {safe_err}")
            return f"Search Error: {safe_err}"
        
    def read_file(self, filename: str) -> str:
        """
        Safely reads a file from the inbox or workspace.
        """
        # Check Inbox first
        inbox_file = config.INBOX_PATH / filename
        if inbox_file.exists():
            return inbox_file.read_text(encoding="utf-8")
        
        # Check Workspace second
        workspace_file = self.workspace / filename
        if workspace_file.exists():
            return workspace_file.read_text(encoding="utf-8")
            
        return f"Error: File '{filename}' not found in Inbox or Workspace."

    # --- SANDBOX EXECUTION PIPELINE ---

    def check_ast_safety(self, code: str) -> Dict[str, Any]:
        """
        Scans code against the Frozen Allowlist.
        """
        try:
            tree = ast.parse(code)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        base_name = alias.name.split('.')[0]
                        if base_name not in self.ALLOWED_MODULES:
                            return {"is_safe": False, "violations": [alias.name]}
                elif isinstance(node, ast.ImportFrom):
                    if node.level > 0 or node.module is None:
                        return {"is_safe": False, "violations": ["Relative Import"]}
                    base_name = node.module.split('.')[0]
                    if base_name not in self.ALLOWED_MODULES:
                        return {"is_safe": False, "violations": [node.module]}
                        
            return {"is_safe": True, "violations": []}
            
        except SyntaxError as e:
            return {"is_safe": False, "violations": [f"Syntax Error: {e.msg}"]}
        except Exception as e:
            return {"is_safe": False, "violations": [f"Scan Error: {str(e)}"]}

    def run_sandbox_mission(self, script_path: Path) -> Dict[str, Any]:
        """
        Executes code in Air-Gapped Docker Container.
        """
        image = "python:3.10-slim"

        cmd = [
            "docker", "run", "--rm",
            # 1. MOUNT: Link Windows folder
            "-v", f"{self.workspace.absolute()}:/app/workspace:rw",
            
            # 2. WORK DIRECTORY: Fixes Permission Error
            "-w", "/app/workspace",
            
            # 3. SECURITY: Hard Air-Gap
            "--network", "none",
            "--read-only",
            
            # 4. RESOURCES: 1GB RAM (Windows Stability)
            "--memory", "1g",
            
            # 5. HYGIENE
            "--init",
            "--tmpfs", "/tmp",
            
            # 6. BYTECODE SUPPRESSION (ChatGPT Fix #3)
            # Prevents .pyc write errors on Read-Only FS
            "-e", "PYTHONDONTWRITEBYTECODE=1",
            
            # TARGET
            image,
            "python", f"/app/workspace/{script_path.name}"
        ]
        
        start_time = time.time()
        try:
            # Execute with 120s timeout
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            duration = round(time.time() - start_time, 2)
            
            if "Read-only file system" in res.stderr:
                return {
                    "stdout": res.stdout,
                    "stderr": "SECURITY BLOCK: Attempted write to Read-Only System.",
                    "exit_code": 126,
                    "duration": duration
                }

            return {
                "stdout": res.stdout,
                "stderr": res.stderr,
                "exit_code": res.returncode,
                "duration": duration
            }
        except subprocess.TimeoutExpired:
            return {
                "stdout": "", 
                "stderr": "TIMEOUT: Execution exceeded 120 seconds.", 
                "exit_code": 124, 
                "duration": 120.0
            }
        except FileNotFoundError:
            return {"stdout": "", "stderr": "CRITICAL: Docker executable not found.", "exit_code": 127, "duration": 0.0}
        except Exception as e:
             return {"stdout": "", "stderr": f"SYSTEM ERROR: {e}", "exit_code": 1, "duration": 0.0}
        
    def execute(self, code: str, task_id: str):
        """
        PIPELINE: Clean -> Log -> Scan -> Write -> Execute -> Report
        """
        # 1. SURGICAL CODE EXTRACTION (Regex)
        # Extracts pure Python from Markdown blocks, ignoring chatty text.
        import re
        code_match = re.search(r"```(?:python)?\s*(.*?)```", code, re.DOTALL | re.IGNORECASE)
        if code_match:
            code = code_match.group(1).strip()
        else:
            code = code.strip()

        # 1.5 AUTO-FIXING (The "Silencer")
        # We inject code to prevent crashes from undefined variables or interactive waits.
        injections = []
        
        # Fix 1: Define 'verbose'/'debug' if missing
        if "verbose" in code and "verbose =" not in code:
            injections.append("verbose = False")
        if "debug" in code and "debug =" not in code:
            injections.append("debug = False")
            
        # Fix 2: KILL INPUT (The Timeout Fix)
        # If the AI tries to pause for input, we turn input() into a simple print() statement.
        if "input(" in code:
            injections.append("input = lambda *args: print(*args) or None")
        
        if injections:
            print(f"🔧 ARCHITECT: Auto-fixing code protections: {injections}")
            code = "\n".join(injections) + "\n\n" + code

        self.log_event("START", "Processing mission", task_id)

        # 2. SAFETY SCAN
        safety = self.check_ast_safety(code)
        if not safety["is_safe"]:
            violation = safety['violations'][0]
            self._speak(f"Security violation. Module {violation} is banned.")
            self.log_event("BLOCK", f"Safety Violation: {violation}", task_id)
            return

        # 3. WRITE FILE
        filename = f"mission_{task_id}.py"
        script_path = self.workspace / filename
        try:
            with open(script_path, "w", encoding="utf-8") as f:
                f.write(code)
        except IOError as e:
            self._speak("System Write Error.")
            print(f"❌ DISK ERROR: {e}")
            self.log_event("ERROR", f"Disk Write Error: {e}", task_id)
            return

        # 4. EXECUTE IN SANDBOX
        # self._speak("Executing in Sandbox.") # Optional: Comment out to reduce chatter
        result = self.run_sandbox_mission(script_path)

        # 5. REPORTING
        metrics = {"duration": result.get("duration", 0.0), "exit_code": result["exit_code"]}
        
        if result["exit_code"] == 0:
            display_out = result['stdout'][:2000] + "..." if len(result['stdout']) > 2000 else result['stdout']
            print(f"✅ OUTPUT:\n{display_out}")
            self._speak("Execution complete.")
            self.log_event("SUCCESS", "Mission executed successfully", task_id, metrics)
        else:
            error_msg = result['stderr'][:1000] + "..." if len(result['stderr']) > 1000 else result['stderr']
            self._speak("Execution failed.")
            print(f"❌ ERROR LOG:\n{error_msg}")
            self.log_event("FAILURE", f"Error: {error_msg}", task_id, metrics)