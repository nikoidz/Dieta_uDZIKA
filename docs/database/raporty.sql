-- PostgreSQL 17. Uruchamiaj na danych fikcyjnych. Każde zapytanie jest samodzielne.
-- 1. Konta, również niezweryfikowane i zanonimizowane, bez danych logowania.
SELECT id, role, account_status, email_verified, created_at, deleted_at
FROM users ORDER BY created_at, id;

-- 2. Wszystkie zamówienia i opłacone zakupy, także klienci bez zakupów.
SELECT u.id, count(o.id) AS zamowienia, count(o.paid_at) AS zakupy
FROM users u LEFT JOIN orders o ON o.user_id = u.id
WHERE u.role = 'CUSTOMER' GROUP BY u.id ORDER BY zakupy DESC, u.id;

-- 3. Powtórne zakupy w bieżącym miesiącu w Warszawie.
-- Numerujemy całą historię przed ograniczeniem okresu.
WITH zakupy AS (
  SELECT user_id, paid_at, row_number() OVER (PARTITION BY user_id ORDER BY paid_at,id) AS nr
  FROM orders WHERE paid_at IS NOT NULL
)
SELECT count(*) AS kolejne_zakupy, count(DISTINCT user_id) AS powracajacy_klienci
FROM zakupy WHERE nr > 1 AND date_trunc('month',paid_at AT TIME ZONE 'Europe/Warsaw')
  = date_trunc('month',now() AT TIME ZONE 'Europe/Warsaw');

-- 4. Aktualne diety według wariantów pozostałych dostaw.
SELECT d.diet_name_snapshot, v.kcal, count(DISTINCT o.id) AS zamowienia, count(*) AS dni
FROM orders o JOIN order_days d ON d.order_id=o.id JOIN diet_variants v ON v.id=d.variant_id
WHERE o.paid_at IS NOT NULL AND d.status='SCHEDULED'
  AND d.delivery_date >= (now() AT TIME ZONE 'Europe/Warsaw')::date
GROUP BY d.diet_name_snapshot, v.kcal ORDER BY dni DESC;

-- 5. Pierwotna liczba dni i stan po zmianach.
SELECT o.order_number, o.initial_days_count AS zamowiono,
  count(*) FILTER (WHERE d.status='CANCELLED') AS anulowano,
  count(*) FILTER (WHERE d.status='COMPLETED') AS zrealizowano,
  count(*) FILTER (WHERE d.status='SCHEDULED') AS zaplanowano
FROM orders o JOIN order_days d ON d.order_id=o.id
WHERE o.paid_at IS NOT NULL GROUP BY o.id ORDER BY o.order_number;

-- 6. Aktywne dostawy bez ujawniania adresów.
SELECT o.order_number, d.id, d.delivery_date, d.diet_name_snapshot,
  d.settled_value_grosz / 100.0 AS wartosc_zl
FROM orders o JOIN order_days d ON d.order_id=o.id
WHERE o.paid_at IS NOT NULL AND d.status='SCHEDULED'
  AND d.delivery_date >= (now() AT TIME ZONE 'Europe/Warsaw')::date
ORDER BY d.delivery_date, o.order_number;

-- 7. Próby zapłaty i dopłaty. Nie sumuj niezweryfikowanych prób jako przychodu.
SELECT o.order_number, p.created_at, p.provider, p.status, p.modification_id,
       p.amount_grosz / 100.0 AS kwota, p.currency, p.verified_at
FROM payments p LEFT JOIN order_modifications m ON m.id=p.modification_id
JOIN orders o ON o.id=coalesce(p.order_id,m.order_id) ORDER BY p.created_at DESC,p.id;

-- 8. Saldo do wydania. Osobne sumy zapobiegają mnożeniu zapisów przez rezerwacje.
WITH partie AS (
  SELECT l.wallet_id,
    (SELECT coalesce(sum(t.delta_units),0) FROM loyalty_transactions t WHERE t.lot_id=l.id) AS saldo,
    (SELECT coalesce(sum(a.units),0) FROM loyalty_point_allocations a
     JOIN loyalty_reservations r ON r.id=a.reservation_id
     WHERE a.lot_id=l.id AND r.status='HELD' AND r.expires_at>now()) AS blokada
  FROM loyalty_point_lots l WHERE l.issued_at<=now()
    AND l.expires_on>(now() AT TIME ZONE 'Europe/Warsaw')::date
)
SELECT w.user_id, coalesce(sum(p.saldo-p.blokada),0)/100.0 AS dostepne_pkt,
       coalesce(sum(p.blokada),0)/100.0 AS zarezerwowane_pkt
FROM loyalty_wallets w LEFT JOIN partie p ON p.wallet_id=w.id GROUP BY w.user_id;

-- 9. Wszystkie partie, w tym wygasłe. Saldo księgowe przed odjęciem rezerwacji.
SELECT w.user_id,l.id,l.issued_at,l.expires_on,coalesce(sum(t.delta_units),0)/100.0 AS saldo_pkt
FROM loyalty_wallets w JOIN loyalty_point_lots l ON l.wallet_id=w.id
LEFT JOIN loyalty_transactions t ON t.lot_id=l.id
GROUP BY w.user_id,l.id ORDER BY w.user_id,l.expires_on,l.issued_at,l.id;

-- 10. Popularność przy zakupie. Późniejsze zmiany dni nie zwiększają liczby zakupów.
SELECT d.name,count(*) AS zakupy FROM orders o
JOIN diet_variants v ON v.id=o.initial_variant_id JOIN diets d ON d.id=v.diet_id
WHERE o.paid_at IS NOT NULL GROUP BY d.id ORDER BY zakupy DESC,d.name;

-- 11. Kuchnia na dziś i jutro. Zmień zakres w CTE, aby porównać go z CSV.
WITH okres AS (SELECT (now() AT TIME ZONE 'Europe/Warsaw')::date AS od),
sumy AS (
  SELECT coalesce(i->>'ingredient_id',i->>'id')::uuid AS skladnik,
         min(i->>'name') AS nazwa, sum((i->>'grams')::numeric) AS gramy
  FROM orders o JOIN order_days d ON d.order_id=o.id
  JOIN order_day_meals m ON m.day_id=d.id AND m.included
  CROSS JOIN okres CROSS JOIN LATERAL jsonb_array_elements(m.ingredients_snapshot) i
  WHERE o.paid_at IS NOT NULL AND d.status IN ('SCHEDULED','COMPLETED')
    AND d.delivery_date BETWEEN okres.od AND okres.od+1
  GROUP BY 1
)
SELECT coalesce(k.name,s.nazwa) AS produkt, s.gramy,
       ceil(s.gramy/nullif((k.classifications->>'grams_per_piece')::numeric,0)) AS sztuki
FROM sumy s LEFT JOIN ingredients k ON k.id=s.skladnik ORDER BY produkt;
