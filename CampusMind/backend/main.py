"""FastAPI application entry point: auth/profile APIs, document upload/serve, SSE chat, and UI."""

import gc
import hmac
import json
import logging
import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Cookie, Depends, FastAPI, File, Header, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend import config, ingest, rag, retrieval, store

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize SQLite, sync on-disk documents, build BM25, and warm up embeddings on startup."""
    store.init()
    ingest.sync_folder()        # index any PDFs already on disk
    gc.collect()
    retrieval.rebuild_bm25()
    try:
        retrieval.warm_up()
    except Exception:
        logging.exception("Model warm-up failed")
    gc.collect()
    yield


app = FastAPI(title="CampusMind", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type", "X-Client-Id", "X-Admin-Key"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Attach defensive HTTP security headers (nosniff, SAMEORIGIN, Referrer-Policy) to responses."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    return response


_hits: dict = defaultdict(deque)


def rate_limit(request: Request) -> None:
    """Allow RATE_LIMIT_PER_MIN requests per IP per minute (persistent in SQLite when initialized)."""
    if config.RATE_LIMIT_PER_MIN <= 0:
        return
    ip = request.client.host if request.client else "unknown"
    if store._initialized_path == config.SQLITE_PATH:
        if not store.check_rate_limit(ip, config.RATE_LIMIT_PER_MIN):
            raise HTTPException(429, "Too many requests. Wait a minute and try again.")
        return
    now, q = time.monotonic(), _hits[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= config.RATE_LIMIT_PER_MIN:
        raise HTTPException(429, "Too many requests. Wait a minute and try again.")
    q.append(now)


def require_admin(x_admin_key: str = Header(default="")) -> None:
    """Require X-Admin-Key for document mutations when ADMIN_API_KEY is configured."""
    if config.ADMIN_API_KEY and not hmac.compare_digest(x_admin_key, config.ADMIN_API_KEY):
        raise HTTPException(401, "Invalid or missing admin key.")


# ---------- request models ----------

class Msg(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    history: list[Msg] = Field(default_factory=list, max_length=20)
    sources: list[str] | None = None
    mode: Literal["vector", "hybrid", "hybrid_rerank"] = "hybrid"


class FeedbackRequest(BaseModel):
    question: str = Field(max_length=1000)
    answer: str = Field(max_length=8000)
    rating: Literal[-1, 1]
    mode: str = Field(max_length=30)


# ---------- routes ----------

@app.get("/api/health")
def health():
    """Return service health status and whether an LLM backend is configured."""
    return {"status": "ok", "llm_configured": bool(config.GROQ_API_KEY) or config.LLM_PROVIDER == "ollama"}


@app.get("/api/docs")
def docs():
    """List all indexed documents and their chunk counts."""
    return ingest.list_docs()


CHAT_ID = re.compile(r"[a-z0-9]{1,20}")


class ChatBody(BaseModel):
    title: str = Field(max_length=120)
    msgs: list[dict] = Field(max_length=200)


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    name: str = Field(min_length=1, max_length=80)
    role: Literal["student", "faculty", "staff"] = "student"
    department: str = Field(default="", max_length=80)
    year: str = Field(default="", max_length=40)


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=120)
    password: str = Field(min_length=1, max_length=128)


class ProfileUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    role: Literal["student", "faculty", "staff"] = "student"
    department: str = Field(default="", max_length=80)
    year: str = Field(default="", max_length=40)


def _set_session_cookie(response: Response, token: str) -> None:
    """Attach an HTTP-only SameSite=Lax session cookie (7-day TTL) to the response."""
    response.set_cookie(
        key="cgpt_session",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=7 * 86400,
        path="/",
    )


def current_user(cgpt_session: str = Cookie(default="")) -> dict | None:
    """Resolve the currently signed-in user from the cgpt_session cookie, or None."""
    return store.get_session_user(cgpt_session) if cgpt_session else None


@app.post("/api/auth/register")
def register(req: RegisterRequest, response: Response, _: None = Depends(rate_limit)):
    """Create a new user account, start a session cookie, and return the profile."""
    if "@" not in req.email:
        raise HTTPException(400, "Enter a valid email address.")
    try:
        user = store.create_user(req.email, req.password, req.name, req.role, req.department, req.year)
    except ValueError as e:
        raise HTTPException(409, str(e))
    token = store.create_session(user["id"])
    _set_session_cookie(response, token)
    return user


@app.post("/api/auth/login")
def login(req: LoginRequest, response: Response, _: None = Depends(rate_limit)):
    """Authenticate email/password credentials, set session cookie, and return user profile."""
    user = store.authenticate_user(req.email, req.password)
    if not user:
        raise HTTPException(401, "Invalid email or password.")
    token = store.create_session(user["id"])
    _set_session_cookie(response, token)
    return user


@app.post("/api/auth/logout")
def logout(response: Response, cgpt_session: str = Cookie(default="")):
    """Invalidate the active session token and clear the cgpt_session cookie."""
    if cgpt_session:
        store.delete_session(cgpt_session)
    response.delete_cookie("cgpt_session", path="/")
    return {"ok": True}


@app.get("/api/auth/me")
def me(user: dict | None = Depends(current_user)):
    """Return the signed-in user's profile or 401 if unauthenticated."""
    if not user:
        raise HTTPException(401, "Not signed in.")
    return user


