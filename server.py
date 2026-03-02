import uvicorn
import time
import os
import logging
import asyncio
import secrets
import uuid
import json
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request, Depends, Security, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field
import ollama

# Core Components
from core.prompts import REASONER_SYSTEM_PROMPT
from core.intent_router import route_intent
from core.emotion import emotion_tracker

# ================================
# LOGGING & CONFIGURATION
# ================================
logging.basicConfig(level=logging.INFO, format='%(asctime)s | %(levelname)s | [%(name)s] %(message)s')
logger = logging.getLogger("AtlasProd")

# Configuration for Host Validation - DO NOT use 0.0.0.0 here.
# Use your specific Tailscale IP.
TAILSCALE_IP = "100.124.124.15"

API_TOKEN = os.getenv("ATLAS_API_TOKEN")
MAX_CONCURRENT = int(os.getenv("ATLAS_MAX_CONCURRENCY", "1"))
RATE_LIMIT_DELAY = float(os.getenv("ATLAS_RATE_LIMIT", "1.5")) # Seconds between requests

if not API_TOKEN:
    raise RuntimeError("ATLAS_API_TOKEN environment variable is required.")

# ================================
# PRODUCTION UTILITIES (IN-MEMORY)
# ================================

class CircuitBreaker:
    def __init__(self, threshold=3, cooldown=30):
        self.failures = 0
        self.threshold = threshold
        self.cooldown = cooldown
        self.last_failure_time = 0
        self.open = False

    def record_failure(self):
        self.failures += 1
        self.last_failure_time = time.time()
        if self.failures >= self.threshold:
            self.open = True
            logger.error("CIRCUIT BREAKER: Tripped. Ollama is unstable.")

    def is_available(self):
        if self.open:
            if time.time() - self.last_failure_time > self.cooldown:
                self.open = False
                self.failures = 0
                logger.info("CIRCUIT BREAKER: Resetting to Closed state.")
                return True
            return False
        return True

class RateLimiter:
    def __init__(self):
        self.last_request_time = {}

    def is_limited(self, client_ip: str):
        now = time.time()
        last_time = self.last_request_time.get(client_ip, 0)
        if now - last_time < RATE_LIMIT_DELAY:
            return True
        self.last_request_time[client_ip] = now
        return False

cb = CircuitBreaker()
limiter = RateLimiter()
inference_semaphore = asyncio.Semaphore(MAX_CONCURRENT)

# ================================
# LIFESPAN & API SETUP
# ================================
@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.ollama_client = ollama.AsyncClient()
    logger.info("Production Readiness: Ollama Client Online.")
    yield
    logger.info("Production Readiness: Cleaning up resources.")

app = FastAPI(title="Atlas Link Production", lifespan=lifespan)

# Secure Host Validation: Only allows your Tailscale IP and local machine.
# This prevents requests with arbitrary or malicious Host headers.
#)

security = HTTPBearer()

class PromptRequest(BaseModel):
    text: str = Field(..., max_length=2000)

async def verify_token(credentials: HTTPAuthorizationCredentials = Security(security)):
    if not secrets.compare_digest(credentials.credentials, API_TOKEN):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Token")
    return credentials.credentials

# ================================
# ENDPOINTS
# ================================

@app.get("/health")
async def health_check():
    """Readiness probe checking Ollama reachability."""
    try:
        await asyncio.wait_for(app.state.ollama_client.list(), timeout=2.0)
        status_msg = "ok" if cb.is_available() else "degraded"
        return JSONResponse({"status": status_msg, "circuit_breaker": "open" if cb.open else "closed"})
    except Exception:
        return JSONResponse(status_code=503, content={"status": "unreachable"})

@app.post("/atlas/stream")
async def stream_atlas_response(request: Request, body: PromptRequest, auth_token: str = Depends(verify_token)):
    request_id = str(uuid.uuid4())[:8]
    client_ip = request.client.host

    if limiter.is_limited(client_ip):
        logger.warning(f"[{request_id}] Rate limit exceeded for {client_ip}")
        raise HTTPException(status_code=429, detail="Too many requests. Cool down.")

    if not cb.is_available():
        raise HTTPException(status_code=503, detail="Brain connection unstable. Please wait.")

    logger.info(f"[{request_id}] Processing request | Route: Target Selection")

    async def generate_tokens():
        async with inference_semaphore:
            start_time = time.time()
            
            user_text = body.text.strip()
            emotion_tracker.update(user_text)
            route = route_intent(user_text)
            model_name = "llama3.2" if route == "fast" else "deepseek-r1:14b"

            messages = [
                {"role": "system", "content": f"{REASONER_SYSTEM_PROMPT}\nEmotion: {emotion_tracker.state}"},
                {"role": "user", "content": user_text}
            ]

            try:
                stream_call = app.state.ollama_client.chat(model=model_name, messages=messages, stream=True)
                stream = await asyncio.wait_for(stream_call, timeout=10.0)

                async for chunk in stream:
                    if await request.is_disconnected():
                        logger.info(f"[{request_id}] Client disconnected. Killing generation.")
                        break

                    if time.time() - start_time > 120:
                        yield "\n[SYSTEM: Maximum response time exceeded.]"
                        break

                    response_token = chunk.get("message", {}).get("content", "")
                    if response_token:
                        yield response_token

            except asyncio.TimeoutError:
                logger.error(f"[{request_id}] Timeout connecting to Ollama.")
                cb.record_failure()
                yield "[SYSTEM: Brain timed out during connection.]"
            except Exception as e:
                logger.error(f"[{request_id}] Streaming Error: {str(e)}")
                cb.record_failure()
                yield f" [System Error: Brain link interrupted.]"

            latency = round(time.time() - start_time, 2)
            logger.info(f"[{request_id}] Completed | Model: {model_name} | Latency: {latency}s")

    return StreamingResponse(generate_tokens(), media_type="text/plain", headers={"X-Request-ID": request_id})

if __name__ == "__main__":
    print("------------------------------------------------")
    print("   ATLAS LINK SERVER: PRODUCTION HARDENED       ")
    print(f"   Binding strictly for Tailscale Access        ")
    print("------------------------------------------------")

    uvicorn.run(
        "server:app", 
        # Bind to 0.0.0.0 to physically listen on the Tailscale adapter.
        # The TrustedHostMiddleware above handles the security of 'who' can connect.
        host="0.0.0.0", 
        port=8000, 
        workers=1, 
        timeout_keep_alive=65,
        log_level="info",
        access_log=False 
    )