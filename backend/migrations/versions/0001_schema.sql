CREATE TABLE "users" (
  "id" uuid PRIMARY KEY,
  "first_name" text NOT NULL,
  "last_name" text NOT NULL,
  "birth_date" date NOT NULL,
  "email" text NOT NULL,
  "password_hash" text NOT NULL,
  "role" text NOT NULL,
  "account_status" text NOT NULL,
  "email_verified" boolean NOT NULL,
  "created_at" timestamptz NOT NULL,
  "updated_at" timestamptz NOT NULL,
  "last_login_at" timestamptz,
  "deleted_at" timestamptz,
  CHECK (role IN ('CUSTOMER','ADMIN')),
  CHECK (account_status IN ('UNVERIFIED','ACTIVE','DELETED'))
);

CREATE TABLE "refresh_tokens" (
  "id" uuid PRIMARY KEY,
  "user_id" uuid NOT NULL,
  "family_id" uuid NOT NULL,
  "token_hash" text UNIQUE NOT NULL,
  "expires_at" timestamptz NOT NULL,
  "revoked_at" timestamptz,
  "created_at" timestamptz NOT NULL
);

CREATE TABLE "email_verification_tokens" (
  "id" uuid PRIMARY KEY,
  "user_id" uuid NOT NULL,
  "token_hash" text UNIQUE NOT NULL,
  "created_at" timestamptz NOT NULL,
  "expires_at" timestamptz NOT NULL,
  "used_at" timestamptz
);

CREATE TABLE "password_reset_tokens" (
  "id" uuid PRIMARY KEY,
  "user_id" uuid NOT NULL,
  "token_hash" text UNIQUE NOT NULL,
  "created_at" timestamptz NOT NULL,
  "expires_at" timestamptz NOT NULL,
  "used_at" timestamptz
);

CREATE TABLE "email_change_tokens" (
  "id" uuid PRIMARY KEY,
  "user_id" uuid NOT NULL,
  "token_hash" text UNIQUE NOT NULL,
  "created_at" timestamptz NOT NULL,
  "expires_at" timestamptz NOT NULL,
  "used_at" timestamptz,
  "new_email" text NOT NULL
);

CREATE TABLE "delivery_regions" (
  "id" uuid PRIMARY KEY,
  "name" text UNIQUE NOT NULL,
  "latitude" numeric(9,6) NOT NULL,
  "longitude" numeric(9,6) NOT NULL,
  "radius_km" numeric(14,3) NOT NULL,
  CHECK (latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180),
  CHECK (radius_km = 50)
);

CREATE TABLE "geocoding_cache" (
  "id" uuid PRIMARY KEY,
  "query_hash" text NOT NULL,
  "provider" text NOT NULL,
  "latitude" numeric(9,6) NOT NULL,
  "longitude" numeric(9,6) NOT NULL,
  "expires_at" timestamptz NOT NULL
);

CREATE TABLE "addresses" (
  "id" uuid PRIMARY KEY,
  "user_id" uuid NOT NULL,
  "label" text NOT NULL,
  "city" text NOT NULL,
  "postal_code" text NOT NULL,
  "street" text,
  "building" text NOT NULL,
  "apartment" text,
  "instructions" text,
  "is_default" boolean NOT NULL,
  "region_id" uuid NOT NULL,
  "distance_km" numeric(14,3) NOT NULL,
  "latitude" numeric(9,6) NOT NULL,
  "longitude" numeric(9,6) NOT NULL,
  "verified_at" timestamptz NOT NULL,
  "updated_at" timestamptz NOT NULL,
  "archived_at" timestamptz,
  CHECK (distance_km BETWEEN 0 AND 50)
);

CREATE TABLE "diets" (
  "id" uuid PRIMARY KEY,
  "slug" text UNIQUE NOT NULL,
  "name" text NOT NULL,
  "short_description" text NOT NULL,
  "full_description" text NOT NULL,
  "base_price_grosz" bigint NOT NULL,
  "image_reference" text NOT NULL,
  "dietary_rules" jsonb NOT NULL,
  "is_active" boolean NOT NULL
);

CREATE TABLE "diet_variants" (
  "id" uuid PRIMARY KEY,
  "diet_id" uuid NOT NULL,
  "kcal" integer NOT NULL,
  CHECK (kcal IN (1000,1250,1500,1750,2000,2250,2500))
);

