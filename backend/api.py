"""Publiczny katalog i uwierzytelniona wycena konfiguratora Diety Udzika."""

import json
import os
import re
from contextlib import asynccontextmanager
from datetime import date as CalendarDate
from string import Template
from typing import Annotated, Literal
from uuid import UUID, uuid4

import addresses
import admin_customers
import admin_orders
import admin_payments
import kitchen
import p24
import payments
from access import token_identity
from account_deletion import remove_account
from api_common import (
    ServiceError,
    decode_cursor,
    encode_cursor,
    missing,
    policy,
    quantity_tiers,
    rows,
    today,
    unavailable,
    variant_price,
)
from catalog import SLOTS
from change_quotes import (
    BatchEdits,
    BatchInput,
    ChangeInput,
    save_batch_cancel_quote,
    save_batch_edits,
    save_change_quote,
)
from change_settlement import confirm_change
from customer_statistics import own_statistics
from dashboards import admin_dashboard, admin_statistics, customer_dashboard
from db import ROOT, engine
from delivery_dates import (
    DateSelection,
    DeliveryDate,
    DeliveryLimits,
    DeliveryWindow,
    GenerateDates,
)
from email_changes import ChangeEmail, request_change
from email_changes import confirm_change as confirm_email_change
from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from geocoding import coordinates
from loyalty import lot_list, transaction_list, wallet_summary
from menu import build_menu, select_menu
from order_history import delivery_details, delivery_list, order_details, order_list
from order_quotes import EstimateInput, QuoteInput, price_for_order, save_quote
from orders import ConfirmQuote, confirm
from passwords import (
    ChangePassword,
    Reauth,
    ResetPassword,
    change_password,
    request_reset,
    reset_password,
)
from registration import (
    EmailInput,
    Registration,
    Verification,
    confirmation_origin,
    limited,
    register,
    resend,
    verify,
)
from renewals import offer_page, validate_offer
from sessions import Login, Refresh, exchange, expired, login, require_session
from sqlalchemy.engine import Connection
from sqlalchemy.exc import DBAPIError
from sqlalchemy.exc import TimeoutError as PoolTimeout

ASSETS = ROOT / "mobile/app/src/main/res/drawable-nodpi"
PREFIX = "/api/v1"
auth = HTTPBearer(auto_error=False)


@asynccontextmanager
async def lifespan(app):
    app.state.database = engine()
    app.state.delivery_limits = DeliveryLimits.configured()
    try:
        yield
    finally:
        app.state.database.dispose()


app = FastAPI(title="Dieta Udzika", lifespan=lifespan)


def connection(request: Request):
    with request.app.state.database.connect() as conn, conn.begin():
        conn.exec_driver_sql(
            "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
        )
        yield conn


Database = Annotated[Connection, Depends(connection)]


def asset_url(request, name):
    # Na emulatorze zachowaj adres użyty przez klienta. Za terminacją TLS
    # odnośniki mają prowadzić na publiczny host HTTPS.
    if os.getenv("PUBLIC_BASE_URL", "").startswith("https://"):
        return confirmation_origin() + str(request.app.url_path_for("asset", name=name))
    return str(request.url_for("asset", name=name))


def error(status, code, message, details=None):
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else {}
    return JSONResponse(
        {
            "code": code,
            "message": message,
            "request_id": str(uuid4()),
            "details": details or [],
        },
        status_code=status,
        headers=headers,
    )


@app.exception_handler(ServiceError)
async def domain_error(request, exc):
    return error(exc.status, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    details = [
        {
            "field": ".".join(str(part) for part in e["loc"]) or "body",
            "reason": "Nieprawidłowa wartość.",
        }
        for e in exc.errors()
    ]
    return error(422, "INVALID_INPUT", "Sprawdź parametry żądania.", details)


@app.exception_handler(DBAPIError)
@app.exception_handler(PoolTimeout)
async def database_error(request, exc):
    return error(503, "SERVICE_UNAVAILABLE", "Baza danych jest chwilowo niedostępna.")


def token_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(auth)],
):
    if credentials is None:
        raise ServiceError(401, "SESSION_EXPIRED", "Wymagane jest logowanie.")
    user, family, issued = token_identity(credentials.credentials)
    if family is not None:
        require_session(request.app.state.database, user, family)
    else:
        with request.app.state.database.connect() as conn:
            if conn.exec_driver_sql(
                """SELECT 1 FROM users WHERE id=%s AND (deleted_at IS NOT NULL OR account_status='DELETED'
                OR greatest(password_changed_at,email_changed_at)>to_timestamp(%s))""",
                (user, issued),
            ).scalar_one_or_none():
                raise expired()
    return user


def limit_auth(request, operation, maximum):
    peer = request.client.host if request.client else "unknown"
    limited(request.app.state.database, operation, peer, maximum, 900)


@app.post(PREFIX + "/auth/login")
def login_customer(request: Request, body: Login):
    limit_auth(request, "login-ip", 60)
    database = request.app.state.database
    limited(database, "login-email", body.email, 15, 900)
    with database.begin() as conn:
        result = login(conn, body)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@app.post(PREFIX + "/auth/refresh")
def refresh_session(request: Request, body: Refresh):
    limit_auth(request, "refresh-ip", 120)
    with request.app.state.database.begin() as conn:
        result = exchange(conn, body.refresh_token.get_secret_value())
    if result is None:
        raise expired()
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@app.post(PREFIX + "/auth/logout", status_code=204)
def logout_session(request: Request, body: Refresh):
    limit_auth(request, "logout-ip", 60)
    with request.app.state.database.begin() as conn:
        exchange(conn, body.refresh_token.get_secret_value(), logout=True)
    return Response(status_code=204)


