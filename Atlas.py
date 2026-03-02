import os
import threading
import queue
import logging
import time
import re
import uuid
import sys
import platform
import textwrap
from pathlib import Path
from atlas_conversational import AtlasVoice, AtlasEar


# --- NEW ENGINE INTEGRATION ---
# Imports the advanced Voice/Ear capabilities from atlas_conversational.py
try:
    from atlas_conversational import AtlasVoice, AtlasEar
except ImportError:
    print("❌ Error: Could not find 'atlas_conversational.py'. Make sure it is in the same folder.")
    sys.exit(1)

# --- LOGGING SETUP ---
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger("AtlasCore")

# --- LOCAL IMPORTS (Logic & Config) ---
try:
    import config
    from core.vision import AtlasVision
    from core.chat import ChatBot
    from core.architect import Architect 
    from core.reasoner import AtlasReasoner
except ImportError as e:
    logger.error(f"❌ CRITICAL IMPORT ERROR: {e}")
    logger.error("Ensure 'config.py' and 'core/' modules exist.")
    sys.exit(1)

# --- THREAD CONTROL ---
STOP_EVENT = threading.Event()

# ==================================================================================
#                                  CORE LOGIC
# ==================================================================================

def wait_for_voice(voice):
    """
    Polite Polling: Mutes the ear effectively by waiting until 
    the voice has finished speaking before allowing the code to proceed 
    to the 'unmute' stage.
    """
    while voice.is_speaking:
        time.sleep(0.05)

def scanner_thread(q):
    """
    Background process: Watches 'inbox' for files or GUI commands.
    """
    config.INBOX_PATH.mkdir(parents=True, exist_ok=True)
    gui_cmd_path = config.INBOX_PATH / "gui_cmd.txt"
    logger.info(f"📂 Scanner: Watching {config.INBOX_PATH}...")
    
    while not STOP_EVENT.is_set():
        try:
            if gui_cmd_path.exists():
                # Atomic read attempt
                try:
                    text = gui_cmd_path.read_text(encoding="utf-8").strip()
                    if text:
                        logger.info(f"💻 GUI Command: {text}")
                        q.put({"type": "chat", "text": text, "source": "gui"})
                    gui_cmd_path.unlink()
                except Exception as e:
                    logger.error(f"Scanner Read Error: {e}")
            
            time.sleep(1.0)
        except Exception as e:
            logger.error(f"Scanner Loop Error: {e}")
            time.sleep(5)

def ear_thread(q, ear_instance):
    """
    Background process: Listens continuously using the SHARED ear instance.
    """
    try:
        logger.info("🎤 Ear Thread Active.")
        while not STOP_EVENT.is_set():
            # The ear instance handles its own internal blocking/non-blocking
            text = ear_instance.listen()
            if text:
                q.put({"type": "chat", "text": text, "source": "voice"})
            
            # Tiny sleep to yield CPU if listen() is non-blocking
            time.sleep(0.05)
    except Exception as e:
        logger.error(f"❌ Ear Thread Crashed: {e}")