CREATE TABLE "ingredients" (
  "id" uuid PRIMARY KEY,
  "name" text UNIQUE NOT NULL,
  "classifications" jsonb NOT NULL,
  "kcal_100g" numeric(14,3) NOT NULL,
  "protein_100g" numeric(14,3) NOT NULL,
  "fat_100g" numeric(14,3) NOT NULL,
  "carbs_100g" numeric(14,3) NOT NULL,
  "fibre_100g" numeric(14,3) NOT NULL
);

CREATE TABLE "allergens" (
  "id" uuid PRIMARY KEY,
  "code" text UNIQUE NOT NULL,
  "name" text NOT NULL
);

CREATE TABLE "ingredient_allergens" (
  "id" uuid PRIMARY KEY,
  "ingredient_id" uuid NOT NULL,
  "allergen_id" uuid NOT NULL
);

CREATE TABLE "meals" (
  "id" uuid PRIMARY KEY,
  "name" text NOT NULL,
  "category" text NOT NULL,
  "description" text NOT NULL,
  "image_reference" text NOT NULL,
  "is_active" boolean NOT NULL
);

CREATE TABLE "meal_ingredients" (
  "id" uuid PRIMARY KEY,
  "meal_id" uuid NOT NULL,
  "ingredient_id" uuid NOT NULL,
  "grams" numeric(14,3) NOT NULL,
  "scalable" boolean NOT NULL,
  "min_grams" numeric(14,3),
  "max_grams" numeric(14,3),
  CHECK (grams > 0),
  CHECK (max_grams IS NULL OR max_grams >= COALESCE(min_grams,0))
);

CREATE TABLE "meal_diets" (
  "id" uuid PRIMARY KEY,
  "meal_id" uuid NOT NULL,
  "diet_id" uuid NOT NULL
);

CREATE TABLE "menu_cycles" (
  "id" uuid PRIMARY KEY,
  "version" integer UNIQUE NOT NULL,
  "reference_date" date NOT NULL,
  "seed" bigint NOT NULL,
  "effective_from" date NOT NULL,
  "effective_until" date
);

CREATE TABLE "daily_menus" (
  "id" uuid PRIMARY KEY,
  "cycle_id" uuid NOT NULL,
  "diet_id" uuid NOT NULL,
  "cycle_day" integer NOT NULL,
  CHECK (cycle_day BETWEEN 1 AND 28)
);

CREATE TABLE "daily_menu_meals" (
  "id" uuid PRIMARY KEY,
  "daily_menu_id" uuid NOT NULL,
  "meal_id" uuid NOT NULL,
  "slot" text NOT NULL,
  CHECK (slot IN ('BREAKFAST','SECOND_BREAKFAST','LUNCH','SNACK','DINNER'))
);

CREATE TABLE "order_quotes" (
  "id" uuid PRIMARY KEY,
  "user_id" uuid NOT NULL,
  "variant_id" uuid NOT NULL,
  "address_id" uuid NOT NULL,
  "promotion_id" uuid,
  "choices" jsonb NOT NULL,
  "price_snapshot" jsonb NOT NULL,
  "expires_at" timestamptz NOT NULL,
  "created_at" timestamptz NOT NULL
);

CREATE TABLE "orders" (
  "id" uuid PRIMARY KEY,
  "user_id" uuid NOT NULL,
  "quote_id" uuid UNIQUE NOT NULL,
  "order_number" text UNIQUE NOT NULL,
  "initial_variant_id" uuid NOT NULL,
  "initial_days_count" integer NOT NULL,
  "base_grosz" bigint NOT NULL,
  "discount_percent" integer NOT NULL,
  "discount_grosz" bigint NOT NULL,
  "points_used_units" bigint NOT NULL,
  "payment_grosz" bigint NOT NULL,
  "renewal_token_id" uuid,
  "status" text NOT NULL,
  "created_at" timestamptz NOT NULL,
  "expires_at" timestamptz NOT NULL,
  "paid_at" timestamptz,
  "completed_at" timestamptz,
  CHECK (initial_days_count > 0),
  CHECK (base_grosz >= 0 AND discount_grosz >= 0 AND points_used_units >= 0 AND payment_grosz >= 0),
  CHECK (base_grosz = discount_grosz + points_used_units + payment_grosz),
  CHECK (discount_percent IN (0,5,10,15)),
  CHECK (status IN ('PENDING_PAYMENT','PAID','ACTIVE','COMPLETED','CANCELLED','EXPIRED'))
);