@app.delete(PREFIX + "/users/me", status_code=204)
def delete_my_account(
    request: Request, body: Reauth, user: Annotated[UUID, Depends(token_user)]
):
    database = request.app.state.database
    limit_auth(request, "delete-account-ip", 30)
    limited(database, "delete-account-user", str(user), 10, 900)
    with database.begin() as conn:
        remove_account(conn, user, body)
    return Response(status_code=204)


@app.get(PREFIX + "/users/me")
def my_profile(
    user: Annotated[UUID, Depends(token_user)], conn: Database, response: Response
):
    result = rows(
        conn,
        """SELECT id,first_name,last_name,birth_date,email,email_verified,
        role,account_status AS status FROM users WHERE id=%s AND deleted_at IS NULL
        AND account_status<>'DELETED'""",
        user,
    )
    if not result:
        raise expired()
    response.headers["Cache-Control"] = "no-store"
    return dict(result[0])


@app.post(PREFIX + "/auth/forgot-password", status_code=202)
def forgot_customer_password(request: Request, body: EmailInput):
    limit_auth(request, "forgot-ip", 30)
    database = request.app.state.database
    limited(database, "forgot-email", body.email, 1, 60)
    with database.begin() as conn:
        request_reset(conn, body.email)
    return Response(status_code=202)


@app.post(PREFIX + "/auth/reset-password", status_code=204)
def reset_customer_password(request: Request, body: ResetPassword):
    limit_auth(request, "reset-ip", 30)
    with request.app.state.database.begin() as conn:
        reset_password(conn, body)
    return Response(status_code=204)


@app.post(PREFIX + "/users/me/change-email", status_code=202)
def request_new_email(
    request: Request, body: ChangeEmail, user: Annotated[UUID, Depends(token_user)]
):
    database = request.app.state.database
    limit_auth(request, "change-email-ip", 30)
    limited(database, "change-email-user", str(user), 5, 900)
    with database.begin() as conn:
        request_change(conn, user, body)
    return Response(status_code=202)


@app.post(PREFIX + "/users/me/confirm-email-change", status_code=204)
def confirm_new_email(
    request: Request, body: Verification, user: Annotated[UUID, Depends(token_user)]
):
    limit_auth(request, "confirm-email-change", 60)
    with request.app.state.database.begin() as conn:
        confirm_email_change(conn, user, body.token.get_secret_value())
    return Response(status_code=204)


@app.post(PREFIX + "/users/me/change-password", status_code=204)
def change_customer_password(
    request: Request, body: ChangePassword, user: Annotated[UUID, Depends(token_user)]
):
    limit_auth(request, "change-password-ip", 60)
    database = request.app.state.database
    limited(database, "change-password-user", str(user), 10, 900)
    with database.begin() as conn:
        change_password(conn, user, body)
    return Response(status_code=204)


@app.post(PREFIX + "/auth/register", status_code=202)
def register_customer(request: Request, body: Registration):
    limit_auth(request, "register", 15)
    register(request.app.state.database, body)
    return Response(status_code=202)


@app.post(PREFIX + "/auth/resend-verification", status_code=202)
def resend_email(request: Request, body: EmailInput):
    limit_auth(request, "resend-ip", 15)
    database = request.app.state.database
    limited(database, "resend-email", body.email, 1, 60)
    with database.begin() as conn:
        resend(conn, body.email)
    return Response(status_code=202)


@app.post(PREFIX + "/auth/verify-email", status_code=204)
def verify_email(request: Request, body: Verification):
    limit_auth(request, "verify", 60)
    with request.app.state.database.begin() as conn:
        verify(conn, body.token.get_secret_value())
    return Response(status_code=204)


def account_page(filename):
    return FileResponse(
        ROOT / "backend" / "web" / filename,
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            "X-Content-Type-Options": "nosniff",
        },
    )


@app.get("/potwierdz-email", include_in_schema=False)
def confirmation_page():
    return account_page("verify.html")


@app.get("/reset-hasla", include_in_schema=False)
def password_reset_page():
    return account_page("reset.html")


@app.get("/zmiana-email", include_in_schema=False)
def email_change_page():
    return account_page("email-change.html")


@app.get("/zmiana-email.js", include_in_schema=False)
def email_change_script():
    return FileResponse(
        ROOT / "backend" / "web" / "email-change.js", media_type="text/javascript"
    )


@app.get("/.well-known/assetlinks.json", include_in_schema=False)
def password_app_association():
    fingerprints = [
        item.strip().upper()
        for item in os.getenv("ANDROID_APP_CERT_SHA256", "").split(",")
        if item.strip()
    ]
    if not fingerprints:
        return []
    if not all(
        re.fullmatch(r"(?:[0-9A-F]{2}:){31}[0-9A-F]{2}", item) for item in fingerprints
    ):
        raise unavailable()
    return [
        {
            "relation": ["delegate_permission/common.handle_all_urls"],
            "target": {
                "namespace": "android_app",
                "package_name": "pl.dietaudzika.app",
                "sha256_cert_fingerprints": fingerprints,
            },
        }
    ]


@app.get("/reset-hasla.js", include_in_schema=False)
def password_reset_script():
    return FileResponse(
        ROOT / "backend" / "web" / "reset.js", media_type="text/javascript"
    )


@app.get("/potwierdz-email.js", include_in_schema=False)
def confirmation_script():
    return FileResponse(
        ROOT / "backend" / "web" / "verify.js", media_type="text/javascript"
    )


def verified_user(user: Annotated[UUID, Depends(token_user)], conn: Database):
    return require_verified_account(user, conn)


@app.get("/przedluz-diete", include_in_schema=False)
def renewal_page():
    return account_page("renewal.html")


@app.get("/przedluz-diete.js", include_in_schema=False)
def renewal_script():
    return FileResponse(
        ROOT / "backend" / "web" / "renewal.js", media_type="text/javascript"
    )


