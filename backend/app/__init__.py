"""Eval Platform backend application package (FastAPI).

Layered layout (template-inspired):
    core/         — config, logging, paths, docs, middleware
    db/           — PostgreSQL + MongoDB + Supabase access helpers
    api/          — route declarations + router aggregation
    schemas/      — Pydantic request/response models
    repositories/ — data-access (SQL / Mongo) grouped by domain
    services/     — business logic (validate, orchestrate, external calls)
    builders/     — golden-dataset + evaluator chat/wizard builders
    storage/      — filesystem data-source handling + text extraction
    scripts/      — standalone seed / maintenance scripts

Entrypoint: ``uvicorn backend.app.main:app`` (run from the repo root).
"""
