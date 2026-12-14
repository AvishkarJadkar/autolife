"""Postgres row-level security: the database itself keeps each user's rows to that user.

How it works
------------
* Every personal table has a policy for the role `autolife_app`: a row is visible and writable
  only when its owner column equals the transaction's `app.user_id` setting.
* The app connects as the schema owner (DATABASE_URL, as before). Each transaction then picks
  a mode, applied when the transaction begins:

  - user mode (`act_as_user`): `SET LOCAL ROLE autolife_app` plus `app.user_id`; every query in
    the transaction sees and changes only that user's rows. Used by every signed-in request, the
    assistant and automation steps, so AI tool calls are checked by the database too.
  - system mode (`act_as_system`): stays the owner, which RLS doesn't apply to. Only for code
    that must work before a user is known or across users: sign-up, sign-in, the session-cookie
    lookup, verification links and the worker's queue scans.
  - no mode: user mode with no user, so nothing is visible (fails closed).

This guards against application bugs such as a query that forgot its `user_id` filter. It is
not a defence against SQL injection: injected SQL could switch the role back.
"""

import uuid
from collections.abc import Iterable

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

APP_ROLE = "autolife_app"
KEY = "rls_mode"
SYSTEM = "system"


def _statement(mode: object) -> tuple[str, dict[str, str]]:
    if mode == SYSTEM:
        return "SET LOCAL ROLE NONE", {}
    user = "" if mode is None else str(mode)
    return (
        f"SET LOCAL ROLE {APP_ROLE}; SELECT set_config('app.user_id', :uid, true)",
        {"uid": user},
    )


def _apply(connection, mode: object) -> None:
    sql, params = _statement(mode)
    for part in sql.split("; "):
        connection.execute(text(part), params if ":uid" in part else {})


@event.listens_for(Session, "after_begin")
def _on_begin(session: Session, _transaction, connection) -> None:
    _apply(connection, session.info.get(KEY))


async def _switch(db: AsyncSession, mode: object) -> None:
    db.info[KEY] = mode
    if db.in_transaction():
        conn = await db.connection()
        await conn.run_sync(lambda sync_conn: _apply(sync_conn, mode))


async def act_as_user(db: AsyncSession, user_id: uuid.UUID) -> None:
    """From now on this session sees and changes only `user_id`'s rows."""
    await _switch(db, user_id)


async def act_as_system(db: AsyncSession) -> None:
    """From now on this session works as the schema owner (no row-level security)."""
    await _switch(db, SYSTEM)


# ── schema (used by the migration's successors and by the test database) ───────────────────


def role_statements() -> list[str]:
    return [
        f"""DO $$ BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
                CREATE ROLE {APP_ROLE} NOLOGIN NOINHERIT NOBYPASSRLS;
            END IF;
        END $$""",
        # Lets an owner that isn't a superuser switch to the role.
        f"GRANT {APP_ROLE} TO CURRENT_USER",
        f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}",
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {APP_ROLE}",
        f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {APP_ROLE}",
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {APP_ROLE}",
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO {APP_ROLE}",
        """CREATE OR REPLACE FUNCTION app_current_user_id() RETURNS uuid
            LANGUAGE sql STABLE AS
            $$ SELECT nullif(current_setting('app.user_id', true), '')::uuid $$""",
    ]


def policy_statements(table: str, column: str) -> list[str]:
    check = f"{column} = app_current_user_id()"
    return [
        f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY",
        f"DROP POLICY IF EXISTS owner_only ON {table}",
        f"CREATE POLICY owner_only ON {table} TO {APP_ROLE} USING ({check}) WITH CHECK ({check})",
    ]


def owned_tables(metadata) -> list[tuple[str, str]]:
    """(table, owner column) for every table: `users` by id, the rest by user_id."""
    out = []
    for t in metadata.sorted_tables:
        if t.name == "users":
            out.append((t.name, "id"))
        elif "user_id" in t.c:
            out.append((t.name, "user_id"))
    return out


def all_statements(tables: Iterable[tuple[str, str]]) -> list[str]:
    stmts = role_statements()
    for table, column in tables:
        stmts += policy_statements(table, column)
    return stmts