@app.put("/api/auth/profile")
def update_profile(req: ProfileUpdateRequest, user: dict | None = Depends(current_user)):
    """Update the signed-in user's name, role, department, and year."""
    if not user:
        raise HTTPException(401, "Not signed in.")
    updated = store.update_user_profile(user["id"], req.name, req.role, req.department, req.year)
    return updated


def owner(
    x_client_id: str = Header(default=""),
    user: dict | None = Depends(current_user),
) -> str:
    """Use authenticated user id when signed in, else per-browser client id."""
    if user:
        return f"user:{user['id']}"
    if not re.fullmatch(r"[a-z0-9]{8,40}", x_client_id):
        raise HTTPException(400, "Missing or invalid client id.")
    return x_client_id


def chat_id(cid: str) -> str:
    """Validate chat ID format ([a-z0-9]{1,20}) to prevent malformed keys."""
    if not CHAT_ID.fullmatch(cid):
        raise HTTPException(400, "Invalid chat id.")
    return cid


@app.get("/api/chats")
def list_chats(who: str = Depends(owner)):
    """List saved chat summaries belonging to the current user or guest client."""
    return store.list_chats(who)


@app.get("/api/chats/{cid}")
def read_chat(cid: str, who: str = Depends(owner)):
    """Load a full saved chat conversation by ID for the current owner."""
    chat = store.get_chat(who, chat_id(cid))
    if not chat:
        raise HTTPException(404, "Chat not found.")
    return chat


@app.put("/api/chats/{cid}")
def write_chat(cid: str, body: ChatBody, who: str = Depends(owner)):
    """Create or update a chat conversation for the current owner."""
    store.save_chat(who, chat_id(cid), body.title, body.msgs)
    return {"ok": True}


@app.delete("/api/chats/{cid}")
def remove_chat(cid: str, who: str = Depends(owner)):
    """Delete a saved chat conversation for the current owner."""
    store.delete_chat(who, chat_id(cid))
    return {"ok": True}


@app.get("/api/stats")
def stats():
    """Return aggregate query, latency, and feedback metrics for the Insights dialog."""
    return store.stats()


@app.get("/api/files/{name}")
def get_file(name: str):
    """Serve an uploaded source document safely (with path-traversal protection)."""
    root = config.PDF_DIR.resolve()
    path = (root / name).resolve()
    ext = path.suffix.lower()
    if path.parent != root or ext not in ingest.SUPPORTED_EXTENSIONS or not path.is_file():
        raise HTTPException(404, "File not found.")
    media_types = {
        ".pdf": "application/pdf",
        ".csv": "text/csv",
        ".html": "text/html",
        ".htm": "text/html",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }
    headers = {"Content-Disposition": "inline"} if ext in {".pdf", ".html", ".htm"} else None
    return FileResponse(path, media_type=media_types.get(ext, "application/octet-stream"), headers=headers)


@app.post("/api/upload")
def upload(
    file: UploadFile = File(...),
    _: None = Depends(rate_limit),
    __: None = Depends(require_admin),
):
    """Validate, save, extract, and index an uploaded PDF/DOCX/CSV/XLSX/HTML document."""
    if not config.UPLOAD_ENABLED:
        raise HTTPException(403, "Uploads are disabled on this server.")
    name = ingest.safe_name(file.filename or "")
    ext = ("." + name.rsplit(".", 1)[-1].lower()) if "." in name else ""
    if ext not in ingest.SUPPORTED_EXTENSIONS:
        raise HTTPException(
            400,
            f"Unsupported file type. Allowed: {', '.join(sorted(ingest.SUPPORTED_EXTENSIONS))}",
        )

    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File is larger than {config.MAX_UPLOAD_MB} MB.")

    config.PDF_DIR.mkdir(parents=True, exist_ok=True)
    path = config.PDF_DIR / name
    try:
        ftype = ingest.detect_file_type(path, data=data)
    except ValueError as e:
        raise HTTPException(400, str(e))

    path.write_bytes(data)
    try:
        chunks = ingest.add_file(path)
    except ValueError as e:
        path.unlink(missing_ok=True)
        raise HTTPException(422, str(e))
    store.add_audit("upload", name, f"{ftype}:{chunks}chunks")
    return {"name": name, "chunks": chunks, "file_type": ftype}


@app.delete("/api/docs/{name}")
def delete_doc(name: str, __: None = Depends(require_admin)):
    """Delete an indexed document and its stored file from disk and ChromaDB."""
    if not config.UPLOAD_ENABLED:
        raise HTTPException(403, "Deleting is disabled on this server.")
    if name != ingest.safe_name(name):
        raise HTTPException(400, "Invalid file name.")
    ingest.delete_pdf(name)
    store.add_audit("delete", name)
    return {"deleted": name}


@app.post("/api/chat")
def chat(req: ChatRequest, _: None = Depends(rate_limit)):
    """Stream grounded RAG answers and trace/source metadata over Server-Sent Events (SSE)."""
    history = [m.model_dump() for m in req.history]

    def event_stream():
        """Yield formatted SSE frames for each event produced by rag.stream_answer."""
        for event, data in rag.stream_answer(
            req.question, history, req.sources, req.mode
        ):
            yield f"event: {event}\ndata: {json.dumps(data)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/feedback")
def feedback(req: FeedbackRequest):
    """Persist user thumbs-up/thumbs-down feedback for an assistant response."""
    store.add_feedback(req.question, req.answer, req.rating, req.mode)
    return {"ok": True}


# Serve the front end. Mounted last so /api routes take priority.
app.mount("/", StaticFiles(directory=config.ROOT / "frontend", html=True), name="frontend")