CREATE TABLE "order_days" (
  "id" uuid PRIMARY KEY,
  "order_id" uuid NOT NULL,
  "delivery_date" date NOT NULL,
  "variant_id" uuid NOT NULL,
  "daily_menu_id" uuid NOT NULL,
  "version" integer NOT NULL,
  "status" text NOT NULL,
  "original_value_grosz" bigint NOT NULL,
  "settled_value_grosz" bigint NOT NULL,
  "nutrition_snapshot" jsonb NOT NULL,
  "address_snapshot" jsonb NOT NULL,
  "diet_name_snapshot" text NOT NULL,
  "created_at" timestamptz NOT NULL,
  "updated_at" timestamptz NOT NULL,
  CHECK (version > 0),
  CHECK (original_value_grosz >= 0 AND settled_value_grosz >= 0),
  CHECK (status IN ('SCHEDULED','COMPLETED','CANCELLED'))
);

CREATE TABLE "order_day_meals" (
  "id" uuid PRIMARY KEY,
  "day_id" uuid NOT NULL,
  "meal_id" uuid NOT NULL,
  "slot" text NOT NULL,
  "included" boolean NOT NULL,
  "allocated_grosz" bigint NOT NULL,
  "name" text NOT NULL,
  "weight_g" numeric(14,3) NOT NULL,
  "nutrition_snapshot" jsonb NOT NULL,
  "ingredients_snapshot" jsonb NOT NULL,
  "allergens_snapshot" jsonb NOT NULL,
  "image_reference" text NOT NULL,
  CHECK (weight_g > 0 AND allocated_grosz >= 0)
);

CREATE TABLE "order_modifications" (
  "id" uuid PRIMARY KEY,
  "order_id" uuid NOT NULL,
  "actor_id" uuid NOT NULL,
  "kind" text NOT NULL,
  "status" text NOT NULL,
  "requested_points_units" bigint NOT NULL,
  "refund_units" bigint NOT NULL,
  "surcharge_grosz" bigint NOT NULL,
  "payable_grosz" bigint NOT NULL,
  "created_at" timestamptz NOT NULL,
  "expires_at" timestamptz NOT NULL,
  "applied_at" timestamptz,
  CHECK (refund_units >= 0 AND surcharge_grosz >= 0 AND requested_points_units >= 0 AND payable_grosz >= 0),
  CHECK (refund_units = 0 OR surcharge_grosz = 0),
  CHECK (status IN ('QUOTED','PENDING_PAYMENT','APPLIED','FAILED','CANCELLED','EXPIRED'))
);

CREATE TABLE "modification_days" (
  "id" uuid PRIMARY KEY,
  "modification_id" uuid NOT NULL,
  "day_id" uuid NOT NULL,
  "expected_version" integer NOT NULL,
  "proposed_snapshot" jsonb NOT NULL,
  "previous_snapshot" jsonb NOT NULL
);

CREATE TABLE "order_change_history" (
  "id" uuid PRIMARY KEY,
  "modification_id" uuid NOT NULL,
  "day_id" uuid NOT NULL,
  "actor_id" uuid NOT NULL,
  "before_snapshot" jsonb NOT NULL,
  "after_snapshot" jsonb NOT NULL,
  "refund_units" bigint NOT NULL,
  "surcharge_grosz" bigint NOT NULL,
  "occurred_at" timestamptz NOT NULL
);

CREATE TABLE "payments" (
  "id" uuid PRIMARY KEY,
  "order_id" uuid,
  "modification_id" uuid,
  "provider" text NOT NULL,
  "provider_transaction_id" bigint,
  "session_id" text UNIQUE NOT NULL,
  "amount_grosz" bigint NOT NULL,
  "currency" text NOT NULL,
  "status" text NOT NULL,
  "created_at" timestamptz NOT NULL,
  "verified_at" timestamptz,
  CHECK (num_nonnulls(order_id, modification_id) = 1),
  CHECK (currency = 'PLN' AND amount_grosz > 0),
  CHECK (status IN ('PENDING','VERIFIED','FAILED','CANCELLED','EXPIRED','REVIEW'))
);

