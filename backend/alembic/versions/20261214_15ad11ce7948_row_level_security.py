"""row level security

Creates the role `autolife_app` (no login, can't bypass RLS), gives it read/write access to the
tables, and adds an owner-only policy to every personal table. The app switches each
signed-in transaction to that role (see app/db/rls.py). The SQL is written out here, not
imported, so this migration never changes after the fact. New tables need their own policy:
tests/test_rls.py fails if one is missing.

Revision ID: 15ad11ce7948
Revises: ae3f4590373d
Create Date: 2026-12-14 17:30:00

"""
from typing import Sequence, Union

from alembic import op

revision: str = "15ad11ce7948"
down_revision: Union[str, Sequence[str], None] = "ae3f4590373d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ROLE = "autolife_app"

TABLES = [
    ("users", "id"),
    ("action_approvals", "user_id"),
    ("activity_logs", "user_id"),
    ("ai_tool_permissions", "user_id"),
    ("automation_run_steps", "user_id"),
    ("automation_runs", "user_id"),
    ("automation_workflows", "user_id"),
    ("calendar_events", "user_id"),
    ("connected_accounts", "user_id"),
    ("conversations", "user_id"),
    ("goals", "user_id"),
    ("habit_logs", "user_id"),
    ("habits", "user_id"),
    ("journal_entries", "user_id"),
    ("memories", "user_id"),
    ("messages", "user_id"),
    ("milestones", "user_id"),
    ("notifications", "user_id"),
    ("oauth_credentials", "user_id"),
    ("reminders", "user_id"),
    ("sessions", "user_id"),
    ("subtasks", "user_id"),
    ("tasks", "user_id"),
    ("tool_executions", "user_id"),
    ("user_ai_settings", "user_id"),
    ("user_preferences", "user_id"),
    ("user_profiles", "user_id"),
]


def upgrade() -> None:
    op.execute(
        f"""DO $$ BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{ROLE}') THEN
                CREATE ROLE {ROLE} NOLOGIN NOINHERIT NOBYPASSRLS;
            END IF;
        END $$"""
    )
    op.execute(f"GRANT {ROLE} TO CURRENT_USER")
    op.execute(f"GRANT USAGE ON SCHEMA public TO {ROLE}")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {ROLE}")
    op.execute(f"REVOKE ALL ON alembic_version FROM {ROLE}")
    op.execute(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {ROLE}")
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {ROLE}"
    )
    op.execute(
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO {ROLE}"
    )
    op.execute(
        """CREATE OR REPLACE FUNCTION app_current_user_id() RETURNS uuid
            LANGUAGE sql STABLE AS
            $$ SELECT nullif(current_setting('app.user_id', true), '')::uuid $$"""
    )
    for table, column in TABLES:
        check = f"{column} = app_current_user_id()"
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY owner_only ON {table} TO {ROLE} USING ({check}) WITH CHECK ({check})"
        )


def downgrade() -> None:
    for table, _ in TABLES:
        op.execute(f"DROP POLICY IF EXISTS owner_only ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    op.execute("DROP FUNCTION IF EXISTS app_current_user_id()")
    op.execute(
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM {ROLE}"
    )
    op.execute(
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM {ROLE}"
    )
    op.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {ROLE}")
    op.execute(f"REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {ROLE}")
    op.execute(f"REVOKE USAGE ON SCHEMA public FROM {ROLE}")
    # The role is shared by every database on the server, so it is left in place.
