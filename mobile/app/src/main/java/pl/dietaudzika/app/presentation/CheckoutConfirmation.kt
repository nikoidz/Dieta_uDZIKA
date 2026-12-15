package pl.dietaudzika.app.presentation

import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.platform.LocalContext
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import pl.dietaudzika.app.core.formattedPoints
import pl.dietaudzika.app.core.formattedPrice
import pl.dietaudzika.app.data.AccountSession
import pl.dietaudzika.app.data.CheckoutRecord
import pl.dietaudzika.app.domain.Confirmation
import pl.dietaudzika.app.domain.ConfirmationResult

@Composable
internal fun CheckoutGate(session: AccountSession, home: () -> Unit, content: @Composable ((String) -> Unit) -> Unit) {
    val context = LocalContext.current
    val model: SettlementViewModel = hiltViewModel()
    AccountSection(model.profile, Unit) { profile ->
        val user = profile.id
        val record = remember(user) { CheckoutRecord(context, session.origin, user) }
        var state by remember(record) { mutableStateOf(record.read()) }
        var storageError by remember { mutableStateOf(false) }
        fun save(value: String?): Boolean {
            val saved = record.save(value)
            storageError = !saved
            if (saved) state = value
            return saved
        }
        val ticket = state
        when {
            ticket == null -> content { quote ->
                if (state == null) save("quote/$quote")
            }
            ticket.startsWith("quote/") -> SubmitOrder(model, ticket.substringAfter('/'),
                received = { order -> save("order/$order") }, restart = { save(null) })
            else -> OrderReceipt(model, ticket.substringAfter('/')) { if (save(null)) home() }
        }
        if (storageError) Text("Nie udało się zapisać stanu zakupu na urządzeniu. Sprawdź wolne miejsce i ponów próbę.")
    }
}

@Composable
private fun SubmitOrder(model: SettlementViewModel, quote: String, received: (String) -> Boolean, restart: () -> Unit) {
    Heading("Potwierdzenie zamówienia")
    AccountSection(model.confirmation, Confirmation("orders", quote)) { result ->
        when (result) {
            is ConfirmationResult.Accepted -> {
                val id = result.receipt.id
                var failed by remember { mutableStateOf(false) }
                LaunchedEffect(id) { failed = !received(id) }
                if (failed) {
                    Text("Serwer przyjął zamówienie. Nie udało się zapisać potwierdzenia na urządzeniu.")
                    Primary("Ponów zapis potwierdzenia") { failed = !received(id) }
                } else CircularProgressIndicator()
            }
            is ConfirmationResult.Rejected -> {
                Text(result.message)
                Primary("Wróć do konfiguracji", click = restart)
            }
        }
    }
}

@Composable
private fun OrderReceipt(model: SettlementViewModel, orderId: String, finish: () -> Unit) {
    var revision by rememberSaveable { mutableIntStateOf(0) }
    Heading("Zamówienie przyjęte")
    AccountSection(model.order, orderId, revision) { order ->
        InfoRow("Numer zamówienia", order.number)
        InfoRow("Liczba dostaw", order.count.toString())
        val status = order.status
        Text(when (status) {
            "ACTIVE" -> "Dieta jest aktywna."
            "PENDING_PAYMENT" -> "Zamówienie oczekuje na płatność."
            "EXPIRED" -> "Upłynął termin płatności. Zamówienie wygasło."
            "PAID" -> "Płatność została przyjęta."
            "COMPLETED" -> "Zamówienie zostało zrealizowane."
            "CANCELED", "CANCELLED" -> "Zamówienie zostało anulowane."
            else -> "Status zamówienia: $status"
        })
        InfoRow(if (status == "PENDING_PAYMENT") "Punkty wybrane do płatności" else "Punkty w zamówieniu",
            formattedPoints(order.points))
        InfoRow(if (status == "PENDING_PAYMENT") "Pozostało do zapłaty" else "Część pieniężna zamówienia",
            formattedPrice(order.payable))
        OutlinedButton(onClick = { revision++ }) { Text("Odśwież status") }
        val paymentId = order.paymentId
        if (status == "PENDING_PAYMENT" || paymentId != null) {
            SandboxPayment(orderId, paymentId, status == "PENDING_PAYMENT") { revision++ }
        }
        if (status == "PENDING_PAYMENT") OutlinedButton(onClick = finish) { Text("Wróć na start") }
        else Primary("Zakończ i wróć na start", click = finish)
    }
}