CREATE TABLE "payment_events" (
  "id" uuid PRIMARY KEY,
  "payment_id" uuid NOT NULL,
  "event_key" text UNIQUE NOT NULL,
  "kind" text NOT NULL,
  "received_at" timestamptz NOT NULL,
  "processed_at" timestamptz,
  "result" text
);

CREATE TABLE "loyalty_wallets" (
  "id" uuid PRIMARY KEY,
  "user_id" uuid UNIQUE NOT NULL,
  "created_at" timestamptz NOT NULL
);

CREATE TABLE "loyalty_point_lots" (
  "id" uuid PRIMARY KEY,
  "wallet_id" uuid NOT NULL,
  "initial_units" bigint NOT NULL,
  "issued_at" timestamptz NOT NULL,
  "expires_on" date NOT NULL,
  CHECK (initial_units > 0)
);

CREATE TABLE "loyalty_transactions" (
  "id" uuid PRIMARY KEY,
  "lot_id" uuid NOT NULL,
  "order_id" uuid,
  "modification_id" uuid,
  "day_id" uuid,
  "kind" text NOT NULL,
  "delta_units" bigint NOT NULL,
  "event_key" text UNIQUE NOT NULL,
  "occurred_at" timestamptz NOT NULL,
  CHECK ((kind IN ('SPEND','EXPIRE') AND delta_units < 0) OR (kind IN ('GRANT','RESTORE') AND delta_units > 0))
);

CREATE TABLE "loyalty_reservations" (
  "id" uuid PRIMARY KEY,
  "wallet_id" uuid NOT NULL,
  "order_id" uuid,
  "modification_id" uuid,
  "status" text NOT NULL,
  "created_at" timestamptz NOT NULL,
  "expires_at" timestamptz NOT NULL,
  CHECK (num_nonnulls(order_id, modification_id) = 1),
  CHECK (status IN ('HELD','CONSUMED','RELEASED','EXPIRED'))
);

CREATE TABLE "loyalty_point_allocations" (
  "id" uuid PRIMARY KEY,
  "reservation_id" uuid NOT NULL,
  "lot_id" uuid NOT NULL,
  "units" bigint NOT NULL,
  "spend_tx_id" uuid,
  CHECK (units > 0)
);

CREATE TABLE "meal_funding" (
  "id" uuid PRIMARY KEY,
  "day_meal_id" uuid NOT NULL,
  "payment_id" uuid,
  "allocation_id" uuid,
  "funded_units" bigint NOT NULL,
  "returned_units" bigint NOT NULL,
  CHECK (num_nonnulls(payment_id, allocation_id) = 1),
  CHECK (funded_units > 0 AND returned_units BETWEEN 0 AND funded_units)
);

CREATE TABLE "discount_tokens" (
  "id" uuid PRIMARY KEY,
  "user_id" uuid NOT NULL,
  "source_order_id" uuid NOT NULL,
  "token_hash" text UNIQUE NOT NULL,
  "percent" integer NOT NULL,
  "expires_at" timestamptz NOT NULL,
  "issued_at" timestamptz NOT NULL,
  "reserved_order_id" uuid,
  "used_order_id" uuid,
  CHECK (percent = 10)
);

CREATE TABLE "notification_outbox" (
  "id" uuid PRIMARY KEY,
  "user_id" uuid NOT NULL,
  "event_key" text UNIQUE NOT NULL,
  "template" text NOT NULL,
  "encrypted_payload" text NOT NULL,
  "status" text NOT NULL,
  "attempts" integer NOT NULL,
  "next_attempt_at" timestamptz NOT NULL,
  "created_at" timestamptz NOT NULL
);

CREATE TABLE "email_notifications" (
  "id" uuid PRIMARY KEY,
  "outbox_id" uuid NOT NULL,
  "attempt" integer NOT NULL,
  "status" text NOT NULL,
  "provider_message_id" text,
  "error_code" text,
  "attempted_at" timestamptz NOT NULL
);

CREATE TABLE "scheduled_job_runs" (
  "id" uuid PRIMARY KEY,
  "job_name" text NOT NULL,
  "period_key" text NOT NULL,
  "status" text NOT NULL,
  "started_at" timestamptz NOT NULL,
  "lease_until" timestamptz NOT NULL,
  "finished_at" timestamptz
);

