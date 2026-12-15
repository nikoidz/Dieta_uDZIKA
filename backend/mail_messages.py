"""Polskie wiadomości transakcyjne generowane z zapisanych zdarzeń."""

from decimal import Decimal
from html import escape
from uuid import UUID

from api_common import rows
from email_changes import change_link, previous_recipient
from passwords import reset_link
from point_jobs import REMINDER, reminder_message
from registration import VERIFY_TEMPLATE, verification_link
from renewals import TEMPLATE as RENEWAL
from renewals import renewal_message


def points(units):
    return f"{Decimal(units) / 100:.2f}".replace(".", ",")


def compose(recipient, subject, paragraphs):
    body = "".join(f"<p>{escape(line)}</p>" for line in paragraphs)
    html = (
        '<html lang="pl"><body style="font:16px/1.5 sans-serif;color:#203d2f">'
        '<main style="max-width:560px;margin:24px auto;padding:24px;background:#f4f6ed">'
        '<p style="color:#42664d">Dieta Udzika</p>'
        f"<h1>{escape(subject)}</h1>{body}</main></body></html>"
    )
    return {
        "to": recipient,
        "subject": subject,
        "text": "\n\n".join(paragraphs),
        "html": html,
    }


def with_link(message, link, label):
    message["text"] += "\n\n" + link
    message["html"] = message["html"].replace(
        "</main>",
        f'<p><a style="color:#294b36;font-weight:bold" href="{escape(link, quote=True)}">{escape(label)}</a></p></main>',
    )
    return message


