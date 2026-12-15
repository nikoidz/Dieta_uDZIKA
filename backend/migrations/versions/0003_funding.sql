CREATE FUNCTION check_funding_source() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    source_order uuid;
    meal_order uuid;
    capacity bigint;
    allocated numeric;
BEGIN
    SELECT d.order_id INTO meal_order FROM order_day_meals m JOIN order_days d ON d.id=m.day_id
        WHERE m.id=NEW.day_meal_id;
    IF NEW.payment_id IS NOT NULL THEN
        SELECT coalesce(p.order_id,mod.order_id),p.amount_grosz INTO source_order,capacity
            FROM payments p LEFT JOIN order_modifications mod ON mod.id=p.modification_id
            WHERE p.id=NEW.payment_id AND p.status='VERIFIED' FOR UPDATE OF p;
        SELECT sum(funded_units) INTO allocated FROM meal_funding WHERE payment_id=NEW.payment_id;
    ELSE
        SELECT coalesce(r.order_id,mod.order_id),a.units INTO source_order,capacity
            FROM loyalty_point_allocations a JOIN loyalty_reservations r ON r.id=a.reservation_id
            LEFT JOIN order_modifications mod ON mod.id=r.modification_id
            WHERE a.id=NEW.allocation_id AND r.status='CONSUMED' AND a.spend_tx_id IS NOT NULL FOR UPDATE OF a;
        SELECT sum(funded_units) INTO allocated FROM meal_funding WHERE allocation_id=NEW.allocation_id;
    END IF;
    IF source_order IS DISTINCT FROM meal_order OR allocated > capacity THEN
        RAISE EXCEPTION 'Niezgodne zamówienie lub przekroczona kwota finansowania' USING ERRCODE='23514';
    END IF;
    RETURN NULL;
END;
$$;
CREATE CONSTRAINT TRIGGER funding_source AFTER INSERT OR UPDATE ON meal_funding
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_funding_source();