def input_processor(q, voice, ear):
    """
    The Core Loop: Routes data between Brain, Body, and User.
    Controls EAR SAFETY (Muting while speaking) using precise polling.
    """
    logger.info("⚙️ Initializing Cognitive Modules...")
    
    # Initialize Logic Modules
    try:
        chat_engine = ChatBot(voice)
        vision_system = AtlasVision()
        architect = Architect(voice, silent_mode=False) 
        reasoner = AtlasReasoner()
    except Exception as e:
        logger.critical(f"Failed to initialize modules: {e}")
        return

    # VOCABULARY
    WAKE_WORDS = ["atlas", "system", "computer", "alice"]
    STOP_WORDS = ["stop", "quiet", "silence", "exit", "terminate"]

    logger.info("✅ Atlas Core: Online and Listening.")

    while not STOP_EVENT.is_set():
        try:
            # Non-blocking get with timeout to check STOP_EVENT occasionally
            try:
                item = q.get(timeout=1.0)
            except queue.Empty:
                continue

            if item is None: break 
            
            # --- PROCESS ITEM ---
            if item.get("type") == "chat":
                user_text = item["text"]
                source = item.get("source", "gui")
                clean_text = user_text.lower().strip()
                
                # 1. EMERGENCY STOP
                if any(w in clean_text for w in STOP_WORDS):
                    logger.info(f"🛑 INTERRUPT TRIGGERED: '{user_text}'")
                    voice.stop() 
                    q.task_done()
                    continue

                # 2. WAKE WORD CHECK (Only for voice)
                if source == "voice":
                    if not any(w in clean_text for w in WAKE_WORDS):
                        q.task_done()
                        continue

                # --- GLOBAL EAR MUTE START ---
                # From this point on, we are "processing" and should not listen.
                ear.toggle_listening(False)

                try:
                    # 3. VISION COMMANDS
                    # (Augments user_text with visual context if triggered)
                    if "look" in clean_text and ("what" in clean_text or "this" in clean_text):
                        voice.speak("Visual sensors engaging...")
                        # Wait for voice before capturing to avoid capturing mouth movement/audio bleed
                        wait_for_voice(voice)

                        try:
                            desc = vision_system.capture_and_analyze()
                            user_text = f"[VISUAL INPUT]: {desc}\nUser: {user_text}"
                        except Exception as e:
                            voice.speak("Visual system error.")
                            logger.error(f"Vision Error: {e}")

                    # 4. ARCHITECT PROTOCOL (Coding & Research)
                    if "create" in clean_text and ("script" in clean_text or "code" in clean_text):
                        mission_prompt = clean_text.replace("atlas", "").replace("create", "").strip()
                        task_id = str(uuid.uuid4())[:8]
                        voice.speak("Architect Protocol engaged.")

                        # A. Research Trigger
                        research_data = None
                        local_context_keywords = ["file", "directory", "folder", "list", "array", "dictionary", "local", "drive"]
                        is_local_task = any(k in clean_text for k in local_context_keywords)
                        search_match = re.search(r"(?:search|find|research|lookup|check)\s+(?:for\s+|on\s+|about\s+)?(.+)", clean_text, re.IGNORECASE)
                        
                        if search_match and not is_local_task:
                            raw_topic = search_match.group(1).strip()
                            clean_topic = re.sub(r"(create|write|generate|make)\s+(a\s+)?(script|code|program)", "", raw_topic, flags=re.IGNORECASE).strip(".,;?!")
                            
                            voice.speak("Gathering intel...")
                            logger.info(f"🔎 [ATLAS] Detected Research Intent: '{clean_topic}'")
                            
                            research_data = architect.research(clean_topic)
                            
                            # Save context safely
                            try:
                                bridge_file = config.WORKSPACE_PATH / "research_context.txt"
                                bridge_file.write_text(research_data, encoding="utf-8")
                                mission_prompt += "\n\n[SYSTEM]: I have saved the research results to 'research_context.txt'."
                                mission_prompt += "\n[CONSTRAINT]: Read 'research_context.txt' to find the answer."
                            except Exception as e:
                                logger.error(f"Context Save Error: {e}")

                        # B. File Ingestion
                        file_match = re.search(r"(?:read|analyze|scan|using|from)\s+(?:the\s+)?([\w\-\.]+\.\w+)", clean_text, re.IGNORECASE)
                        if file_match:
                            target_file = file_match.group(1)
                            voice.speak(f"Reading {target_file}...")
                            
                            source_path = config.INBOX_PATH / target_file
                            dest_path = config.WORKSPACE_PATH / target_file
                            
                            try:
                                if source_path.exists():
                                    content = source_path.read_text(encoding="utf-8")
                                    dest_path.write_text(content, encoding="utf-8")
                                    
                                    # Safe truncation for prompt
                                    preview = textwrap.shorten(content, width=500, placeholder="...")
                                    mission_prompt += f"\n\n[SYSTEM]: Copied '{target_file}' to workspace."
                                    mission_prompt += f"\n[FILE CONTENT PREVIEW]:\n{preview}"
                                else:
                                    voice.speak(f"Could not find {target_file} in the inbox.")
                            except Exception as e:
                                logger.error(f"File Ingestion Error: {e}")
                                voice.speak("Error reading file.")

                        # C. Reasoning & Execution
                        voice.speak("Reasoning...")
                        safe_prompt = f"{mission_prompt} \n\nCONSTRAINT: Use 'from pathlib import Path'. Do NOT import 'os'. Do NOT use 'os.makedirs'."
                        
                        # Streaming output simulation handled by Reasoner/Voice integration
                        generated_code = reasoner.think(safe_prompt, research_context=research_data)

                        voice.speak("Deploying to Sandbox.")
                        architect.execute(generated_code, task_id)
                        
                        # We handled the logic; skip chat fallback
                        continue

                    # 5. MANUAL DIAGNOSTIC
                    if "run" in clean_text and ("security" in clean_text or "sandbox" in clean_text):
                        voice.speak("Running manual security diagnostics...")
                        architect.execute('import platform\nprint(f">> DIAGNOSTIC: {platform.system()} {platform.release()}")', "DIAG")
                        continue

                    # 6. NORMAL CHAT (Fallthrough)
                    # Chat engine handles its own calls to voice.speak
                    chat_engine.chat(user_text)

                except Exception as e:
                    logger.error(f"Processing Error: {e}")
                    voice.speak("I encountered an internal error while processing that.")
                
                finally:
                    # --- GLOBAL EAR MUTE END ---
                    # Wait for all spoken responses to finish before reopening ears
                    wait_for_voice(voice)
                    ear.toggle_listening(True)
                    q.task_done()

        except Exception as e:
            logger.critical(f"Input Processor Loop Crash: {e}")
            time.sleep(1) # Prevent rapid loop crash