@app.post(PREFIX + "/promotions/validate")
def validate_promotion(
    body: Verification,
    request: Request,
    response: Response,
    user: Annotated[UUID, Depends(verified_user)],
    conn: Database,
):
    limited(request.app.state.database, "promotion-user", str(user), 60, 900)
    response.headers["Cache-Control"] = "no-store"
    return validate_offer(
        conn, user, body.token.get_secret_value(), delivery_window(request)
    )


@app.get(PREFIX + "/promotions/available")
def available_promotions(
    user: Annotated[UUID, Depends(verified_user)],
    conn: Database,
    limit: int = Query(30, ge=1, le=100),
    cursor: str | None = Query(None, min_length=1, max_length=4096),
):
    return offer_page(conn, user, limit, cursor)


@app.get("/platnosc/wroc", include_in_schema=False, response_class=HTMLResponse)
@app.get("/platnosc/powrot", include_in_schema=False, response_class=HTMLResponse)
def payment_return():
    return HTMLResponse(
        """<!doctype html><html lang="pl"><meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>Powrót do Diety Udzika</title><main><h1>Sprawdź status płatności</h1>
        <p><a href="/platnosc/wroc">Wróć do aplikacji Dieta Udzika</a></p>
        <p>Możesz też zamknąć przeglądarkę i otworzyć potwierdzenie zamówienia na ekranie Start.</p></main></html>""",
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )


def demo_payment_page(payment, token):
    status = payment["status"]
    grosz = payment["amount_grosz"]
    amount = f"{grosz // 100},{grosz % 100:02d} zł"
    if status == "PENDING":
        sections = """
        <fieldset class="checkout">
            <legend>Wybierz metodę płatności</legend>
            <input class="choice" type="radio" name="method" id="method-card">
            <input class="choice" type="radio" name="method" id="method-blik">
            <div class="methods">
                <label for="method-card">Karta</label>
                <label for="method-blik">BLIK</label>
            </div>
            <form class="card" method="post" action="$confirm" autocomplete="off">
                <label for="demo-card">Numer karty</label>
                <input id="demo-card" type="text" inputmode="numeric" autocomplete="off"
                       placeholder="0000 0000 0000 0000" maxlength="19"
                       pattern="[0-9]{16}|[0-9]{4}( [0-9]{4}){3}"
                       title="Wpisz 16 cyfr, razem lub w grupach po cztery." required>
                <div class="card-details">
                    <div>
                        <label for="demo-expiry">Data ważności</label>
                        <input id="demo-expiry" type="text" autocomplete="off" placeholder="MM/RR"
                               maxlength="5" pattern="(0[1-9]|1[0-2])/[0-9]{2}"
                               title="Wpisz miesiąc od 01 do 12 oraz rok w formacie MM/RR." required>
                    </div>
                    <div>
                        <label for="demo-cvv">CVV</label>
                        <input id="demo-cvv" type="text" inputmode="numeric" autocomplete="off"
                               placeholder="000" maxlength="4" pattern="[0-9]{3,4}"
                               title="Wpisz 3 lub 4 cyfry." required>
                    </div>
                </div>
                <button>Zatwierdź płatność</button>
            </form>
            <form class="blik" method="post" action="$confirm" autocomplete="off">
                <label for="demo-blik">Podaj kod BLIK</label>
                <input id="demo-blik" type="text" inputmode="numeric" autocomplete="off"
                       placeholder="000000" maxlength="6" pattern="[0-9]{6}"
                       title="Wpisz dokładnie 6 cyfr." required>
                <button>Zatwierdź płatność</button>
            </form>
        </fieldset>
        <form method="post" action="$cancel"><button class="secondary">Anuluj próbę</button></form>
        """
        # Pola bez nazwy podlegają walidacji HTML, ale ich wartości nie wchodzą w treść POST.
        path = f"{payments.DEMO_PATH}{token}"
        content = Template(sections).substitute(
            confirm=path + "/potwierdz", cancel=path + "/anuluj"
        )
    else:
        message = {
            "VERIFIED": "Płatność zakończona pomyślnie.",
            "CANCELLED": "Płatność anulowana.",
            "EXPIRED": "Upłynął termin płatności.",
        }.get(status, "Płatność nie została rozliczona.")
        content = f"""<section class="result"><h2>{message}</h2>
        <a class="button" href="dietaudzika-demo://powrot">Wróć do aplikacji</a></section>"""
    template = (ROOT / "backend" / "web" / "demo-payment.html").read_text(
        encoding="utf-8"
    )
    return HTMLResponse(
        Template(template).substitute(amount=amount, content=content),
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": (
                "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
                "frame-ancestors 'none'; base-uri 'none'"
            ),
        },
    )


@app.get(payments.DEMO_PATH + "{token}", include_in_schema=False)
def view_demo_payment(token: UUID, conn: Database):
    return demo_payment_page(payments.demo_attempt(conn, token), token)


@app.post(payments.DEMO_PATH + "{token}/{action}", include_in_schema=False)
def finish_demo_payment(
    token: UUID, action: Literal["potwierdz", "anuluj"], request: Request
):
    with request.app.state.database.begin() as conn:
        payment = payments.demo_attempt(
            conn,
            token,
            confirm=action == "potwierdz",
            limits=request.app.state.delivery_limits,
        )
    return demo_payment_page(payment, token)


@app.post(PREFIX + "/payments/create", status_code=201)
def create_payment(
    request: Request,
    body: payments.OrderPayment | payments.ChangePayment,
    user: Annotated[UUID, Depends(token_user)],
    client_key: Annotated[UUID, Header(alias="Idempotency-Key")],
):
    database = request.app.state.database
    limited(database, "p24-register", str(user), 25, 300)
    with database.begin() as conn:
        require_verified_account(user, conn, lock=True)
        return payments.create(conn, user, body, client_key)


@app.get(PREFIX + "/payments/{payment_id}/status")
def payment_status(
    request: Request, payment_id: UUID, user: Annotated[UUID, Depends(token_user)]
):
    with request.app.state.database.begin() as conn:
        require_verified_account(user, conn, lock=True)
        return payments.payment_status(conn, user, payment_id)


