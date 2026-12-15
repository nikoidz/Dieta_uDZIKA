package pl.dietaudzika.app.presentation

import android.app.DatePickerDialog
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import java.math.BigDecimal
import java.time.Duration
import java.time.Instant
import java.time.LocalDate
import kotlinx.coroutines.delay
import pl.dietaudzika.app.R
import pl.dietaudzika.app.core.formattedPoints
import pl.dietaudzika.app.core.formattedPrice
import pl.dietaudzika.app.data.CheckoutRecord
import pl.dietaudzika.app.domain.*
import pl.dietaudzika.app.domain.Confirmation
import pl.dietaudzika.app.domain.ConfirmationResult

internal val changeKinds = listOf("CHANGE_DIET", "CHANGE_CALORIES", "REMOVE_MEAL", "RESTORE_MEAL",
    "CHANGE_ADDRESS", "MOVE_DAY", "CANCEL_DAY")

@Composable
internal fun DeliveryChanges(path: String, detail: DeliveryDetail, refresh: (String) -> Unit) {
    val context = LocalContext.current
    val origin = androidx.compose.ui.res.stringResource(R.string.api_origin)
    val record = remember(origin, path) { CheckoutRecord(context, origin, path, "delivery_confirmation") }
    var ticket by remember(record) { mutableStateOf(record.read()) }
    var storageError by remember { mutableStateOf(false) }
    val saved = ticket
    if (storageError) Text("Nie udało się zapisać stanu zmiany na urządzeniu. Sprawdź wolne miejsce.")
    if (saved != null) {
        val action = saved.substringBefore('/')
        val quoteId = saved.substringAfter('/')
        val model: SettlementViewModel = hiltViewModel()
        fun finish(message: String) {
            if (record.save(null)) refresh(message) else storageError = true
        }
        AccountSection(model.confirmation, Confirmation("$path/$action", quoteId)) { result ->
            when (result) {
                is ConfirmationResult.Accepted -> {
                    val message = when (result.receipt.state) {
                        "PENDING_PAYMENT" -> "Zmiana została zapisana i oczekuje na dopłatę."
                        "APPLIED" -> if (action == "cancel") "Dostawa została anulowana." else "Zmiana dostawy została zastosowana."
                        else -> "Odświeżono wynik zmiany."
                    }
                    LaunchedEffect(saved) { finish(message) }
                    if (storageError) OutlinedButton(onClick = { finish(message) }) { Text("Ponów zapis wyniku") }
                }
                is ConfirmationResult.Rejected -> {
                    Text(result.message)
                    OutlinedButton(onClick = { finish("") }) { Text("Odśwież dostawę") }
                }
            }
        }
        return
    }
    val day = detail.day
    val pending = detail.pending
    if (pending != null) {
        SectionTitle("Zmiana oczekuje na dopłatę")
        Text(changeLabel(pending.kind))
        InfoRow("Punkty wybrane na dopłatę", formattedPoints(pending.points))
        InfoRow("Dopłata", formattedPrice(pending.payable))
        Text("Termin płatności: " + timeLabel(pending.expires))
        val paymentId = pending.paymentId
        SandboxPayment(pending.id, paymentId, true, modification = true, expiresAt = pending.expires) { refresh("") }
        TextButton(onClick = { refresh("") }) { Text("Odśwież dostawę") }
        return
    }
    if (!day.canModify && !day.canCancel) {
        Text("Zmiany i anulowanie tej dostawy są niedostępne.")
        return
    }
    var editing by rememberSaveable { mutableStateOf(false) }
    if (!editing) {
        OutlinedButton(onClick = { editing = true }) { Text("Zmień lub anuluj dostawę") }
        return
    }
    val quotes: ChangeQuoteViewModel = hiltViewModel()
    val state = quoteState(quotes, "$path/modification-quote")
    var kind by rememberSaveable { mutableStateOf("") }
    val busy = state.busy
    val error = state.error

    fun preview(body: DayEdit, units: Long) {
        quotes.preview(state.screen, ChangeRequest.Single(body, units))
    }

    SectionTitle("Zmiana pojedynczej dostawy")
    val current = state.quote
    when {
        current != null -> {
            ChangeReview(current, busy, reprice = { units -> (state.request as? ChangeRequest.Single)?.let { preview(it.edit, units) } },
                confirm = {
                    val action = if (current.proposals.single().kind == "CANCEL_DAY") "cancel" else "modify"
                    val value = "$action/" + current.id
                    if (record.save(value)) {
                        storageError = false
                        ticket = value
                        quotes.clear(state.screen)
                    } else storageError = true
                })
            TextButton(enabled = !busy, onClick = { quotes.clear(state.screen) }) { Text("Zmień wybór") }
        }
        kind.isEmpty() -> {
            changeKinds.filter { if (it == "CANCEL_DAY") day.canCancel else day.canModify }.forEach {
                OutlinedButton(onClick = { kind = it; quotes.clear(state.screen) }) { Text(changeLabel(it)) }
            }
            TextButton(onClick = { editing = false }) { Text("Zamknij") }
        }
        else -> {
            Text(changeLabel(kind))
            ChangeChoices(detail, kind, !busy) { body ->
                kind = body.kind
                preview(body, 0)
            }
            if (busy) CircularProgressIndicator()
            TextButton(enabled = !busy, onClick = { kind = ""; quotes.clear(state.screen) }) { Text("Wybierz inną zmianę") }
        }
    }
    if (error.isNotEmpty()) {
        Text(error)
        RetryChangeQuote(state, quotes)
        TextButton(enabled = !busy, onClick = { refresh("") }) { Text("Odśwież szczegóły dostawy") }
    }
}