# --- MAIN ENTRY POINT ---
def main():
    """
    Upgraded Hardware Initialization:
    - Automatically detects the first available microphone and speaker.
    - Performs an immediate TTS verification test.
    - Polling ensures audio finishes before ears open.
    """
    config.WORKSPACE_PATH.mkdir(parents=True, exist_ok=True)
    ear = None
    voice = None

    try:
        # 1. Automatic Input/Output Device Detection
        import sounddevice as sd
        devices = sd.query_devices()
        
        mic_idx = None
        speaker_idx = None
        
        # Find the first available microphone (input)
        for i, dev in enumerate(devices):
            if dev['max_input_channels'] > 0:
                mic_idx = i
                break
                
        # Find the first available speaker (output)
        for i, dev in enumerate(devices):
            if dev['max_output_channels'] > 0:
                speaker_idx = i
                break

        if mic_idx is None or speaker_idx is None:
            raise RuntimeError("Required audio hardware (microphone or speaker) not detected.")

        # Print detection results to terminal for verification
        print(f"🎤 Input Device detected: Index {mic_idx} - {devices[mic_idx]['name']}")
        print(f"🔊 Output Device detected: Index {speaker_idx} - {devices[speaker_idx]['name']}")

        # 2. Hardware Initialization
        # Set AtlasEar to the detected microphone
        ear = AtlasEar(device_index=mic_idx)
        
        # Set AtlasVoice to detected speaker and personality
        # Note: A try/except block ensures this works even if AtlasVoice hasn't 
        # been updated to accept output_device_index yet.
        try:
            voice = AtlasVoice(output_device_index=speaker_idx, personality="ATLAS")
        except TypeError:
            logger.warning("AtlasVoice class does not support 'output_device_index' argument. Using default output.")
            voice = AtlasVoice(personality="ATLAS")

        # 3. Immediate TTS Test
        ear.toggle_listening(False)  # Start with ears muted for the test
        voice.speak("Atlas online. Testing audio devices.")

        # Safeguarded polling loop: prevent deadlock if is_speaking is mis-set
        start = time.time()
        while voice.is_speaking and time.time() - start < 10:
            time.sleep(0.05)

        # Only after the TTS test passes, call ear.toggle_listening(True)
        ear.toggle_listening(True)


    except Exception as e:
        logger.error(f"❌ Audio Hardware Initialization Failed: {e}")
        return

    # 4. Start Threads (Cognitive and Scanner loops)
    # Thread structure and argument passing remain unchanged.
    main_queue = queue.Queue()
    threads = [
        threading.Thread(target=input_processor, args=(main_queue, voice, ear), name="Core"),
        threading.Thread(target=scanner_thread, args=(main_queue,), name="Scanner"),
        threading.Thread(target=ear_thread, args=(main_queue, ear), name="Ear"),
    ]
    
    for t in threads: t.start()

    # 5. Terminal Interface
    try:
        print("------------------------------------------------")
        print("SYSTEM READY. Type 'exit' to quit.")
        print("------------------------------------------------")
        while not STOP_EVENT.is_set():
            try:
                cmd = input() 
                if cmd == "exit": break
                if cmd.strip():
                    main_queue.put({"type": "chat", "text": cmd, "source": "gui"})
            except EOFError:
                break
    except KeyboardInterrupt:
        print("\n>> Interrupt received.")
    finally:
        print(">> Shutting down...")
        STOP_EVENT.set()
        
        if voice:
            voice.stop(full_stop=True)
        if ear:
            ear.close()
            
        print(">> System Shutdown.")

if __name__ == "__main__":
    main()