@app.post(PREFIX + "/payments/{payment_id}/cancel")
def cancel_payment(
    request: Request, payment_id: UUID, user: Annotated[UUID, Depends(token_user)]
):
    with request.app.state.database.begin() as conn:
        require_verified_account(user, conn, lock=True)
        return payments.payment_status(conn, user, payment_id, cancel=True)


@app.post(PREFIX + "/payments/przelewy24/callback")
def payment_notification(request: Request, body: p24.Notice):
    payments.receive(
        request.app.state.database, body, request.app.state.delivery_limits
    )
    return Response(status_code=200)


def admin_user(user: Annotated[UUID, Depends(verified_user)], conn: Database):
    role = conn.exec_driver_sql(
        "SELECT role FROM users WHERE id=%s", (user,)
    ).scalar_one()
    if role != "ADMIN":
        raise ServiceError(
            403, "ADMIN_REQUIRED", "Wymagane są uprawnienia administratora."
        )
    return user


@app.get(PREFIX + "/users/me/statistics")
def my_statistics(
    response: Response,
    user: Annotated[UUID, Depends(verified_user)],
    conn: Database,
):
    response.headers["Cache-Control"] = "no-store"
    return own_statistics(conn, user)


@app.get(PREFIX + "/users/me/dashboard")
def my_dashboard(
    request: Request,
    response: Response,
    user: Annotated[UUID, Depends(verified_user)],
    conn: Database,
):
    response.headers["Cache-Control"] = "no-store"
    return customer_dashboard(
        conn, user, delivery_window(request), request.app.state.delivery_limits.max_days
    )


@app.get(PREFIX + "/admin/payments")
def administrative_payments(
    response: Response,
    actor: Annotated[UUID, Depends(admin_user)],
    conn: Database,
    start: Annotated[DeliveryDate, Query(alias="from")],
    end: Annotated[DeliveryDate, Query(alias="to")],
    limit: int = Query(30, ge=1, le=100),
    cursor: str | None = Query(None, min_length=1, max_length=4096),
):
    response.headers["Cache-Control"] = "no-store"
    return admin_payments.payment_list(conn, actor, start, end, limit, cursor)


@app.post(PREFIX + "/admin/payments/{payment_id}/confirm-return")
def reconcile_payment_return(
    request: Request, payment_id: UUID, actor: Annotated[UUID, Depends(admin_user)]
):
    with request.app.state.database.begin() as conn:
        return payments.reconcile_return(conn, payment_id, actor)


@app.get(PREFIX + "/admin/dashboard", dependencies=[Depends(admin_user)])
def administration_dashboard(response: Response, conn: Database):
    response.headers["Cache-Control"] = "no-store"
    return admin_dashboard(conn)


@app.get(PREFIX + "/admin/statistics", dependencies=[Depends(admin_user)])
def administration_statistics(
    response: Response,
    conn: Database,
    start: Annotated[DeliveryDate, Query(alias="from")],
    end: Annotated[DeliveryDate, Query(alias="to")],
):
    response.headers["Cache-Control"] = "no-store"
    return admin_statistics(conn, start, end)


@app.get(PREFIX + "/admin/deliveries")
def administrative_deliveries(
    request: Request,
    response: Response,
    actor: Annotated[UUID, Depends(admin_user)],
    conn: Database,
    delivery_date: Annotated[DeliveryDate, Query(alias="date")],
    limit: int = Query(30, ge=1, le=100),
    cursor: str | None = Query(None, min_length=1, max_length=4096),
):
    response.headers["Cache-Control"] = "no-store"
    return admin_orders.list_deliveries(
        conn, actor, delivery_date, delivery_window(request).earliest, limit, cursor
    )


@app.get(PREFIX + "/admin/deliveries/{day_id}", dependencies=[Depends(admin_user)])
def administrative_delivery(
    day_id: UUID, request: Request, response: Response, conn: Database
):
    response.headers["Cache-Control"] = "no-store"
    return admin_orders.delivery_report(
        conn,
        day_id,
        delivery_window(request).earliest,
        lambda name: asset_url(request, name),
    )


@app.get(PREFIX + "/admin/production-summary")
def production_summary(
    response: Response,
    actor: Annotated[UUID, Depends(admin_user)],
    conn: Database,
    start: Annotated[DeliveryDate, Query(alias="from")],
    end: Annotated[DeliveryDate, Query(alias="to")],
    limit: int = Query(30, ge=1, le=100),
    cursor: str | None = Query(None, min_length=1, max_length=4096),
):
    response.headers["Cache-Control"] = "no-store"
    return kitchen.production_page(conn, actor, start, end, limit, cursor)


@app.get(PREFIX + "/admin/ingredient-demand")
def ingredient_demand(
    response: Response,
    actor: Annotated[UUID, Depends(admin_user)],
    conn: Database,
    start: Annotated[DeliveryDate, Query(alias="from")],
    end: Annotated[DeliveryDate, Query(alias="to")],
    category: str | None = Query(None, min_length=1, max_length=100),
    diet_id: UUID | None = None,
    limit: int = Query(30, ge=1, le=100),
    cursor: str | None = Query(None, min_length=1, max_length=4096),
):
    response.headers["Cache-Control"] = "no-store"
    return kitchen.demand_page(
        conn, actor, start, end, diet_id, category, limit, cursor
    )


@app.get(PREFIX + "/admin/ingredient-demand/export", dependencies=[Depends(admin_user)])
def export_ingredient_demand(
    conn: Database,
    start: Annotated[DeliveryDate, Query(alias="from")],
    end: Annotated[DeliveryDate, Query(alias="to")],
    category: str | None = Query(None, min_length=1, max_length=100),
    diet_id: UUID | None = None,
):
    return Response(
        kitchen.export_csv(conn, start, end, diet_id, category),
        media_type="text/csv",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f'attachment; filename="skladniki-{start}-{end}.csv"',
        },
    )