CREATE TABLE "audit_logs" (
  "id" uuid PRIMARY KEY,
  "actor_id" uuid,
  "action" text NOT NULL,
  "entity_type" text NOT NULL,
  "entity_id" uuid NOT NULL,
  "request_id" uuid NOT NULL,
  "occurred_at" timestamptz NOT NULL
);

CREATE TABLE "idempotency_keys" (
  "id" uuid PRIMARY KEY,
  "user_id" uuid NOT NULL,
  "operation" text NOT NULL,
  "client_key" uuid NOT NULL,
  "request_hash" text NOT NULL,
  "http_status" integer NOT NULL,
  "response_snapshot" jsonb NOT NULL,
  "created_at" timestamptz NOT NULL
);

CREATE INDEX ON "users" ("email");

CREATE INDEX ON "refresh_tokens" ("family_id");

CREATE INDEX ON "refresh_tokens" ("user_id", "expires_at");

CREATE INDEX ON "email_verification_tokens" ("user_id", "expires_at");

CREATE INDEX ON "password_reset_tokens" ("user_id", "expires_at");

CREATE INDEX ON "email_change_tokens" ("user_id", "expires_at");

CREATE UNIQUE INDEX ON "geocoding_cache" ("provider", "query_hash");

CREATE INDEX ON "geocoding_cache" ("expires_at");

CREATE INDEX ON "addresses" ("user_id");

CREATE UNIQUE INDEX ON "diet_variants" ("diet_id", "kcal");

CREATE UNIQUE INDEX ON "ingredient_allergens" ("ingredient_id", "allergen_id");

CREATE UNIQUE INDEX ON "meal_ingredients" ("meal_id", "ingredient_id");

CREATE UNIQUE INDEX ON "meal_diets" ("meal_id", "diet_id");

CREATE UNIQUE INDEX ON "daily_menus" ("cycle_id", "diet_id", "cycle_day");

CREATE UNIQUE INDEX ON "daily_menu_meals" ("daily_menu_id", "slot");

CREATE INDEX ON "order_quotes" ("user_id", "expires_at");

CREATE INDEX ON "orders" ("user_id", "created_at");

CREATE INDEX ON "orders" ("status", "expires_at");

CREATE UNIQUE INDEX ON "order_days" ("order_id", "delivery_date");

CREATE INDEX ON "order_days" ("delivery_date", "status");

CREATE UNIQUE INDEX ON "order_day_meals" ("day_id", "slot");

CREATE INDEX ON "order_modifications" ("order_id", "created_at");

CREATE INDEX ON "order_modifications" ("status", "expires_at");

CREATE UNIQUE INDEX ON "modification_days" ("modification_id", "day_id");

CREATE INDEX ON "modification_days" ("day_id");

CREATE UNIQUE INDEX ON "order_change_history" ("modification_id", "day_id");

CREATE INDEX ON "order_change_history" ("day_id", "occurred_at");

CREATE UNIQUE INDEX ON "payments" ("provider", "provider_transaction_id");

CREATE INDEX ON "payments" ("order_id");

CREATE INDEX ON "payments" ("modification_id");

CREATE INDEX ON "payments" ("status", "created_at");

CREATE INDEX ON "payment_events" ("payment_id", "received_at");

CREATE INDEX ON "loyalty_point_lots" ("wallet_id", "expires_on", "issued_at");

CREATE INDEX ON "loyalty_transactions" ("lot_id", "occurred_at");

CREATE INDEX ON "loyalty_reservations" ("wallet_id", "status");

CREATE INDEX ON "loyalty_reservations" ("status", "expires_at");

CREATE UNIQUE INDEX ON "loyalty_point_allocations" ("reservation_id", "lot_id");

CREATE INDEX ON "loyalty_point_allocations" ("lot_id");

CREATE INDEX ON "meal_funding" ("day_meal_id");

CREATE INDEX ON "discount_tokens" ("user_id", "expires_at");

CREATE UNIQUE INDEX ON "discount_tokens" ("source_order_id");

CREATE INDEX ON "notification_outbox" ("status", "next_attempt_at");

