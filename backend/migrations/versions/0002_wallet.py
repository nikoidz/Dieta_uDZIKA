"""Spójność portfela i konfiguracja zasad handlowych."""

from pathlib import Path

from alembic import op

revision = "0002_wallet"
down_revision = "0001_schema"
branch_labels = None
depends_on = None


def upgrade():
    op.get_bind().exec_driver_sql(
        Path(__file__).with_suffix(".sql").read_text(encoding="utf-8")
    )


def downgrade():
    for table, trigger in (
        ("loyalty_transactions", "wallet_balance"),
        ("loyalty_point_allocations", "held_balance"),
        ("loyalty_reservations", "reservation_balance"),
        ("modification_days", "modification_order"),
        ("order_change_history", "history_order"),
    ):
        op.execute(f"DROP TRIGGER {trigger} ON {table}")
    op.execute(
        "DROP FUNCTION validate_points(), check_lot(uuid), check_modification_order()"
    )
    op.execute("DROP TABLE pricing_policy")
