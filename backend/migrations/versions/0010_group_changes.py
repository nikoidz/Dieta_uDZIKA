"""Zezwól na osobny zwrot i dopłatę w jednej grupie dostaw."""

from alembic import op

revision = "0010_group_changes"
down_revision = "0009_p24_redirect"
branch_labels = None
depends_on = None


def upgrade():
    # The original migration let PostgreSQL name this two-column CHECK.
    op.execute("""
        DO $$ DECLARE old_name name; BEGIN
            SELECT c.conname INTO STRICT old_name
            FROM pg_constraint c
            WHERE c.conrelid = 'order_modifications'::regclass AND c.contype = 'c'
              AND ARRAY(SELECT a.attname::text FROM pg_attribute a
                        WHERE a.attrelid=c.conrelid AND a.attnum=ANY(c.conkey)
                        ORDER BY a.attname) = ARRAY['refund_units','surcharge_grosz'];
            EXECUTE format('ALTER TABLE order_modifications DROP CONSTRAINT %I', old_name);
        END $$;
    """)
    op.create_check_constraint(
        "change_refund_or_surcharge",
        "order_modifications",
        "kind='MODIFY_DAYS' OR refund_units=0 OR surcharge_grosz=0",
    )


def downgrade():
    op.drop_constraint(
        "change_refund_or_surcharge", "order_modifications", type_="check"
    )
    op.create_check_constraint(
        "change_refund_or_surcharge",
        "order_modifications",
        "refund_units=0 OR surcharge_grosz=0",
    )
