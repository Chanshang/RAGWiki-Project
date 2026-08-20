from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
from typing import Callable

from .config import Settings
from .documents import DocumentStore
from .embeddings import provider_from_settings
from .errors import RAGWikiError
from .retrieval import RetrievalService
from .rag import RAGService, chat_provider_from_settings
from .api import run_server


def _emit(value: object, as_json: bool) -> None:
    if as_json:
        print(json.dumps(value, ensure_ascii=False, indent=2, default=str))
    elif isinstance(value, list):
        for item in value:
            print(json.dumps(item, ensure_ascii=False, default=str))
    else:
        print(json.dumps(value, ensure_ascii=False, default=str))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ragwiki", description="Local-first Wiki and RAG backend")
    parser.add_argument("--data-dir", type=Path, help="Directory containing ragwiki.db")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Print JSON output")
    commands = parser.add_subparsers(dest="command", required=True)
    def command(name: str) -> argparse.ArgumentParser:
        child = commands.add_parser(name)
        child.add_argument("--json", action="store_true", dest="as_json", default=argparse.SUPPRESS, help="Print JSON output")
        return child

    command("init")
    ingest = command("ingest")
    ingest.add_argument("path", type=Path)
    ingest.add_argument("--tag", action="append", default=[])
    listing = command("list")
    listing.add_argument("--limit", type=int, default=50)
    listing.add_argument("--offset", type=int, default=0)
    show = command("show")
    show.add_argument("document_id")
    delete = command("delete")
    delete.add_argument("document_id")
    search = command("search")
    search.add_argument("question")
    search.add_argument("--top-k", type=int, default=5)
    command("reindex")
    ask = command("ask")
    ask.add_argument("question")
    ask.add_argument("--top-k", type=int, default=5)
    serve = command("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = Settings.from_env()
    if args.data_dir:
        settings = replace(settings, data_dir=args.data_dir)
    store = DocumentStore(settings)
    try:
        if args.command == "init":
            store.initialize()
            _emit({"database": str(settings.database_path), "status": "initialized"}, args.as_json)
        elif args.command == "ingest":
            if args.path.is_dir():
                result: object = [item.__dict__ for item in store.ingest_directory(args.path, tuple(args.tag))]
            else:
                result = store.ingest_file(args.path, tuple(args.tag)).__dict__
            _emit(result, args.as_json)
        elif args.command == "list":
            _emit(store.list_documents(limit=args.limit, offset=args.offset), args.as_json)
        elif args.command == "show":
            _emit(store.get_document(args.document_id), args.as_json)
        elif args.command == "delete":
            store.delete_document(args.document_id)
            _emit({"document_id": args.document_id, "status": "deleted"}, args.as_json)
        elif args.command == "search":
            mode, results = RetrievalService(settings, provider_from_settings(settings)).search(args.question, args.top_k)
            _emit({"retrieval_mode": mode, "results": [result.as_dict() for result in results]}, args.as_json)
        elif args.command == "reindex":
            count = RetrievalService(settings, provider_from_settings(settings)).rebuild()
            _emit({"indexed_chunks": count, "status": "complete"}, args.as_json)
        elif args.command == "ask":
            retrieval = RetrievalService(settings, provider_from_settings(settings))
            result = RAGService(settings, retrieval, chat_provider_from_settings(settings)).ask(args.question, args.top_k)
            _emit(result.as_dict(), args.as_json)
        elif args.command == "serve":
            run_server(settings, args.host, args.port)
        return 0
    except (RAGWikiError, FileNotFoundError, NotADirectoryError, ValueError) as exc:
        payload = exc.as_dict() if isinstance(exc, RAGWikiError) else {"code": "invalid_input", "message": str(exc)}
        _emit(payload, True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
