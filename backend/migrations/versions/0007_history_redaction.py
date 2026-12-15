"""Pozwól usunąć wyłącznie adresy z historii dostaw usuniętego konta."""

from alembic import op

revision = "0007_history_redaction"
down_revision = "0006_email_change"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE FUNCTION protect_change_history() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        IF TG_OP='UPDATE' AND EXISTS (
            SELECT 1 FROM order_days d JOIN orders o ON o.id=d.order_id
            JOIN users u ON u.id=o.user_id WHERE d.id=OLD.day_id
            AND u.account_status='DELETED' AND u.deleted_at IS NOT NULL
        ) THEN
            IF (to_jsonb(NEW) - 'before_snapshot' - 'after_snapshot') =
               (to_jsonb(OLD) - 'before_snapshot' - 'after_snapshot')
               AND NEW.before_snapshot = (OLD.before_snapshot - 'address')
               AND NEW.after_snapshot = (OLD.after_snapshot - 'address') THEN
                RETURN NEW;
            END IF;
        END IF;
        RAISE EXCEPTION 'Historia zmian jest niezmienna' USING ERRCODE='23514';
    END; $$""")
    op.execute("DROP TRIGGER immutable_history ON order_change_history")
    op.execute("""CREATE TRIGGER immutable_history BEFORE UPDATE OR DELETE ON order_change_history
        FOR EACH ROW EXECUTE FUNCTION protect_change_history()""")


def downgrade():
    op.execute("DROP TRIGGER immutable_history ON order_change_history")
    op.execute("""CREATE TRIGGER immutable_history BEFORE UPDATE OR DELETE ON order_change_history
        FOR EACH ROW EXECUTE FUNCTION reject_ledger_edit()""")
    op.execute("DROP FUNCTION protect_change_history()")
