from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from .config import Settings
from .documents import DocumentStore
from .embeddings import provider_from_settings
from .errors import RAGWikiError
from .rag import RAGService, chat_provider_from_settings
from .retrieval import RetrievalService
from .sql_guard import DEFAULT_QUERY_POLICY, validate_readonly_sql


def create_app(settings: Settings | None = None):
    settings = settings or Settings.from_env()
    store = DocumentStore(settings)
    retrieval = RetrievalService(settings, provider_from_settings(settings))
    rag = RAGService(settings, retrieval, chat_provider_from_settings(settings))
    app = FastAPI(title="RAGWiki", version="0.1.0")

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        request.state.request_id = request.headers.get("x-request-id", str(uuid4()))
        response = await call_next(request)
        response.headers["x-request-id"] = request.state.request_id
        return response

    @app.exception_handler(RAGWikiError)
    async def ragwiki_error_handler(request: Request, exc: RAGWikiError):
        status = 404 if exc.code == "document_not_found" else 400
        return JSONResponse(status_code=status, content=exc.as_dict(request.state.request_id))

    def payload(value: dict[str, object], request: Request) -> dict[str, object]:
        return {**value, "request_id": request.state.request_id}

    def require_key(x_api_key: str | None) -> None:
        if settings.api_key and x_api_key != settings.api_key:
            raise HTTPException(status_code=401, detail="Invalid API key.")

    @app.get("/health/live")
    async def health_live(request: Request):
        return payload({"status": "live"}, request)

    @app.get("/health/ready")
    async def health_ready(request: Request):
        try:
            store.initialize()
            return payload({"status": "ready", "database": "available"}, request)
        except Exception:
            return JSONResponse(status_code=503, content=payload({"status": "not_ready", "code": "database_unavailable"}, request))

    @app.post("/v1/documents")
    async def ingest_document(request: Request, x_api_key: str | None = Header(default=None)):
        require_key(x_api_key)
        content_type = request.headers.get("content-type", "")
        if content_type.startswith("application/json"):
            body = await request.json()
            if not isinstance(body, dict) or not isinstance(body.get("content"), str) or not isinstance(body.get("source"), str):
                raise HTTPException(status_code=422, detail="JSON body requires string fields: source and content.")
            result = store.ingest_text(body["content"], source=body["source"], title=body.get("title"), tags=tuple(body.get("tags", [])), request_id=request.state.request_id)
        else:
            form = await request.form()
            upload = form.get("file")
            if not upload or not hasattr(upload, "filename"):
                raise HTTPException(status_code=422, detail="multipart body requires a file field.")
            data = await upload.read()
            try:
                content = data.decode("utf-8")
            except UnicodeDecodeError:
                content = data.decode("utf-8", errors="strict")
            tags = tuple(value.strip() for value in str(form.get("tags", "")).split(",") if value.strip())
            result = store.ingest_text(content, source=Path(upload.filename).name, title=str(form.get("title") or Path(upload.filename).stem), tags=tags, request_id=request.state.request_id)
        try:
            indexed = retrieval.index_document(result.document_id, result.version)
        except RAGWikiError:
            indexed = 0
        return payload({**result.__dict__, "indexed_chunks": indexed}, request)

    @app.get("/v1/documents")
    async def list_documents(request: Request, limit: int = 50, offset: int = 0, x_api_key: str | None = Header(default=None)):
        require_key(x_api_key)
        return payload({"items": store.list_documents(limit=max(1, min(limit, 100)), offset=max(0, offset))}, request)

    @app.get("/v1/documents/{document_id}")
    async def get_document(document_id: str, request: Request, x_api_key: str | None = Header(default=None)):
        require_key(x_api_key)
        return payload(store.get_document(document_id), request)

    @app.get("/v1/documents/{document_id}/versions")
    async def get_versions(document_id: str, request: Request, x_api_key: str | None = Header(default=None)):
        require_key(x_api_key)
        return payload({"items": store.list_versions(document_id)}, request)

    @app.delete("/v1/documents/{document_id}")
    async def delete_document(document_id: str, request: Request, x_api_key: str | None = Header(default=None)):
        require_key(x_api_key)
        store.delete_document(document_id, request.state.request_id)
        return payload({"document_id": document_id, "status": "deleted"}, request)

    @app.post("/v1/search")
    async def search(body: dict, request: Request, x_api_key: str | None = Header(default=None)):
        require_key(x_api_key)
        mode, results = retrieval.search(str(body.get("question", "")), int(body.get("top_k", 5)))
        return payload({"retrieval_mode": mode, "results": [item.as_dict() for item in results]}, request)

    @app.post("/v1/ask")
    async def ask(body: dict, request: Request, x_api_key: str | None = Header(default=None)):
        require_key(x_api_key)
        return payload(rag.ask(str(body.get("question", "")), int(body.get("top_k", 5))).as_dict(), request)

    @app.post("/v1/index/rebuild")
    async def rebuild(request: Request, x_api_key: str | None = Header(default=None)):
        require_key(x_api_key)
        return payload({"indexed_chunks": retrieval.rebuild(), "status": "complete"}, request)

    @app.post("/v1/sql/validate")
    async def validate_sql(body: dict, request: Request, x_api_key: str | None = Header(default=None)):
        require_key(x_api_key)
        sql = body.get("sql")
        parameters = body.get("parameters", {})
        if not isinstance(sql, str) or not isinstance(parameters, dict):
            raise HTTPException(status_code=422, detail="JSON body requires sql string and parameters object.")
        normalized = validate_readonly_sql(sql, parameters, DEFAULT_QUERY_POLICY)
        return payload({"status": "accepted", "sql": normalized}, request)

    return app


def run_server(settings: Settings, host: str, port: int) -> None:
    if host not in {"127.0.0.1", "::1", "localhost"} and not settings.api_key:
        raise ValueError("Refusing a non-loopback bind without RAGWIKI_API_KEY.")
    try:
        import uvicorn
    except ImportError as exc:
        raise RuntimeError("Uvicorn is not installed. Install the 'api' extra to serve HTTP requests.") from exc
    uvicorn.run(create_app(settings), host=host, port=port)