@Composable
internal fun ChangeChoices(detail: DeliveryDetail, kind: String, enabled: Boolean, group: Boolean = false, price: (DayEdit) -> Unit) {
    val day = detail.day
    val model: CheckoutViewModel = hiltViewModel()
    val dietId = day.dietId
    fun choice() = DayEdit(kind, day.version)
    when (kind) {
        "CANCEL_DAY" -> {
            Text("Zwrot za rozliczoną wartość dostawy trafi do Leśnej Skarbonki.")
            OutlinedButton(enabled = enabled, onClick = { price(choice()) }) { Text("Sprawdź zwrot za anulowanie") }
        }
        "CHANGE_DIET" -> {
            var selected by rememberSaveable { mutableStateOf<String?>(null) }
            AccountSection(model.diets, dietId) { diets ->
                if (diets.isEmpty()) Text("Brak innych dostępnych diet.")
                diets.forEach { diet -> OutlinedButton(enabled = enabled, onClick = { selected = diet.id }) { Text(diet.name) } }
                val id = selected
                if (id != null) AccountSection(model.details, id) { info ->
                    val variant = info.variants.find { it.kcal == day.kcal }
                    if (variant == null) Text("Dieta jest niedostępna przy obecnej kaloryczności.")
                    else Primary("${info.name} · ${variant.kcal} kcal", enabled) { price(choice().copy(variant = variant.id)) }
                }
            }
        }
        "CHANGE_CALORIES" -> AccountSection(model.details, dietId) { info ->
            val variants = info.variants.filter { it.kcal != day.kcal }
            if (variants.isEmpty()) Text("Brak innych wariantów kalorycznych.")
            variants.forEach { variant -> OutlinedButton(enabled = enabled,
                onClick = { price(choice().copy(kcal = variant.kcal)) }) { Text(if (group) "${variant.kcal} kcal" else "Wyceń ${variant.kcal} kcal") } }
        }
        "REMOVE_MEAL", "RESTORE_MEAL" -> {
            val remove = kind == "REMOVE_MEAL"
            val choices = detail.meals.filter { it.included == remove }
            if (choices.isEmpty()) Text("Brak posiłków do tej zmiany.")
            if (remove && choices.size == 1) {
                Text("Pozostał jeden posiłek. Możesz anulować całą dostawę.")
                if (!group) OutlinedButton(enabled = enabled, onClick = { price(choice().copy(kind = "CANCEL_DAY")) }) { Text("Wyceń anulowanie dostawy") }
            } else choices.forEach { portion ->
                OutlinedButton(enabled = enabled, onClick = { price(choice().copy(meal = portion.id)) }) {
                    Text(portion.name)
                }
            }
        }
        "CHANGE_ADDRESS" -> AccountSection(model.addresses, Unit) { addresses ->
            if (addresses.isEmpty()) Text("Dodaj adres w Profilu, aby można było go wybrać.")
            addresses.forEach { a -> OutlinedButton(enabled = enabled, onClick = { price(choice().copy(address = a.id)) }) {
                Text("${a.value.label} · ${a.value.display()}")
            } }
        }
        "MOVE_DAY" -> {
            val context = LocalContext.current
            var selected by rememberSaveable { mutableStateOf(day.date) }
            val date = LocalDate.parse(selected)
            OutlinedButton(enabled = enabled, onClick = {
                DatePickerDialog(context, { _,y,m,d -> selected = LocalDate.of(y,m+1,d).toString() },
                    date.year,date.monthValue-1,date.dayOfMonth).show()
            }) { Text("Wybierz termin · ${dateLabel(date)}") }
            Primary(if (group) "Wybierz termin" else "Sprawdź termin i wycenę", enabled && selected != day.date) { price(choice().copy(date = selected)) }
        }
    }
}