CREATE UNIQUE INDEX ON "email_notifications" ("outbox_id", "attempt");

CREATE UNIQUE INDEX ON "scheduled_job_runs" ("job_name", "period_key");

CREATE INDEX ON "audit_logs" ("entity_type", "entity_id");

CREATE INDEX ON "audit_logs" ("actor_id", "occurred_at");

CREATE UNIQUE INDEX ON "idempotency_keys" ("user_id", "operation", "client_key");

COMMENT ON TABLE "users" IS 'Profil i stan konta. Unikalny znormalizowany e-mail aktywnego użytkownika.';

COMMENT ON TABLE "refresh_tokens" IS 'Rotowane sesje. Unieważnienie rodziny kończy sesję na urządzeniu.';

COMMENT ON TABLE "email_verification_tokens" IS 'Jednorazowy token. Użycie wymaga braku used_at i aktualnego terminu ważności.';

COMMENT ON TABLE "password_reset_tokens" IS 'Jednorazowy token. Użycie wymaga braku used_at i aktualnego terminu ważności.';

COMMENT ON TABLE "email_change_tokens" IS 'Jednorazowy token. Użycie wymaga braku used_at i aktualnego terminu ważności.';

COMMENT ON TABLE "delivery_regions" IS 'Punkty referencyjne osiemnastu miast z promieniem 50 km.';

COMMENT ON TABLE "geocoding_cache" IS 'Klucz powstaje z ujednoliconego adresu i dostawcy. Wartość nie zawiera danych klienta.';

COMMENT ON TABLE "addresses" IS 'Książka adresowa klienta. Jednocześnie co najwyżej jeden adres domyślny.';

COMMENT ON TABLE "diets" IS 'Katalog ośmiu diet. Reguły dietetyczne zawierają limity makro i zakazane klasy składników.';

COMMENT ON TABLE "diet_variants" IS 'Siedem dopuszczalnych kaloryczności w diecie.';

COMMENT ON TABLE "ingredients" IS 'Wartości na 100 g. Jednostka referencyjna g. Klasyfikacja obejmuje pochodzenie i ograniczenia diet.';

COMMENT ON TABLE "allergens" IS 'Słownik alergenów.';

COMMENT ON TABLE "ingredient_allergens" IS 'Alergen składnika.';

COMMENT ON TABLE "meals" IS 'Receptura bazowa. Sumy żywieniowe wynikają ze składników.';

COMMENT ON TABLE "meal_ingredients" IS 'Bazowa gramatura składnika i ograniczenia skalowania.';

COMMENT ON TABLE "meal_diets" IS 'Zgodność receptury z regułami diety, ponownie sprawdzana po zmianie składników.';

COMMENT ON TABLE "menu_cycles" IS 'Wersjonowany cykl ze wspólną datą odniesienia i deterministycznym ziarnem.';

COMMENT ON TABLE "daily_menus" IS 'Jeden bazowy dzień dla diety i wersji. Kaloryczność skaluje porcje.';

COMMENT ON TABLE "daily_menu_meals" IS 'Po jednym posiłku w każdej z pięciu kategorii dnia.';

COMMENT ON TABLE "order_quotes" IS 'Wycena zakupu z niezmiennym wyborem, wyliczeniami i terminem przydatności.';

COMMENT ON TABLE "orders" IS 'Zamówienie i jego pierwotne rozliczenie. quote_id jest jednorazowe.';

COMMENT ON TABLE "order_days" IS 'Tożsamość dostawy pozostaje stała przy zmianie daty. Wersja rośnie przy każdej zmianie.';

COMMENT ON TABLE "order_day_meals" IS 'Porcja przypisana do stabilnego miejsca w dostawie. Zachowuje wartość usuniętej porcji do wyceny przywrócenia.';

COMMENT ON TABLE "order_modifications" IS 'Wycena zmiany, propozycja i stan realizacji. Jedna modyfikacja może objąć grupę dni.';

COMMENT ON TABLE "modification_days" IS 'Dni i wersje objęte propozycją. Przechowuje podgląd skutków i stan przed zmianą.';

COMMENT ON TABLE "order_change_history" IS 'Niezmienny zapis wykonania zmiany, także porcji, adresu i źródeł finansowania.';

COMMENT ON TABLE "payments" IS 'Jedna próba rozlicza zamówienie albo modyfikację. Rozstrzygnięcie finansowe jest jednokrotne.';

