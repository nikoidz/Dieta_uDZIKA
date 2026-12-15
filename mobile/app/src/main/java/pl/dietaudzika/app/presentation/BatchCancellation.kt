package pl.dietaudzika.app.presentation

import android.content.Context
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.selection.toggleable
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import java.time.Duration
import java.time.Instant
import kotlinx.coroutines.delay
import pl.dietaudzika.app.core.formattedPoints
import pl.dietaudzika.app.data.AccountSession
import pl.dietaudzika.app.data.CheckoutRecord
import pl.dietaudzika.app.domain.*
import pl.dietaudzika.app.domain.Confirmation
import pl.dietaudzika.app.domain.ConfirmationResult
import pl.dietaudzika.app.domain.DaySelection

internal fun batchRecord(context: Context, origin: String, orderId: String) =
    CheckoutRecord(context, origin, orderId, "cancel_days_confirmation")

@Composable
internal fun BatchCancellation(session: AccountSession, orderId: String, number: String, finish: () -> Unit) {
    val context = LocalContext.current
    val record = remember(session.origin, orderId) { batchRecord(context, session.origin, orderId) }
    var pending by remember(record) { mutableStateOf(record.read()) }
    var revision by rememberSaveable { mutableIntStateOf(0) }
    var notice by remember { mutableStateOf("") }
    var keys by rememberSaveable(orderId) { mutableStateOf<List<String>>(arrayListOf()) }
    Heading("Anulowanie wybranych dostaw")
    Text("Zamówienie $number")
    if (notice.isNotEmpty()) Text(notice)
    val model: SettlementViewModel = hiltViewModel()
    val ticket = pending
    if (ticket != null) {
        BatchConfirmation(model, orderId, ticket) { completed ->
            if (record.save(null)) {
                pending = null
                if (completed) finish() else {
                    notice = "Wybierz dostawy z aktualnej listy i pobierz nową wycenę."
                    revision++
                }
            } else notice = "Nie udało się zapisać wyniku na urządzeniu. Spróbuj ponownie."
        }
    } else AccountSection(model.days, DaySelection(orderId, cancel = true), revision) { days ->
        BatchSelection(orderId, days, keys, updateKeys = { keys = it },
            refresh = { notice = ""; revision++ }) { quote ->
            if (pending == null) {
                if (record.save(quote)) {
                    notice = ""
                    pending = quote
                } else notice = "Nie udało się zapisać potwierdzenia na urządzeniu. Ponów próbę."
            }
        }
    }
}

