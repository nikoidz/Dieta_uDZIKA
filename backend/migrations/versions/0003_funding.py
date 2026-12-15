"""Powiązanie finansowania porcji ze zweryfikowaną transakcją zamówienia."""

from pathlib import Path

from alembic import op

revision = "0003_funding"
down_revision = "0002_wallet"
branch_labels = None
depends_on = None


def upgrade():
    op.get_bind().exec_driver_sql(
        Path(__file__).with_suffix(".sql").read_text(encoding="utf-8")
    )


def downgrade():
    op.execute("DROP TRIGGER funding_source ON meal_funding")
    op.execute("DROP FUNCTION check_funding_source()")
