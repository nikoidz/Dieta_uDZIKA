CREATE UNIQUE INDEX users_live_email ON users (lower(email)) WHERE deleted_at IS NULL;
CREATE UNIQUE INDEX address_default ON addresses (user_id) WHERE is_default AND archived_at IS NULL;
CREATE UNIQUE INDEX order_payment_live ON payments (order_id) WHERE status IN ('PENDING','VERIFIED');
CREATE UNIQUE INDEX modification_payment_live ON payments (modification_id) WHERE status IN ('PENDING','VERIFIED');
ALTER TABLE menu_cycles ADD CHECK (effective_until IS NULL OR effective_until >= effective_from),
    ADD EXCLUDE USING gist (daterange(effective_from, effective_until, '[]') WITH &&);
ALTER TABLE addresses ADD UNIQUE (id, user_id);
ALTER TABLE order_quotes ADD UNIQUE (id, user_id),
    ADD FOREIGN KEY (address_id, user_id) REFERENCES addresses (id, user_id);
ALTER TABLE orders ADD UNIQUE (id, user_id),
    ADD FOREIGN KEY (quote_id, user_id) REFERENCES order_quotes (id, user_id);
ALTER TABLE discount_tokens ADD UNIQUE (id, user_id),
    ADD FOREIGN KEY (source_order_id, user_id) REFERENCES orders (id, user_id),
    ADD FOREIGN KEY (reserved_order_id, user_id) REFERENCES orders (id, user_id),
    ADD FOREIGN KEY (used_order_id, user_id) REFERENCES orders (id, user_id);
ALTER TABLE order_quotes ADD FOREIGN KEY (promotion_id, user_id) REFERENCES discount_tokens (id, user_id);
ALTER TABLE orders ADD FOREIGN KEY (renewal_token_id, user_id) REFERENCES discount_tokens (id, user_id);
ALTER TABLE loyalty_point_allocations ADD UNIQUE (spend_tx_id);
CREATE UNIQUE INDEX meal_cash_source ON meal_funding (day_meal_id, payment_id);
CREATE UNIQUE INDEX meal_points_source ON meal_funding (day_meal_id, allocation_id);
CREATE UNIQUE INDEX lot_single_grant ON loyalty_transactions (lot_id) WHERE kind = 'GRANT';

CREATE FUNCTION reject_ledger_edit() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Historia księgowa jest niezmienna' USING ERRCODE = '23514';
END;
$$;
CREATE TRIGGER immutable_ledger BEFORE UPDATE OR DELETE ON loyalty_transactions
    FOR EACH ROW EXECUTE FUNCTION reject_ledger_edit();
CREATE TRIGGER immutable_history BEFORE UPDATE OR DELETE ON order_change_history
    FOR EACH ROW EXECUTE FUNCTION reject_ledger_edit();
CREATE TRIGGER immutable_audit BEFORE UPDATE OR DELETE ON audit_logs
    FOR EACH ROW EXECUTE FUNCTION reject_ledger_edit();