@Composable
private fun BatchSelection(
    orderId: String, days: List<SelectableDay>, keys: List<String>,
    updateKeys: (ArrayList<String>) -> Unit, refresh: () -> Unit, submit: (String) -> Unit
) {
    val eligible = remember(days) { days.filter { it.eligible } }
    val chosen = eligible.filter { it.selectionKey in keys }
    val stale = chosen.size != keys.size
    var pageIndex by rememberSaveable { mutableIntStateOf(0) }
    val quotes: ChangeQuoteViewModel = hiltViewModel()
    val state = quoteState(quotes, "orders/$orderId/cancel-days/quote")
    val busy = state.busy
    val error = state.error

    fun requestQuote() {
        if (busy || stale || chosen.isEmpty()) return
        quotes.preview(state.screen, ChangeRequest.Cancel(chosen))
    }
    fun refreshDays() {
        quotes.clear(state.screen)
        refresh()
    }

    val preview = state.quote
    if (preview == null) {
        if (eligible.isEmpty()) Text("W tym zamówieniu nie ma dostaw dostępnych do anulowania.")
        else {
            Text("Zaznacz dni do anulowania. Zwrot rozliczonej wartości otrzymasz w punktach Leśnej Skarbonki.")
            val lastPage = eligible.lastIndex / 12
            val page = pageIndex.coerceIn(0, lastPage)
            eligible.drop(page * 12).take(12).forEach { day ->
                val selected = day.selectionKey in keys
                Row(Modifier.fillMaxWidth().toggleable(value = selected, enabled = !busy, role = Role.Checkbox,
                    onValueChange = { include ->
                        updateKeys(ArrayList(if (include) keys + day.selectionKey else keys - day.selectionKey))
                        quotes.clear(state.screen)
                    }), verticalAlignment = Alignment.CenterVertically) {
                    Checkbox(selected, onCheckedChange = null, enabled = !busy)
                    Text(dayDate(day.date))
                }
            }
            if (lastPage > 0) {
                Text("Strona ${page + 1} z ${lastPage + 1}")
                Row {
                    TextButton(enabled = !busy && page > 0, onClick = { pageIndex = page - 1 }) { Text("Poprzednia") }
                    TextButton(enabled = !busy && page < lastPage, onClick = { pageIndex = page + 1 }) { Text("Następna") }
                }
            }
            InfoRow("Liczba wybranych dostaw", chosen.size.toString())
            Primary("Sprawdź łączny zwrot", !busy && !stale && chosen.isNotEmpty()) { requestQuote() }
        }
        TextButton(enabled = !busy, onClick = ::refreshDays) { Text("Odśwież listę dostaw") }
    } else {
        val expiry = preview.expires.toInstant()
        var expired by remember(expiry) { mutableStateOf(!expiry.isAfter(Instant.now())) }
        LaunchedEffect(expiry) {
            delay(Duration.between(Instant.now(), expiry).toMillis().coerceAtLeast(0) + 1)
            expired = true
        }
        SectionTitle("Dostawy do anulowania")
        Text(chosen.joinToString(", ") { dayDate(it.date) })
        InfoRow("Liczba dostaw", chosen.size.toString())
        InfoRow("Łączny zwrot do Skarbonki", formattedPoints(preview.refund))
        if (expired) {
            Text("Wycena wygasła.")
            Primary("Pobierz nową wycenę", !busy) { requestQuote() }
        } else {
            Text("Wycena ważna do " + timeLabel(preview.expires.toString()))
            Primary("Potwierdź anulowanie wybranych dostaw", !busy) { submit(preview.id) }
        }
        OutlinedButton(enabled = !busy, onClick = { quotes.clear(state.screen) }) { Text("Zmień wybór dni") }
    }
    if (stale) {
        Text("Część wybranych dostaw zmieniła się. Sprawdź wybór przed pobraniem wyceny.")
        OutlinedButton(enabled = !busy, onClick = {
            updateKeys(ArrayList(chosen.map { it.selectionKey }))
            quotes.clear(state.screen)
        }) { Text("Usuń nieaktualne pozycje z wyboru") }
    }
    if (busy) CircularProgressIndicator()
    if (error.isNotEmpty()) {
        Text(error)
        if (!stale) RetryChangeQuote(state, quotes)
        if (preview != null) TextButton(enabled = !busy, onClick = ::refreshDays) { Text("Odśwież listę dostaw") }
    }
}

@Composable
private fun BatchConfirmation(model: SettlementViewModel, orderId: String, quoteId: String,
                              close: (Boolean) -> Unit) {
    AccountSection(model.confirmation, Confirmation("orders/$orderId/cancel-days", quoteId)) { result ->
        if (result is ConfirmationResult.Accepted) {
            SectionTitle("Potwierdzenie anulowania")
            val entries = result.receipt.lines
            InfoRow("Anulowane dostawy", entries.size.toString())
            entries.forEach { row ->
                InfoRow(row.date.takeIf { it.isNotEmpty() }?.let(::dayDate) ?: "Dostawa", formattedPoints(row.refund))
            }
            InfoRow("Łączny zwrot", formattedPoints(entries.sumOf { it.refund }))
            Primary("Gotowe") { close(true) }
        }
        else if (result is ConfirmationResult.Rejected) {
            Text(result.message)
            Primary("Wróć do wyboru dostaw") { close(false) }
        }
    }
}