@app.get(PREFIX + "/admin/orders")
def administrative_orders(
    response: Response,
    actor: Annotated[UUID, Depends(admin_user)],
    conn: Database,
    user_id: UUID | None = None,
    status: admin_orders.OrderState | None = None,
    number: str | None = Query(None, min_length=1, max_length=100),
    city: str | None = Query(None, min_length=1, max_length=200),
    diet: str | None = Query(None, min_length=1, max_length=200),
    start: Annotated[DeliveryDate | None, Query(alias="from")] = None,
    end: Annotated[DeliveryDate | None, Query(alias="to")] = None,
    limit: int = Query(30, ge=1, le=100),
    cursor: str | None = Query(None, min_length=1, max_length=4096),
):
    response.headers["Cache-Control"] = "no-store"
    return admin_orders.list_orders(
        conn, actor, user_id, status, number, city, diet, start, end, limit, cursor
    )


@app.get(PREFIX + "/admin/orders/{order_id}")
def administrative_order(
    order_id: UUID,
    request: Request,
    response: Response,
    actor: Annotated[UUID, Depends(admin_user)],
    conn: Database,
    days_limit: int | None = Query(None, ge=1, le=100),
    days_cursor: str | None = Query(None, min_length=1, max_length=4096),
):
    response.headers["Cache-Control"] = "no-store"
    return admin_orders.order_report(
        conn,
        actor,
        order_id,
        delivery_window(request).earliest,
        lambda name: asset_url(request, name),
        days_limit,
        days_cursor,
    )


def require_verified_account(user, conn, *, lock=False, exclusive=False):
    matches = rows(
        conn,
        "SELECT account_status,email_verified FROM users WHERE id=%s AND deleted_at IS NULL"
        + (" FOR UPDATE" if exclusive else " FOR SHARE" if lock else ""),
        user,
    )
    if not matches or matches[0]["account_status"] == "DELETED":
        raise ServiceError(401, "SESSION_EXPIRED", "Wymagane jest ważne logowanie.")
    if matches[0]["account_status"] != "ACTIVE" or not matches[0]["email_verified"]:
        raise ServiceError(403, "VERIFICATION_REQUIRED", "Zweryfikuj adres e-mail.")
    return user


def get_diet(conn, ident):
    result = rows(conn, "SELECT * FROM diets WHERE id=%s AND is_active", ident)
    if not result:
        raise missing()
    return result[0]


def public_diet(request, diet):
    return {
        "id": diet["id"],
        "slug": diet["slug"],
        "name": diet["name"],
        "description": diet["short_description"],
        "image_url": asset_url(request, diet["image_reference"]),
        "daily_from_grosz": diet["base_price_grosz"],
    }


@app.get("/health/live")
def live():
    return {"status": "ok"}


@app.get("/health/ready")
def ready(conn: Database):
    policy(conn)
    if not rows(conn, "SELECT 1 FROM diets WHERE is_active LIMIT 1"):
        raise unavailable()
    return {"status": "ready"}


@app.get("/assets/{name}", include_in_schema=False)
def asset(name: str):
    if (
        not name.startswith("food_")
        or not name.removeprefix("food_").removesuffix(".webp").isalpha()
        or not name.endswith(".webp")
    ):
        raise missing()
    path = ASSETS / name
    if not path.is_file():
        raise missing()
    return FileResponse(path, media_type="image/webp")


@app.get(PREFIX + "/diets")
def diets(
    request: Request,
    conn: Database,
    q: str | None = Query(None, min_length=1),
    limit: int = Query(30, ge=1, le=100),
    cursor: str | None = Query(None, min_length=1, max_length=4096),
):
    term = (q or "").strip().lower()
    where = "WHERE is_active AND strpos(lower(concat_ws(' ',slug,name,short_description,full_description)),%s)>0"
    args = [term]
    if cursor:
        where += " AND (slug,id)>(%s,%s)"
        args.extend(decode_cursor(cursor, term))
    result = rows(
        conn,
        "SELECT * FROM diets " + where + " ORDER BY slug,id LIMIT %s",
        *args,
        limit + 1,
    )
    return {
        "items": [public_diet(request, item) for item in result[:limit]],
        "next_cursor": encode_cursor(
            term, result[limit - 1]["slug"], result[limit - 1]["id"]
        )
        if len(result) > limit
        else None,
    }


def rule_labels(rules):
    classes = {
        "game": "dziczyzna",
        "red_meat": "czerwone mięso",
        "poultry": "drób",
        "fish": "ryby",
        "shellfish": "skorupiaki",
        "egg": "jaja",
        "dairy": "nabiał",
    }
    labels = []
    if rules.get("excluded"):
        labels.append(
            "Wykluczone składniki: "
            + ", ".join(classes.get(c, c) for c in rules["excluded"])
        )
    if "min_protein_energy_percent" in rules:
        labels.append(
            f"Co najmniej {rules['min_protein_energy_percent']}% energii z białka."
        )
    if "max_carb_energy_percent" in rules:
        labels.append(f"Do {rules['max_carb_energy_percent']}% energii z węglowodanów.")
    return labels


@app.get(PREFIX + "/diets/{diet_id}")
def diet_details(request: Request, diet_id: UUID, conn: Database):
    diet = get_diet(conn, diet_id)
    menu = select_menu(conn, diet_id, today())
    samples = rows(
        conn,
        """SELECT m.name FROM daily_menu_meals s JOIN meals m ON m.id=s.meal_id AND m.is_active
                    WHERE s.daily_menu_id=%s ORDER BY array_position(%s,m.category)""",
        menu["id"],
        list(SLOTS),
    )
    composition = rows(
        conn,
        """SELECT DISTINCT i.name, a.name AS allergen FROM meal_diets md
        JOIN meals m ON m.id=md.meal_id AND m.is_active JOIN meal_ingredients mi ON mi.meal_id=m.id
        JOIN ingredients i ON i.id=mi.ingredient_id LEFT JOIN ingredient_allergens ia ON ia.ingredient_id=i.id
        LEFT JOIN allergens a ON a.id=ia.allergen_id WHERE md.diet_id=%s""",
        diet_id,
    )
    return {
        "diet": public_diet(request, diet),
        "full_description": diet["full_description"],
        "rules": rule_labels(diet["dietary_rules"]),
        "sample_meals": [s["name"] for s in samples],
        "ingredients": sorted({i["name"] for i in composition}),
        "allergens": sorted({i["allergen"] for i in composition if i["allergen"]}),
    }