COMMENT ON TABLE "payment_events" IS 'Zdarzenia bramki i weryfikacji. Klucz deduplikacji obejmuje rodzaj i identyfikator zdarzenia.';

COMMENT ON TABLE "loyalty_wallets" IS 'Jeden portfel na konto, wiersz służy do synchronizacji księgowań.';

COMMENT ON TABLE "loyalty_point_lots" IS 'Partia z oryginalną datą ważności. Saldo wynika z wpisów księgi.';

COMMENT ON TABLE "loyalty_transactions" IS 'Niezmienny zapis jednej partii: GRANT, SPEND, RESTORE albo EXPIRE. Kwota ze znakiem.';

COMMENT ON TABLE "loyalty_reservations" IS 'Rezerwacja do jednego zakupu lub dopłaty, potwierdzana albo zwalniana.';

COMMENT ON TABLE "loyalty_point_allocations" IS 'Podział rezerwacji na partie FEFO, powiązany po rozliczeniu z wpisem SPEND.';

COMMENT ON TABLE "meal_funding" IS 'Pochodzenie środków dla porcji. Wkład pieniężny wskazuje płatność, punktowy alokację partii.';

COMMENT ON TABLE "discount_tokens" IS 'Oferta przedłużenia przypisana do klienta i zamówienia źródłowego. Zużycie po rozliczeniu zakupu.';

COMMENT ON TABLE "notification_outbox" IS 'Zlecenie wiadomości zapisane w transakcji domenowej. Dane do dostarczenia chronione do czasu wysyłki.';

COMMENT ON TABLE "email_notifications" IS 'Zapis wyników poszczególnych prób wysyłki.';

COMMENT ON TABLE "scheduled_job_runs" IS 'Historia i blokada okresu wykonania zadania z możliwością wznowienia.';

COMMENT ON TABLE "audit_logs" IS 'Dziennik operacji administracyjnych i finansowych bez tokenów i danych uwierzytelniających.';

COMMENT ON TABLE "idempotency_keys" IS 'Odtworzenie wyniku ponowionego żądania oraz wykrycie zmiany jego treści.';

