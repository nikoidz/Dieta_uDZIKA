CREATE TABLE pricing_policy (
    version integer PRIMARY KEY, effective_from date NOT NULL UNIQUE,
    rules jsonb NOT NULL CHECK (jsonb_typeof(rules) = 'object')
);
INSERT INTO pricing_policy VALUES (1, '2026-01-05',
    '{"currency":"PLN","step_kcal":250,"step_grosz":400,"discount_min_days":{"1":0,"11":5,"21":10,"31":15},"renewal_percent":10,"point_unit_grosz":1,"point_validity_years":1,"slot_percent":[25,10,35,10,20]}'::jsonb);

CREATE FUNCTION check_modification_order() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (SELECT order_id FROM order_days WHERE id=NEW.day_id) IS DISTINCT FROM
       (SELECT order_id FROM order_modifications WHERE id=NEW.modification_id) THEN
        RAISE EXCEPTION 'Dostawa i zmiana należą do różnych zamówień' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER modification_order BEFORE INSERT OR UPDATE ON modification_days
    FOR EACH ROW EXECUTE FUNCTION check_modification_order();
CREATE TRIGGER history_order BEFORE INSERT ON order_change_history
    FOR EACH ROW EXECUTE FUNCTION check_modification_order();

CREATE FUNCTION check_lot(target uuid) RETURNS void LANGUAGE plpgsql AS $$
DECLARE
    capacity bigint;
    balance bigint;
    held bigint;
BEGIN
    -- Serializuje wpisy tej partii również przy równoległych rezerwacjach.
    UPDATE loyalty_point_lots SET initial_units=initial_units WHERE id=target RETURNING initial_units INTO capacity;
    SELECT coalesce(sum(delta_units), 0) INTO balance FROM loyalty_transactions WHERE lot_id=target;
    SELECT coalesce(sum(a.units), 0) INTO held FROM loyalty_point_allocations a
        JOIN loyalty_reservations r ON r.id=a.reservation_id
        WHERE a.lot_id=target AND r.status='HELD';
    IF balance NOT BETWEEN held AND capacity THEN
        RAISE EXCEPTION 'Saldo partii poza zakresem' USING ERRCODE='23514';
    END IF;
END;
$$;
CREATE FUNCTION validate_points() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    lot uuid;
    owner uuid;
    target_order uuid;
BEGIN
    IF TG_TABLE_NAME='loyalty_reservations' THEN
        SELECT user_id INTO owner FROM loyalty_wallets WHERE id=NEW.wallet_id;
        SELECT coalesce(NEW.order_id,(SELECT order_id FROM order_modifications WHERE id=NEW.modification_id))
            INTO target_order;
        IF owner IS DISTINCT FROM (SELECT user_id FROM orders WHERE id=target_order) THEN
            RAISE EXCEPTION 'Obcy portfel rezerwacji' USING ERRCODE='23514';
        END IF;
        FOR lot IN SELECT lot_id FROM loyalty_point_allocations WHERE reservation_id=NEW.id ORDER BY lot_id LOOP
            PERFORM check_lot(lot);
        END LOOP;
    ELSIF TG_TABLE_NAME='loyalty_point_allocations' THEN
        IF NOT EXISTS (SELECT 1 FROM loyalty_point_lots l JOIN loyalty_reservations r ON r.wallet_id=l.wallet_id
                       WHERE l.id=NEW.lot_id AND r.id=NEW.reservation_id
                       AND r.expires_at <= (l.expires_on::timestamp AT TIME ZONE 'Europe/Warsaw')) THEN
            RAISE EXCEPTION 'Niezgodna partia lub termin rezerwacji' USING ERRCODE='23514';
        END IF;
        IF NEW.spend_tx_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM loyalty_transactions WHERE id=NEW.spend_tx_id AND lot_id=NEW.lot_id
                  AND kind='SPEND' AND delta_units=-NEW.units) THEN
            RAISE EXCEPTION 'Niezgodne księgowanie wydatku' USING ERRCODE='23514';
        END IF;
        PERFORM check_lot(NEW.lot_id);
    ELSE
        SELECT w.user_id INTO owner FROM loyalty_point_lots l JOIN loyalty_wallets w ON w.id=l.wallet_id
            WHERE l.id=NEW.lot_id;
        IF (NEW.order_id IS NOT NULL AND owner IS DISTINCT FROM (SELECT user_id FROM orders WHERE id=NEW.order_id))
           OR (NEW.day_id IS NOT NULL AND (SELECT order_id FROM order_days WHERE id=NEW.day_id) IS DISTINCT FROM NEW.order_id)
           OR (NEW.modification_id IS NOT NULL AND (SELECT order_id FROM order_modifications WHERE id=NEW.modification_id) IS DISTINCT FROM NEW.order_id) THEN
            RAISE EXCEPTION 'Niezgodne źródło wpisu portfela' USING ERRCODE='23514';
        END IF;
        PERFORM check_lot(NEW.lot_id);
    END IF;
    RETURN NULL;
END;
$$;
CREATE CONSTRAINT TRIGGER wallet_balance AFTER INSERT ON loyalty_transactions
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION validate_points();
CREATE CONSTRAINT TRIGGER held_balance AFTER INSERT OR UPDATE ON loyalty_point_allocations
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION validate_points();
CREATE CONSTRAINT TRIGGER reservation_balance AFTER INSERT OR UPDATE ON loyalty_reservations
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION validate_points();