@app.get(PREFIX + "/diets/{diet_id}/variants")
def variants(diet_id: UUID, conn: Database):
    diet = get_diet(conn, diet_id)
    rules = policy(conn)
    return [
        {
            "id": v["id"],
            "kcal": v["kcal"],
            "daily_price_grosz": variant_price(
                diet["base_price_grosz"], v["kcal"], rules
            ),
        }
        for v in rows(
            conn,
            "SELECT id,kcal FROM diet_variants WHERE diet_id=%s ORDER BY kcal",
            diet_id,
        )
    ]


@app.get(PREFIX + "/diets/{diet_id}/menu")
def menu(
    request: Request, diet_id: UUID, date: CalendarDate, kcal: int, conn: Database
):
    if kcal not in range(1000, 2501, 250):
        raise ServiceError(422, "INVALID_INPUT", "Wybierz dostępną kaloryczność.")
    return build_menu(
        conn,
        get_diet(conn, diet_id),
        date,
        kcal,
        lambda name: asset_url(request, name),
    )


@app.post(PREFIX + "/orders/estimate")
def estimate_order(
    body: EstimateInput,
    request: Request,
    user: Annotated[UUID, Depends(verified_user)],
    conn: Database,
):
    request.app.state.delivery_limits.check_count(body.day_count)
    preview, _, rules = price_for_order(conn, user, body, body.day_count, today())
    for tier in quantity_tiers(rules, request.app.state.delivery_limits.max_days):
        if (
            tier["from_days"] > body.day_count
            and tier["percent"] > preview["price"]["applied_percent"]
        ):
            preview["next_better_discount"] = {
                "additional_days": tier["from_days"] - body.day_count,
                "percent": tier["percent"],
            }
            break
    return preview


@app.post(PREFIX + "/orders/quote", status_code=201)
def quote_order(
    body: QuoteInput, request: Request, user: Annotated[UUID, Depends(token_user)]
):
    # Commit the insert before returning 201. Account, address, catalogue, points
    # and promotion are all read from the same transactional snapshot.
    with request.app.state.database.begin() as conn:
        conn.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        require_verified_account(user, conn, lock=True)
        return save_quote(conn, user, body, request.app.state.delivery_limits)


@app.post(PREFIX + "/orders", status_code=201)
def create_order(
    body: ConfirmQuote,
    request: Request,
    user: Annotated[UUID, Depends(token_user)],
    client_key: Annotated[UUID, Header(alias="Idempotency-Key")],
):
    return confirm_transaction(request, user, confirm, body.quote_id, client_key)


def confirm_transaction(request, user, operation, quote_id, client_key, *targets):
    for attempt in range(5):
        try:
            with request.app.state.database.begin() as conn:
                conn.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
                require_verified_account(user, conn, lock=True)
                return operation(
                    conn,
                    user,
                    quote_id,
                    client_key,
                    request.app.state.delivery_limits,
                    *targets,
                )
        except DBAPIError as exc:
            if (
                getattr(exc.orig, "sqlstate", None) not in {"40001", "40P01"}
                or attempt == 4
            ):
                raise


@app.post(
    PREFIX + "/orders/{order_id}/days/{day_id}/modification-quote", status_code=201
)
def quote_change(
    order_id: UUID,
    day_id: UUID,
    body: ChangeInput,
    request: Request,
    user: Annotated[UUID, Depends(token_user)],
):
    with request.app.state.database.begin() as conn:
        conn.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        require_verified_account(user, conn, lock=True)
        return save_change_quote(
            conn,
            user,
            order_id,
            day_id,
            body,
            request.app.state.delivery_limits,
            lambda name: asset_url(request, name),
        )


@app.post(PREFIX + "/orders/{order_id}/days/{day_id}/modify", name="applyChange")
@app.post(PREFIX + "/orders/{order_id}/days/{day_id}/cancel", name="cancelDay")
def confirm_delivery_change(
    order_id: UUID,
    day_id: UUID,
    body: ConfirmQuote,
    request: Request,
    user: Annotated[UUID, Depends(token_user)],
    client_key: Annotated[UUID, Header(alias="Idempotency-Key")],
):
    return confirm_transaction(
        request,
        user,
        confirm_change,
        body.quote_id,
        client_key,
        order_id,
        day_id,
        request.scope["route"].name,
    )


@app.post(PREFIX + "/orders/{order_id}/modify-days/quote", status_code=201)
def quote_group_edits(
    order_id: UUID,
    body: BatchEdits,
    request: Request,
    user: Annotated[UUID, Depends(token_user)],
):
    with request.app.state.database.begin() as conn:
        conn.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        require_verified_account(user, conn, lock=True)
        return save_batch_edits(
            conn, user, order_id, body, request.app.state.delivery_limits
        )


@app.post(PREFIX + "/orders/{order_id}/modify-days")
def modify_deliveries(
    order_id: UUID,
    body: ConfirmQuote,
    request: Request,
    user: Annotated[UUID, Depends(token_user)],
    client_key: Annotated[UUID, Header(alias="Idempotency-Key")],
):
    return confirm_transaction(
        request,
        user,
        confirm_change,
        body.quote_id,
        client_key,
        order_id,
        None,
        "modifyDays",
    )