ALTER TABLE "refresh_tokens" ADD FOREIGN KEY ("user_id") REFERENCES "users" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "email_verification_tokens" ADD FOREIGN KEY ("user_id") REFERENCES "users" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "password_reset_tokens" ADD FOREIGN KEY ("user_id") REFERENCES "users" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "email_change_tokens" ADD FOREIGN KEY ("user_id") REFERENCES "users" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "addresses" ADD FOREIGN KEY ("user_id") REFERENCES "users" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "addresses" ADD FOREIGN KEY ("region_id") REFERENCES "delivery_regions" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "diet_variants" ADD FOREIGN KEY ("diet_id") REFERENCES "diets" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "ingredient_allergens" ADD FOREIGN KEY ("ingredient_id") REFERENCES "ingredients" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "ingredient_allergens" ADD FOREIGN KEY ("allergen_id") REFERENCES "allergens" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "meal_ingredients" ADD FOREIGN KEY ("meal_id") REFERENCES "meals" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "meal_ingredients" ADD FOREIGN KEY ("ingredient_id") REFERENCES "ingredients" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "meal_diets" ADD FOREIGN KEY ("meal_id") REFERENCES "meals" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "meal_diets" ADD FOREIGN KEY ("diet_id") REFERENCES "diets" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "daily_menus" ADD FOREIGN KEY ("cycle_id") REFERENCES "menu_cycles" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "daily_menus" ADD FOREIGN KEY ("diet_id") REFERENCES "diets" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "daily_menu_meals" ADD FOREIGN KEY ("daily_menu_id") REFERENCES "daily_menus" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "daily_menu_meals" ADD FOREIGN KEY ("meal_id") REFERENCES "meals" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "order_quotes" ADD FOREIGN KEY ("user_id") REFERENCES "users" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "order_quotes" ADD FOREIGN KEY ("variant_id") REFERENCES "diet_variants" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "order_quotes" ADD FOREIGN KEY ("address_id") REFERENCES "addresses" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "order_quotes" ADD FOREIGN KEY ("promotion_id") REFERENCES "discount_tokens" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "orders" ADD FOREIGN KEY ("user_id") REFERENCES "users" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "orders" ADD FOREIGN KEY ("quote_id") REFERENCES "order_quotes" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "orders" ADD FOREIGN KEY ("initial_variant_id") REFERENCES "diet_variants" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "orders" ADD FOREIGN KEY ("renewal_token_id") REFERENCES "discount_tokens" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "order_days" ADD FOREIGN KEY ("order_id") REFERENCES "orders" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "order_days" ADD FOREIGN KEY ("variant_id") REFERENCES "diet_variants" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "order_days" ADD FOREIGN KEY ("daily_menu_id") REFERENCES "daily_menus" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "order_day_meals" ADD FOREIGN KEY ("day_id") REFERENCES "order_days" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "order_day_meals" ADD FOREIGN KEY ("meal_id") REFERENCES "meals" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "order_modifications" ADD FOREIGN KEY ("order_id") REFERENCES "orders" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "order_modifications" ADD FOREIGN KEY ("actor_id") REFERENCES "users" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "modification_days" ADD FOREIGN KEY ("modification_id") REFERENCES "order_modifications" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "modification_days" ADD FOREIGN KEY ("day_id") REFERENCES "order_days" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "order_change_history" ADD FOREIGN KEY ("modification_id") REFERENCES "order_modifications" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "order_change_history" ADD FOREIGN KEY ("day_id") REFERENCES "order_days" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "order_change_history" ADD FOREIGN KEY ("actor_id") REFERENCES "users" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "payments" ADD FOREIGN KEY ("order_id") REFERENCES "orders" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "payments" ADD FOREIGN KEY ("modification_id") REFERENCES "order_modifications" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "payment_events" ADD FOREIGN KEY ("payment_id") REFERENCES "payments" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "loyalty_wallets" ADD FOREIGN KEY ("user_id") REFERENCES "users" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "loyalty_point_lots" ADD FOREIGN KEY ("wallet_id") REFERENCES "loyalty_wallets" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "loyalty_transactions" ADD FOREIGN KEY ("lot_id") REFERENCES "loyalty_point_lots" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "loyalty_transactions" ADD FOREIGN KEY ("order_id") REFERENCES "orders" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "loyalty_transactions" ADD FOREIGN KEY ("modification_id") REFERENCES "order_modifications" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "loyalty_transactions" ADD FOREIGN KEY ("day_id") REFERENCES "order_days" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "loyalty_reservations" ADD FOREIGN KEY ("wallet_id") REFERENCES "loyalty_wallets" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "loyalty_reservations" ADD FOREIGN KEY ("order_id") REFERENCES "orders" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "loyalty_reservations" ADD FOREIGN KEY ("modification_id") REFERENCES "order_modifications" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "loyalty_point_allocations" ADD FOREIGN KEY ("reservation_id") REFERENCES "loyalty_reservations" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "loyalty_point_allocations" ADD FOREIGN KEY ("lot_id") REFERENCES "loyalty_point_lots" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "loyalty_point_allocations" ADD FOREIGN KEY ("spend_tx_id") REFERENCES "loyalty_transactions" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "meal_funding" ADD FOREIGN KEY ("day_meal_id") REFERENCES "order_day_meals" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "meal_funding" ADD FOREIGN KEY ("payment_id") REFERENCES "payments" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "meal_funding" ADD FOREIGN KEY ("allocation_id") REFERENCES "loyalty_point_allocations" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "discount_tokens" ADD FOREIGN KEY ("user_id") REFERENCES "users" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "discount_tokens" ADD FOREIGN KEY ("source_order_id") REFERENCES "orders" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "discount_tokens" ADD FOREIGN KEY ("reserved_order_id") REFERENCES "orders" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "discount_tokens" ADD FOREIGN KEY ("used_order_id") REFERENCES "orders" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "notification_outbox" ADD FOREIGN KEY ("user_id") REFERENCES "users" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "email_notifications" ADD FOREIGN KEY ("outbox_id") REFERENCES "notification_outbox" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "audit_logs" ADD FOREIGN KEY ("actor_id") REFERENCES "users" ("id") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "idempotency_keys" ADD FOREIGN KEY ("user_id") REFERENCES "users" ("id") DEFERRABLE INITIALLY IMMEDIATE;
