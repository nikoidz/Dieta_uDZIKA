"""Model zamówień, katalogu i rozliczeń."""

from pathlib import Path

from alembic import op

revision = "0001_schema"
down_revision = None
branch_labels = None
depends_on = None
HERE = Path(__file__).parent


def upgrade():
    for name in ("0001_schema.sql", "0001_constraints.sql"):
        op.get_bind().exec_driver_sql((HERE / name).read_text(encoding="utf-8"))


def downgrade():
    schema = (HERE / "0001_schema.sql").read_text(encoding="utf-8")
    tables = [
        line.split()[2]
        for line in schema.splitlines()
        if line.startswith("CREATE TABLE ")
    ]
    op.execute("DROP TABLE " + ", ".join(tables))
    op.execute("DROP FUNCTION reject_ledger_edit()")
