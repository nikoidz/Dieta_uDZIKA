package pl.dietaudzika.app.presentation

import android.content.Context
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.platform.LocalContext
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import pl.dietaudzika.app.core.formattedPoints
import pl.dietaudzika.app.core.formattedPrice
import pl.dietaudzika.app.data.AccountSession
import pl.dietaudzika.app.data.CheckoutRecord
import pl.dietaudzika.app.domain.*
import pl.dietaudzika.app.domain.Confirmation
import pl.dietaudzika.app.domain.ConfirmationResult
import pl.dietaudzika.app.domain.DaySelection

internal fun editRecord(context: Context, origin: String, orderId: String) =
    CheckoutRecord(context, origin, orderId, "group_edit_confirmation")

@Composable
internal fun BatchChanges(session: AccountSession, orderId: String, number: String, finish: () -> Unit) {
    val model: SettlementViewModel = hiltViewModel()
    val context = LocalContext.current
    val record = remember(session.origin, orderId) { editRecord(context, session.origin, orderId) }
    var ticket by remember(record) { mutableStateOf(record.read()) }
    var revision by rememberSaveable { mutableIntStateOf(0) }
    var notice by remember { mutableStateOf("") }
    var edits by rememberSaveable(orderId) { mutableStateOf<Map<String, DayEdit>>(hashMapOf()) }
    Heading("Zmiana wybranych dostaw")
    Text("Zamówienie $number")
    if (notice.isNotBlank()) Text(notice)
    val path = "orders/$orderId/modify-days"
    val pending = ticket
    if (pending != null) {
        GroupReceipt(model, path, pending, leavePending = finish) { completed ->
            if (record.save(null)) {
                ticket = null
                if (completed) finish() else revision++
            } else notice = "Nie udało się zapisać wyniku na urządzeniu."
        }
    } else AccountSection(model.days, DaySelection(orderId, cancel = false), revision) { days ->
        GroupEditForm(orderId, days, edits, updateEdits = { edits = it },
            refresh = { notice = ""; revision++ }) { id ->
            if (ticket != null) return@GroupEditForm
            if (record.save(id)) {
                notice = ""
                ticket = id
            } else notice = "Nie udało się zapisać potwierdzenia na urządzeniu. Spróbuj ponownie."
        }
    }
}

