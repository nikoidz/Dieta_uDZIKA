package pl.dietaudzika.app.presentation

import android.content.Intent
import android.net.Uri
import androidx.activity.ComponentActivity
import androidx.activity.compose.LocalActivity
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.platform.LocalContext
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.repeatOnLifecycle
import java.net.URI
import java.util.UUID
import java.time.Duration
import java.time.Instant
import java.time.OffsetDateTime
import kotlinx.coroutines.delay
import pl.dietaudzika.app.R
import pl.dietaudzika.app.core.formattedPrice
import pl.dietaudzika.app.data.AccountSession
import pl.dietaudzika.app.data.CheckoutRecord
import pl.dietaudzika.app.domain.PaymentTarget

@Composable
internal fun PendingOrders(session: AccountSession, user: String, open: () -> Unit) {
    val context = LocalContext.current
    val record = remember(user) { CheckoutRecord(context, session.origin, user) }
    if (record.read()?.startsWith("quote/") == true) return
    val model: AccountViewModel = hiltViewModel()
    var cursor by androidx.compose.runtime.saveable.rememberSaveable { mutableStateOf<String?>(null) }
    var error by remember { mutableStateOf("") }
    AccountSection(model.pending, cursor) { page ->
        if (page.orders.isNotEmpty()) SectionTitle("Zamówienia oczekujące na płatność")
        page.orders.forEach { order ->
            OutlinedButton(onClick = {
                if (record.save("order/" + order.id)) open()
                else error = "Nie udało się otworzyć potwierdzenia na urządzeniu."
            }) { Text(order.number + " · " + formattedPrice(order.payable)) }
        }
        if (page.next != null) OutlinedButton(onClick = { cursor = page.next }) { Text("Kolejne zamówienia") }
        if (cursor != null) OutlinedButton(onClick = { cursor = null }) { Text("Pierwsze zamówienia") }
        if (error.isNotEmpty()) Text(error)
    }
}

@Composable
internal fun SandboxPayment(targetId: String, initial: String?, due: Boolean,
                            modification: Boolean = false, expiresAt: String? = null, refreshOrder: () -> Unit) {
    val context = LocalContext.current
    val owner = LocalActivity.current as? ComponentActivity ?: return
    val model: PaymentViewModel = hiltViewModel()
    val login by model.sessionId.collectAsStateWithLifecycle()
    val visit = rememberSaveable { UUID.randomUUID().toString() }
    val screen = PaymentScreen(login ?: return, visit, PaymentTarget(targetId, modification), initial, due)
    val state by model.state.collectAsStateWithLifecycle()
    LaunchedEffect(screen) { model.attach(screen) }
    val value = state?.takeIf { it.screen == screen } ?: return
    val ident = value.id
    val busy = value.busy
    val currentRefresh by rememberUpdatedState(refreshOrder)
    var browserError by remember(screen) { mutableStateOf("") }

    val deadline = remember(expiresAt) { expiresAt?.let { OffsetDateTime.parse(it).toInstant() } }
    var timedOut by remember(deadline) { mutableStateOf(deadline?.isAfter(Instant.now()) == false) }
    LaunchedEffect(deadline) {
        if (deadline != null) {
            delay(Duration.between(Instant.now(), deadline).toMillis().coerceAtLeast(0) + 1)
            timedOut = true
        }
    }

    fun openBank(value: String) {
        if (deadline?.isAfter(Instant.now()) == false) { timedOut = true; return }
        browserError = ""
        try {
            val link = URI(value)
            require(link.rawQuery == null && link.rawFragment == null)
            val action = when {
                link.scheme == "https" && link.rawAuthority == "sandbox.przelewy24.pl" &&
                    link.rawPath.matches(Regex("/trnRequest/[a-zA-Z0-9_-]+")) ->
                    Intent(Intent.ACTION_VIEW, Uri.parse(value)).addCategory(Intent.CATEGORY_BROWSABLE)
                context.getString(R.string.api_origin) == "http://10.0.2.2:8000" &&
                    link.scheme == "http" && link.rawAuthority == "127.0.0.1:8000" &&
                    link.rawPath.matches(Regex("/platnosc/demo/[0-9a-f-]{36}")) ->
                    Intent(Intent.ACTION_VIEW, Uri.parse("http://10.0.2.2:8000" + link.rawPath))
                        .setClassName(context.packageName, "pl.dietaudzika.app.DemoPaymentActivity")
                else -> error("Nieobsługiwany adres płatności.")
            }
            context.startActivity(action)
        } catch (_: android.content.ActivityNotFoundException) {
            browserError = "Brak przeglądarki do otwarcia płatności."
        } catch (_: Exception) {
            browserError = "Nie można bezpiecznie otworzyć tego adresu płatności."
        }
    }

    LaunchedEffect(screen, value.redirect, value.refresh) {
        if (value.redirect == null && !value.refresh) return@LaunchedEffect
        if (model.sessionId.value != screen.owner) return@LaunchedEffect
        model.consume(screen)
        if (value.refresh) currentRefresh() else value.redirect?.let(::openBank)
    }
    LaunchedEffect(screen, ident, busy, value.revision, value.error, value.redirect, value.refresh) {
        if (ident == null || busy || value.error.isNotEmpty() || value.redirect != null || value.refresh) return@LaunchedEffect
        owner.lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            model.poll(screen, ident, value.revision)
        }
    }
    SectionTitle("Płatność")
    val shown = value.attempt?.takeIf { it.id == ident }
    if (shown != null) {
        Text(when (shown.state) {
            "VERIFIED" -> "Płatność potwierdzona."
            "REVIEW" -> "Wpłata wymaga sprawdzenia przez obsługę. Wstrzymaj kolejną płatność."
            "CANCELLED" -> "Ta próba płatności została anulowana."
            "FAILED" -> "Operator odrzucił rejestrację płatności."
            "EXPIRED" -> "Minął czas na opłacenie tej próby."
            else -> "Oczekujemy na potwierdzenie płatności."
        })
    }
    if (due && timedOut) {
        Text("Upłynął termin dopłaty. Sprawdź aktualny stan zmiany.")
        OutlinedButton(onClick = { currentRefresh() }) { Text("Sprawdź stan zmiany") }
    }
    if (due && !timedOut && (ident == null || shown?.state in listOf("FAILED","CANCELLED"))) {
        Primary(if (ident == null) "Przejdź do płatności" else "Rozpocznij nową próbę", !busy) {
            model.submit(screen, cancel = false)
        }
    }
    if (due && !timedOut && shown?.state == "PENDING") {
        shown.url?.let { link -> Primary("Otwórz płatność", !busy) { openBank(link) } }
        OutlinedButton(enabled = !busy, onClick = { model.submit(screen, cancel = true) }) { Text("Anuluj próbę płatności") }
    }
    if (busy) Text("Trwa aktualizacja płatności…")
    if (value.error.isNotEmpty()) {
        Text(value.error)
        OutlinedButton(enabled = !busy, onClick = { currentRefresh() }) { Text(if (modification) "Odśwież stan zmiany" else "Odśwież zamówienie") }
        if (ident != null) OutlinedButton(onClick = { model.retry(screen) }) { Text("Ponów odczyt statusu") }
    }
    if (browserError.isNotEmpty()) Text(browserError)
}