def render_message(conn, event):
    template = event["template"]
    if template == RENEWAL:
        pending = renewal_message(conn, event)
        if pending is None:
            return None
        owner, link, token_hash = pending
        message = compose(
            owner["email"],
            "Nie uciekaj z naszego stada – odbierz 10% rabatu!",
            [
                f"Cześć, {owner['first_name']}!",
                f"Za trzy dni przypada ostatnia dostawa zamówienia {owner['order_number']}.",
                "Przez siedem dni możesz przedłużyć dietę z rabatem 10%. Wybierz dowolną dietę i kaloryczność. Jeśli rabat ilościowy będzie korzystniejszy, zastosujemy go przy zakupie.",
                "Otwórz ofertę na swoim koncie w aplikacji Dieta Udzika.",
            ],
        )
        message["renewal_digest"] = token_hash
        return with_link(message, link, "Przedłuż dietę")
    if template == "EMAIL_CHANGE_VERIFY":
        pending = change_link(conn, event)
        if pending is None:
            return None
        recipient, link = pending
        message = compose(
            recipient,
            "Potwierdź nowy adres e-mail w Diecie Udzika",
            [
                "Aby używać tego adresu do logowania, otwórz link i zatwierdź zmianę na swoim koncie. Link jest ważny 24 godziny.",
                "Jeśli prośba nie pochodzi od Ciebie, pomiń tę wiadomość.",
            ],
        )
        return with_link(message, link, "Potwierdź nowy adres")
    if template == "EMAIL_CHANGED":
        recipient = previous_recipient(conn, event)
        if recipient is None:
            return None
        return compose(
            recipient,
            "Zmieniono adres e-mail konta w Diecie Udzika",
            [
                "Ten adres przestał być loginem Twojego konta. Wszystkie wcześniejsze sesje zostały zakończone.",
                "Jeśli nie rozpoznajesz tej zmiany, skontaktuj się z administratorem Diety Udzika.",
            ],
        )
    if template == "PASSWORD_RESET":
        pending = reset_link(conn, event)
        if pending is None:
            return None
        recipient, link = pending
        message = compose(
            recipient,
            "Ustaw nowe hasło do Diety Udzika",
            [
                "Link do ustawienia nowego hasła jest ważny 30 minut od wystawienia i można go użyć raz.",
                "Jeśli prośba nie pochodzi od Ciebie, pomiń tę wiadomość. Twoje hasło pozostanie aktualne.",
            ],
        )
        return with_link(message, link, "Ustaw nowe hasło")
    if template == VERIFY_TEMPLATE:
        pending = verification_link(conn, event)
        if pending is None:
            return None
        user, link = pending
        message = compose(
            user["email"],
            "Witaj w naszym stadzie! Potwierdź swój adres e-mail.",
            [
                f"Cześć, {user['first_name']}!",
                "Aby aktywować konto w aplikacji Dieta Udzika, otwórz link i potwierdź adres. Link jest ważny 24 godziny od wystawienia.",
                "Jeśli nie zakładasz konta, pomiń tę wiadomość.",
            ],
        )
        return with_link(message, link, "Potwierdź adres e-mail")
    if template == REMINDER:
        return reminder_message(conn, event["id"])
    owner = rows(
        conn,
        """SELECT email FROM users WHERE id=%s AND account_status='ACTIVE'
        AND email_verified AND deleted_at IS NULL""",
        event["user_id"],
    )
    if not owner:
        return None
    recipient = owner[0]["email"]
    prefix, _, suffix = event["event_key"].partition("/")
    source = UUID(suffix)
    if template == "PASSWORD_CHANGED" and prefix == "password-changed":
        return compose(
            recipient,
            "Hasło do Diety Udzika zostało zmienione",
            [
                "Zakończyliśmy dotychczasowe sesje konta. Przy następnym logowaniu użyj nowego hasła.",
                "Jeśli zmiana nie pochodzi od Ciebie, otwórz aplikację i wybierz „Nie pamiętasz hasła?”.",
            ],
        )
    if template == "ORDER_CONFIRMED" and prefix == "order-confirmed":
        orders = rows(
            conn,
            """SELECT order_number,initial_days_count FROM orders
            WHERE id=%s AND user_id=%s AND paid_at IS NOT NULL""",
            source,
            event["user_id"],
        )
        if not orders:
            return None
        order = orders[0]
        return compose(
            recipient,
            "Dzika uczta już zamówiona!",
            [
                f"Potwierdzamy zamówienie {order['order_number']}. Liczba zamówionych dostaw: {order['initial_days_count']}.",
                "Terminy i posiłki znajdziesz w historii zamówień w aplikacji Dieta Udzika.",
            ],
        )
    changes = {
        "DAY_CANCELLED": "Twoja dostawa została anulowana",
        "DAYS_CANCELLED": "Wybrane dostawy zostały anulowane",
        "DAYS_MODIFIED": "Wybrane dostawy zostały zmienione",
        "DAY_MODIFIED": "Twoja dostawa została zmieniona",
    }
    if template == "POINTS_GRANTED" and prefix == "points-granted":
        units = conn.exec_driver_sql(
            """SELECT coalesce(sum(t.delta_units),0)
            FROM loyalty_transactions t JOIN loyalty_point_lots l ON l.id=t.lot_id
            JOIN loyalty_wallets w ON w.id=l.wallet_id WHERE t.modification_id=%s
            AND w.user_id=%s AND t.kind IN ('GRANT','RESTORE','EXPIRE')""",
            (source, event["user_id"]),
        ).scalar_one()
        if units <= 0:
            return None
        return compose(
            recipient,
            "Twoje punkty trafiły do Leśnej skarbonki!",
            [
                f"Po rozliczeniu zmiany zapisaliśmy {points(units)} pkt w Twoim portfelu.",
                "Saldo i terminy ważności poszczególnych partii znajdziesz w Leśnej skarbonce.",
            ],
        )
    if template not in changes or prefix != "change-applied":
        raise ValueError("Nieznany typ zdarzenia pocztowego.")
    days = rows(
        conn,
        """SELECT o.order_number,h.after_snapshot->'day'->>'date' AS delivery_date,
               h.refund_units,h.surcharge_grosz FROM order_change_history h
        JOIN order_modifications m ON m.id=h.modification_id JOIN orders o ON o.id=m.order_id
        WHERE m.id=%s AND o.user_id=%s AND m.status='APPLIED' ORDER BY delivery_date,h.day_id""",
        source,
        event["user_id"],
    )
    if not days:
        return None
    lines = [f"Zamówienie {days[0]['order_number']}."]
    dates = [d["delivery_date"] for d in days if d["delivery_date"]]
    if dates:
        lines.append("Terminy objęte zmianą: " + ", ".join(dates) + ".")
    refund, surcharge = (
        sum(d["refund_units"] for d in days),
        sum(d["surcharge_grosz"] for d in days),
    )
    if refund:
        lines.append(f"Wartość zwrotu według rozliczenia: {points(refund)} pkt.")
    if surcharge:
        lines.append(f"Rozliczona dopłata: {points(surcharge)} zł.")
    lines.append(
        "Szczegóły zmiany znajdziesz w historii dostaw w aplikacji Dieta Udzika."
    )
    return compose(recipient, changes[template], lines)