@app.get(PREFIX + "/orders/{order_id}/modify-days/{change_id}")
def group_edit_receipt(
    order_id: UUID,
    change_id: UUID,
    conn: Database,
    user: Annotated[UUID, Depends(verified_user)],
):
    receipt = rows(
        conn,
        """SELECT m.id,CASE WHEN m.status='PENDING_PAYMENT' AND m.expires_at<=now()
        THEN 'EXPIRED' ELSE m.status END AS state,m.refund_units,m.payable_grosz,m.expires_at,
        (SELECT p.id FROM payments p WHERE p.modification_id=m.id
         ORDER BY p.created_at DESC,p.id DESC LIMIT 1) AS payment_id
        FROM order_modifications m JOIN orders o ON o.id=m.order_id
        WHERE o.id=%s AND o.user_id=%s AND m.actor_id=%s AND m.id=%s AND m.kind='MODIFY_DAYS' AND m.status<>'QUOTED'""",
        order_id,
        user,
        user,
        change_id,
    )
    if not receipt:
        raise missing()
    return receipt[0]


@app.post(PREFIX + "/orders/{order_id}/cancel-days/quote", status_code=201)
def quote_cancellations(
    order_id: UUID,
    body: BatchInput,
    request: Request,
    user: Annotated[UUID, Depends(token_user)],
):
    with request.app.state.database.begin() as conn:
        conn.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        require_verified_account(user, conn, lock=True)
        return save_batch_cancel_quote(
            conn, user, order_id, body, request.app.state.delivery_limits
        )


@app.post(PREFIX + "/orders/{order_id}/cancel-days")
def cancel_deliveries(
    order_id: UUID,
    body: ConfirmQuote,
    request: Request,
    user: Annotated[UUID, Depends(token_user)],
    client_key: Annotated[UUID, Header(alias="Idempotency-Key")],
):
    return confirm_transaction(
        request,
        user,
        confirm_change,
        body.quote_id,
        client_key,
        order_id,
        None,
        "cancelDays",
    )


def wallet_date(conn: Database):
    return conn.exec_driver_sql(
        "SELECT (now() AT TIME ZONE 'Europe/Warsaw')::date"
    ).scalar_one()


@app.get(PREFIX + "/admin/users")
def administrative_customers(
    response: Response,
    actor: Annotated[UUID, Depends(admin_user)],
    conn: Database,
    q: str | None = Query(None, min_length=1, max_length=200),
    limit: int = Query(30, ge=1, le=100),
    cursor: str | None = Query(None, min_length=1, max_length=4096),
):
    response.headers["Cache-Control"] = "no-store"
    return admin_customers.customer_list(conn, actor, q, limit, cursor)


@app.get(PREFIX + "/admin/users/{user_id}", dependencies=[Depends(admin_user)])
def administrative_customer(
    user_id: UUID,
    response: Response,
    conn: Database,
    business_date: Annotated[CalendarDate, Depends(wallet_date)],
):
    response.headers["Cache-Control"] = "no-store"
    return admin_customers.customer_details(conn, user_id, business_date)


@app.get(PREFIX + "/loyalty/wallet")
def loyalty_wallet(
    user: Annotated[UUID, Depends(verified_user)],
    conn: Database,
    business_date: Annotated[CalendarDate, Depends(wallet_date)],
):
    summary = wallet_summary(conn, user, business_date)
    return {
        **summary,
        "available_value_grosz": summary["available_units"]
        * policy(conn, business_date)["point_unit_grosz"],
    }


@app.get(PREFIX + "/loyalty/lots")
def loyalty_lots(
    user: Annotated[UUID, Depends(verified_user)],
    conn: Database,
    business_date: Annotated[CalendarDate, Depends(wallet_date)],
    limit: int = Query(30, ge=1, le=100),
    cursor: str | None = Query(None, min_length=1, max_length=4096),
):
    return lot_list(conn, user, business_date, limit, cursor)


@app.get(PREFIX + "/loyalty/expiring")
def loyalty_expiring(
    user: Annotated[UUID, Depends(verified_user)],
    conn: Database,
    business_date: Annotated[CalendarDate, Depends(wallet_date)],
    within_days: int = Query(30, ge=1),
    limit: int = Query(30, ge=1, le=100),
    cursor: str | None = Query(None, min_length=1, max_length=4096),
):
    return lot_list(conn, user, business_date, limit, cursor, within_days)


@app.get(PREFIX + "/loyalty/transactions")
def loyalty_transactions(
    user: Annotated[UUID, Depends(verified_user)],
    conn: Database,
    limit: int = Query(30, ge=1, le=100),
    cursor: str | None = Query(None, min_length=1, max_length=4096),
):
    return transaction_list(conn, user, limit, cursor)


@app.get(PREFIX + "/orders")
def orders_history(
    user: Annotated[UUID, Depends(verified_user)],
    conn: Database,
    limit: int = Query(30, ge=1, le=100),
    cursor: str | None = Query(None, min_length=1, max_length=4096),
    pending_only: bool = False,
):
    return order_list(conn, user, False, limit, cursor, pending_only)


@app.get(PREFIX + "/orders/active")
def active_orders(
    user: Annotated[UUID, Depends(verified_user)],
    conn: Database,
    limit: int = Query(30, ge=1, le=100),
    cursor: str | None = Query(None, min_length=1, max_length=4096),
):
    return order_list(conn, user, True, limit, cursor)


@app.get(PREFIX + "/orders/{order_id}")
def get_order(
    order_id: UUID, user: Annotated[UUID, Depends(verified_user)], conn: Database
):
    return order_details(conn, user, order_id)


