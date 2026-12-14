"""Row-level security: the database, not just the app's filters, keeps users apart."""

import re
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.api.deps import DB, Ctx
from app.db.rls import APP_ROLE, act_as_system, act_as_user
from app.db.session import session_scope
from app.models import Task
from tests.conftest import make_client, signup


async def _two_users_with_tasks(app) -> tuple[str, str]:
    ids = []
    for email in ("ann@example.com", "bob@example.com"):
        async with make_client(app) as c:
            await signup(c, email)
            r = await c.post("/api/v1/tasks", json={"title": f"{email} task"})
            assert r.status_code == 201, r.text
            ids.append((await c.get("/api/v1/auth/me")).json()["id"])
    return ids[0], ids[1]


async def test_signed_in_requests_run_under_rls(app):
    """A deliberately unfiltered query inside a real request only sees the caller's rows."""

    async def whoami(db: DB, ctx: Ctx) -> dict:
        role = (await db.execute(text("SELECT current_user"))).scalar_one()
        titles = (await db.execute(select(Task.title))).scalars().all()  # no user filter!
        return {"role": role, "titles": titles}

    app.add_api_route("/api/v1/_test/whoami", whoami, methods=["GET"])
    await _two_users_with_tasks(app)
    async with make_client(app) as c:
        await c.post(
            "/api/v1/auth/login",
            json={"email": "ann@example.com", "password": "correct-horse-battery"},
        )
        body = (await c.get("/api/v1/_test/whoami")).json()
    assert body == {"role": APP_ROLE, "titles": ["ann@example.com task"]}


async def test_user_mode_cannot_read_or_write_other_users_rows(app):
    ann, bob = await _two_users_with_tasks(app)
    async with session_scope(user_id=uuid.UUID(ann)) as db:
        titles = (await db.execute(select(Task.title))).scalars().all()
        assert titles == ["ann@example.com task"]
        # Changing Bob's task silently matches nothing.
        res = await db.execute(
            text("UPDATE tasks SET title = 'pwned' WHERE user_id = :b"), {"b": bob}
        )
        assert res.rowcount == 0

    with pytest.raises(DBAPIError, match="row-level security"):
        async with session_scope(user_id=uuid.UUID(ann)) as db:
            db.add(Task(user_id=uuid.UUID(bob), title="planted"))
            await db.flush()

    async with session_scope(system=True) as db:
        titles = sorted((await db.execute(select(Task.title))).scalars().all())
    assert titles == ["ann@example.com task", "bob@example.com task"]


async def test_switching_modes_inside_a_transaction(app):
    ann, _ = await _two_users_with_tasks(app)
    async with session_scope(system=True) as db:
        assert len((await db.execute(select(Task))).scalars().all()) == 2
        await act_as_user(db, uuid.UUID(ann))
        assert len((await db.execute(select(Task))).scalars().all()) == 1
        await act_as_system(db)
        assert len((await db.execute(select(Task))).scalars().all()) == 2


async def test_a_session_without_a_mode_sees_nothing(app):
    await _two_users_with_tasks(app)
    from app.db.session import get_db

    gen = get_db()
    db = await anext(gen)
    try:
        assert (await db.execute(select(Task))).scalars().all() == []
    finally:
        await gen.aclose()

    with pytest.raises(TypeError):
        async with session_scope():
            pass


async def test_every_personal_table_has_a_policy():
    async with session_scope(system=True) as db:
        rows = (
            await db.execute(
                text(
                    """
                    SELECT c.relname, c.relrowsecurity,
                           EXISTS (SELECT 1 FROM pg_policies p
                                   WHERE p.tablename = c.relname AND p.policyname = 'owner_only')
                    FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public' AND c.relkind = 'r'
                      AND (EXISTS (SELECT 1 FROM information_schema.columns col
                                   WHERE col.table_name = c.relname AND col.column_name = 'user_id')
                           OR c.relname = 'users')
                    """
                )
            )
        ).all()
    assert len(rows) >= 27
    assert [r[0] for r in rows if not (r[1] and r[2])] == []


def test_migrations_cover_every_table_they_create():
    """A migration that creates a table must also give it a row-level security policy."""
    versions = Path(__file__).resolve().parents[1] / "alembic" / "versions"
    created: set[str] = set()
    covered: set[str] = set()
    for f in versions.glob("*.py"):
        src = f.read_text(encoding="utf-8")
        created |= set(re.findall(r"op\.create_table\(\s*['\"](\w+)['\"]", src))
        covered |= set(re.findall(r"\(\s*\"(\w+)\",\s*\"(?:user_)?id\"\s*\)", src))
        covered |= set(re.findall(r"policy_statements\(\s*['\"](\w+)['\"]", src))
    assert created, "no migrations found"
    assert sorted(created - covered) == []