@Composable
private fun GroupEditForm(
    orderId: String, days: List<SelectableDay>, edits: Map<String, DayEdit>,
    updateEdits: (HashMap<String, DayEdit>) -> Unit, refresh: () -> Unit, confirm: (String) -> Unit
) {
    var editing by rememberSaveable { mutableStateOf<String?>(null) }
    var pageIndex by rememberSaveable { mutableIntStateOf(0) }
    val model: SettlementViewModel = hiltViewModel()
    val quotes: ChangeQuoteViewModel = hiltViewModel()
    val state = quoteState(quotes, "orders/$orderId/modify-days/quote")
    val busy = state.busy
    val error = state.error
    val chosen = days.filter { it.selectionKey in edits }
    val stale = chosen.size != edits.size
    fun refreshDays() {
        quotes.clear(state.screen)
        refresh()
    }
    fun preview(units: Long) {
        if (busy || stale || chosen.isEmpty()) return
        val selections = chosen.map { it.id to edits.getValue(it.selectionKey) }
        quotes.preview(state.screen, ChangeRequest.Group(selections, units))
    }
    val result = state.quote
    val day = days.find { it.selectionKey == editing }
    when {
        result != null -> {
            SectionTitle("Podsumowanie wybranych dostaw")
            result.proposals.forEach { item ->
                SectionTitle(dayDate(item.original) + " · " + changeLabel(item.kind))
                Text("Po zmianie: " + dayDate(item.day.date) + " · " + item.day.diet + " · " + item.day.kcal + " kcal")
                DeliveryAddress(item.address)
                item.meals.forEach { Text(it.name + if (it.included) "" else " · usunięty") }
                InfoRow("Kaloryczność posiłków", energyLabel(item.actualKcal))
                InfoRow("Zwrot", formattedPoints(item.refund))
                InfoRow("Dopłata", formattedPrice(item.surcharge))
            }
            SectionTitle("Rozliczenie całej grupy")
            ChangeTotals(result, busy, "Potwierdź zmiany wybranych dostaw", ::preview) { confirm(result.id) }
            TextButton(enabled = !busy, onClick = { quotes.clear(state.screen) }) { Text("Edytuj wybór dostaw") }
        }
        day != null -> key(day.selectionKey) {
            SectionTitle(dayDate(day.date))
            var kind by rememberSaveable { mutableStateOf("") }
            AccountSection(model.day, "orders/$orderId/days/${day.id}") { detail ->
                val current = detail.day
                if (!current.canModify || current.version != day.version) {
                    Text("Dostawa uległa zmianie. Odśwież listę i wybierz termin ponownie.")
                    OutlinedButton(onClick = ::refreshDays) { Text("Odśwież listę") }
                } else if (kind.isEmpty()) {
                    changeKinds.filter { it != "CANCEL_DAY" }.forEach { option ->
                        OutlinedButton(onClick = { kind = option }) { Text(changeLabel(option)) }
                    }
                } else {
                    Text(changeLabel(kind))
                    ChangeChoices(detail, kind, true, group = true) { body ->
                        updateEdits(HashMap(edits).apply { put(day.selectionKey, body) })
                        editing = null
                        quotes.clear(state.screen)
                    }
                    TextButton(onClick = { kind = "" }) { Text("Wybierz inny rodzaj zmiany") }
                }
            }
            TextButton(onClick = { editing = null }) { Text("Wróć do listy") }
        }
        else -> {
            if (days.isEmpty()) Text("W tym zamówieniu nie ma dostaw dostępnych do zmiany.")
            else {
                Text("Wybierz termin i ustaw zmianę. Możesz dodać kolejne dni do tej samej wyceny.")
                val last = days.lastIndex / 12
                val page = pageIndex.coerceIn(0, last)
                days.drop(page * 12).take(12).forEach { option ->
                    val existing = edits[option.selectionKey]
                    OutlinedButton(enabled = !busy, onClick = { quotes.clear(state.screen); editing = option.selectionKey }) {
                        Text(dayDate(option.date) + (existing?.let { " · " + changeLabel(it.kind) } ?: " · Dodaj"))
                    }
                    if (existing != null) TextButton(enabled = !busy, onClick = {
                        updateEdits(HashMap(edits).apply { remove(option.selectionKey) })
                        quotes.clear(state.screen)
                    }) { Text("Usuń z wyboru · " + dayDate(option.date)) }
                }
                if (last > 0) {
                    Text("Strona ${page + 1} z ${last + 1}")
                    TextButton(enabled = !busy && page > 0, onClick = { pageIndex = page - 1 }) { Text("Poprzednia") }
                    TextButton(enabled = !busy && page < last, onClick = { pageIndex = page + 1 }) { Text("Następna") }
                }
                InfoRow("Wybrane dostawy", chosen.size.toString())
                Primary("Sprawdź wspólną wycenę", !busy && !stale && chosen.isNotEmpty()) { preview(0) }
            }
            TextButton(enabled = !busy, onClick = ::refreshDays) { Text("Odśwież listę dostaw") }
        }
    }
    if (stale) {
        Text("Część wybranych dostaw zmieniła się. Sprawdź wybór przed pobraniem wyceny.")
        OutlinedButton(enabled = !busy, onClick = {
            val current = days.mapTo(hashSetOf()) { it.selectionKey }
            updateEdits(HashMap(edits.filterKeys { it in current }))
            editing = null
            quotes.clear(state.screen)
        }) { Text("Usuń nieaktualne pozycje z wyboru") }
    }
    if (busy) CircularProgressIndicator()
    if (error.isNotBlank()) {
        Text(error)
        OutlinedButton(enabled = !busy, onClick = ::refreshDays) { Text("Odśwież listę dostaw") }
    }
    if (!stale) RetryChangeQuote(state, quotes)
}

@Composable
private fun GroupReceipt(
    model: SettlementViewModel, path: String, id: String,
    leavePending: () -> Unit, close: (Boolean) -> Unit
) {
    AccountSection(model.confirmation, Confirmation(path, id)) { confirmed ->
        if (confirmed is ConfirmationResult.Rejected) {
            Text(confirmed.message)
            Primary("Wróć do listy dostaw") { close(false) }
            return@AccountSection
        }
        val result = (confirmed as ConfirmationResult.Accepted).receipt
        var revision by rememberSaveable { mutableIntStateOf(0) }
        AccountSection(model.groupReceipt, "$path/${result.id}", revision) { receipt ->
            val state = receipt.state
            SectionTitle(when (state) {
                "APPLIED" -> "Zmiany zapisane"
                "PENDING_PAYMENT" -> "Zmiany czekają na dopłatę"
                "EXPIRED" -> "Upłynął termin rozliczenia"
                else -> "Stan zmiany: " + statusLabel(state)
            })
            result.lines.forEach { day ->
                InfoRow(dayDate(day.date), "Zwrot " + formattedPoints(day.refund) +
                    " · Dopłata " + formattedPrice(day.surcharge))
            }
            if (state == "PENDING_PAYMENT") {
                InfoRow("Do zapłaty", formattedPrice(receipt.payable))
                Text("Termin płatności: " + timeLabel(receipt.expires))
                val payment = receipt.paymentId
                SandboxPayment(result.id, payment, true, modification = true, expiresAt = receipt.expires) { revision++ }
                TextButton(onClick = { revision++ }) { Text("Odśwież stan rozliczenia") }
                OutlinedButton(onClick = leavePending) { Text("Wróć do zamówienia") }
            } else Primary("Gotowe") { close(true) }
        }
    }
}
