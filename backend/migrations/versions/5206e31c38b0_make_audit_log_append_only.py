"""make audit log append only

Revision ID: 5206e31c38b0
Revises: 2cf0305528e0
Create Date: 2026-12-30 10:15:39.507197

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5206e31c38b0'
down_revision: Union[str, Sequence[str], None] = '2cf0305528e0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        create function block_audit_changes() returns trigger language plpgsql as
        $$ begin raise exception 'audit_log is append-only'; end $$
    """)
    op.execute("""
        create trigger audit_log_no_change before update or delete or truncate
        on audit_log for each statement execute function block_audit_changes()
    """)


def downgrade() -> None:
    op.execute("drop trigger audit_log_no_change on audit_log")
    op.execute("drop function block_audit_changes()")