@Composable
private fun ChangeReview(quote: ChangeQuote, busy: Boolean, reprice: (Long) -> Unit, confirm: () -> Unit) {
    val proposed = quote.proposals.single()
    val cancel = proposed.kind == "CANCEL_DAY"
    Text(changeLabel(proposed.kind) + " · " + dateLabel(LocalDate.parse(proposed.day.date)))
    if (!cancel) {
        Text(proposed.day.diet + " · " + proposed.day.kcal + " kcal")
        DeliveryAddress(proposed.address)
        proposed.meals.forEach { Text(it.name + if (it.included) "" else " · usunięty") }
        InfoRow("Rzeczywista kaloryczność po zmianie", energyLabel(proposed.actualKcal))
    }
    InfoRow("Wartość przed zmianą", formattedPrice(quote.oldValue))
    InfoRow("Wartość po zmianie", formattedPrice(quote.newValue))
    ChangeTotals(quote, busy, if (cancel) "Potwierdź anulowanie dostawy" else "Potwierdź zmianę", reprice, confirm)
}

@Composable
internal fun ChangeTotals(quote: ChangeQuote, busy: Boolean, confirmLabel: String,
                          reprice: (Long) -> Unit, confirm: () -> Unit) {
    val expiry = quote.expires.toInstant()
    var expired by remember(expiry) { mutableStateOf(!expiry.isAfter(Instant.now())) }
    LaunchedEffect(expiry) {
        delay(Duration.between(Instant.now(), expiry).toMillis().coerceAtLeast(0) + 1)
        expired = true
    }
    InfoRow("Zwrot do Skarbonki", formattedPoints(quote.refund))
    val surcharge = quote.surcharge
    val used = quote.reserved
    var input by rememberSaveable(quote.id) { mutableStateOf(BigDecimal.valueOf(used,2).toPlainString().replace('.',',')) }
    val units = pointUnits(input)
    @Composable fun confirmation() {
        InfoRow("Punkty na dopłatę", formattedPoints(used))
        InfoRow("Do zapłaty w sandboxie", formattedPrice(quote.payable))
        Text("Wycena ważna do " + timeLabel(quote.expires.toString()))
        if (expired) Primary("Odśwież wycenę", !busy) { reprice(used) }
        else Primary(confirmLabel, !busy, confirm)
    }
    if (surcharge > 0) {
        InfoRow("Dopłata przed punktami", formattedPrice(surcharge))
        val model: SettlementViewModel = hiltViewModel()
        AccountSection(model.balance, quote.id) { balance ->
            InfoRow("Dostępne punkty", formattedPoints(balance))
            val maximum = minOf(balance,surcharge)
            OutlinedTextField(input, { input = it }, enabled = !busy, singleLine = true,
                label = { Text("Punkty na dopłatę") }, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal))
            OutlinedButton(enabled = !busy, onClick = { input = BigDecimal.valueOf(maximum,2).toPlainString().replace('.',',') }) { Text("Użyj maksimum") }
            if (units == null || units > maximum) Text("Podaj od 0 do ${formattedPoints(maximum)}, z dokładnością do 0,01 pkt.")
            else if (units != used) Primary("Przelicz dopłatę", !busy) { reprice(units) }
            else confirmation()
        }
    } else confirmation()
}