@app.get(PREFIX + "/orders/{order_id}/days")
def order_days(
    request: Request,
    order_id: UUID,
    user: Annotated[UUID, Depends(verified_user)],
    conn: Database,
    start: Annotated[DeliveryDate | None, Query(alias="from")] = None,
    end: Annotated[DeliveryDate | None, Query(alias="to")] = None,
    limit: int = Query(30, ge=1, le=100),
    cursor: str | None = Query(None, min_length=1, max_length=4096),
):
    return delivery_list(
        conn,
        user,
        order_id,
        start,
        end,
        limit,
        cursor,
        delivery_window(request).earliest,
    )


@app.get(PREFIX + "/orders/{order_id}/days/{day_id}")
def order_day(
    request: Request,
    order_id: UUID,
    day_id: UUID,
    user: Annotated[UUID, Depends(verified_user)],
    conn: Database,
):
    detail = delivery_details(
        conn,
        user,
        order_id,
        day_id,
        delivery_window(request).earliest,
        lambda name: asset_url(request, name),
    )
    if "pending_change_id" in detail:
        pending = rows(
            conn,
            """SELECT m.kind,m.payable_grosz,m.requested_points_units,m.expires_at,
            (SELECT p.id FROM payments p WHERE p.modification_id=m.id
             ORDER BY p.created_at DESC,p.id DESC LIMIT 1) AS payment_id
            FROM order_modifications m WHERE m.id=%s""",
            detail["pending_change_id"],
        )[0]
        detail["pending_change"] = {k: v for k, v in pending.items() if v is not None}
    return detail


@app.get(PREFIX + "/addresses")
def saved_addresses(
    user: Annotated[UUID, Depends(verified_user)],
    conn: Database,
    limit: int = Query(30, ge=1, le=100),
    cursor: str | None = Query(None, min_length=1, max_length=4096),
):
    scope = f"addresses/{user}"
    query = addresses.ADDRESS_SELECT
    args = [user]
    if cursor:
        query += " AND (a.label,a.id)>(%s,%s)"
        args.extend(decode_cursor(cursor, scope))
    found = rows(conn, query + " ORDER BY a.label,a.id LIMIT %s", *args, limit + 1)
    items = [addresses.view(a) for a in found[:limit]]
    next_cursor = None
    if len(found) > limit:
        last = found[limit - 1]
        next_cursor = encode_cursor(scope, last["label"], last["id"])
    return {"items": items, "next_cursor": next_cursor}


def address_coordinates(database, user, form, ident=None):
    with database.connect() as conn:
        require_verified_account(user, conn)
        if ident:
            addresses.owned(conn, user, ident)
    return coordinates(database, form)


@app.post(PREFIX + "/addresses/validate")
def validate_address(
    request: Request,
    body: addresses.AddressInput,
    user: Annotated[UUID, Depends(token_user)],
):
    database = request.app.state.database
    point = address_coordinates(database, user, body)
    with database.connect() as conn:
        _, result = addresses.region_for(conn, point)
        return result


def save_address(database, user, form, ident=None):
    point = address_coordinates(database, user, form, ident)
    with database.begin() as conn:
        require_verified_account(user, conn, exclusive=True)
        return addresses.save(conn, user, ident, form, point)


@app.post(PREFIX + "/addresses", status_code=201)
def add_address(
    request: Request,
    body: addresses.AddressInput,
    user: Annotated[UUID, Depends(token_user)],
):
    return save_address(request.app.state.database, user, body)


@app.put(PREFIX + "/addresses/{address_id}")
def edit_address(
    request: Request,
    address_id: UUID,
    body: addresses.AddressInput,
    user: Annotated[UUID, Depends(token_user)],
):
    return save_address(request.app.state.database, user, body, address_id)


@app.post(PREFIX + "/addresses/{address_id}/set-default")
def default_address(
    request: Request, address_id: UUID, user: Annotated[UUID, Depends(token_user)]
):
    with request.app.state.database.begin() as conn:
        require_verified_account(user, conn, exclusive=True)
        return addresses.set_default(conn, user, address_id)


@app.delete(PREFIX + "/addresses/{address_id}", status_code=204)
def delete_address(
    request: Request, address_id: UUID, user: Annotated[UUID, Depends(token_user)]
):
    with request.app.state.database.begin() as conn:
        require_verified_account(user, conn, exclusive=True)
        addresses.archive(conn, user, address_id)
    return Response(status_code=204)


def delivery_window(request: Request):
    return DeliveryWindow.starting_today(today(), request.app.state.delivery_limits)


@app.get(PREFIX + "/calendar/availability")
def availability(
    request: Request,
    user: Annotated[UUID, Depends(verified_user)],
    start: Annotated[DeliveryDate, Query(alias="from")],
    end: Annotated[DeliveryDate, Query(alias="to")],
    skip_weekends: bool = False,
    limit: int = Query(30, ge=1, le=100),
    cursor: str | None = Query(None, min_length=1, max_length=4096),
):
    return delivery_window(request).page(start, end, skip_weekends, user, limit, cursor)


@app.post(PREFIX + "/calendar/generate-dates", dependencies=[Depends(verified_user)])
def generate_dates(request: Request, body: GenerateDates):
    request.app.state.delivery_limits.check_count(body.day_count)
    return delivery_window(request).generate(body)


@app.post(PREFIX + "/calendar/validate-dates", dependencies=[Depends(verified_user)])
def validate_dates(request: Request, body: DateSelection):
    request.app.state.delivery_limits.check_count(body.day_count)
    return delivery_window(request).validate(body)


def implemented_contract():
    # Serve the shared Android contract restricted to routes that actually run.
    if app.openapi_schema is None:
        spec = json.loads((ROOT / "docs/api/openapi.json").read_text(encoding="utf-8"))
        routes = {
            (route.path, method.lower())
            for route in app.routes
            for method in (route.methods or ())
        }
        spec["paths"] = {
            p: {m: op for m, op in operations.items() if (p, m) in routes}
            for p, operations in spec["paths"].items()
            if any((p, m) in routes for m in operations)
        }
        app.openapi_schema = spec
    return app.openapi_schema


app.openapi = implemented_contract
