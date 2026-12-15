package pl.dietaudzika.app.presentation

import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.platform.LocalContext
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import java.time.LocalDate
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import pl.dietaudzika.app.core.formattedPoints
import pl.dietaudzika.app.core.formattedPrice
import pl.dietaudzika.app.core.polish
import pl.dietaudzika.app.data.AccountSession
import pl.dietaudzika.app.data.CheckoutRecord
import pl.dietaudzika.app.domain.DeliveryDetail
import pl.dietaudzika.app.domain.PostalAddress

private val calendarDate = DateTimeFormatter.ofPattern("dd.MM.yyyy", polish)
private val historyTime = DateTimeFormatter.ofPattern("dd.MM.yyyy, HH:mm", polish)
internal fun dayDate(date: String) = LocalDate.parse(date).format(calendarDate)
internal fun timeLabel(time: String) = OffsetDateTime.parse(time).atZoneSameInstant(ZoneId.of("Europe/Warsaw")).format(historyTime)

internal fun statusLabel(code: String): String = when (code) {
    "ACTIVE" -> "Aktywne"
    "PENDING_PAYMENT" -> "Oczekuje na płatność"
    "PAID" -> "Opłacone"
    "EXPIRED" -> "Po terminie"
    "CANCELLED" -> "Anulowano"
    "COMPLETED" -> "Zrealizowano"
    "SCHEDULED" -> "Zaplanowano"
    "LOCKED" -> "Termin zmian minął"
    "VERIFIED" -> "Zweryfikowana"
    "REVIEW" -> "Do wyjaśnienia"
    "FAILED" -> "Odrzucona"
    "PENDING" -> "Oczekuje na potwierdzenie"
    else -> "Status nieznany"
}

@Composable
internal fun OrderHistory(open: (String) -> Unit) {
    val model: HistoryViewModel = hiltViewModel()
    var showStatistics by rememberSaveable { mutableStateOf(false) }
    Heading("Historia zamówień")
    OutlinedButton(onClick = { showStatistics = !showStatistics }) {
        Text(if (showStatistics) "Ukryj statystyki zakupów" else "Moje statystyki zakupów")
    }
    if (showStatistics) CustomerStatistics(model)
    HistoryEntries(model.orders, Unit, "Nie masz jeszcze zamówień.") { order ->
        SectionTitle(order.diet + " · ${order.kcal} kcal")
        Text(order.number + " · " + timeLabel(order.created))
        InfoRow("Status zamówienia", statusLabel(order.status))
        OutlinedButton(onClick = { open(order.id) }) { Text("Szczegóły zamówienia") }
    }
}

@Composable
internal fun HistoryOrder(session: AccountSession, id: String, day: (String) -> Unit,
                          cancelDays: (String, String) -> Unit, modifyDays: (String, String) -> Unit,
                          reorder: (String?, String?, Int, String?) -> Unit) {
    val context = LocalContext.current
    val checkout: CheckoutViewModel = hiltViewModel()
    var error by remember { mutableStateOf("") }
    Heading("Szczegóły zamówienia")
    val model: HistoryViewModel = hiltViewModel()
    AccountSection(model.details, id) { order ->
        SectionTitle(order.row.diet + " · ${order.row.kcal} kcal")
        Text(order.row.number + " · " + timeLabel(order.row.created))
        InfoRow("Status zamówienia", statusLabel(order.row.status))
        InfoRow("Początkowa liczba dni", order.days.toString())
        InfoRow("Zrealizowane dostawy", order.completed.toString())
        InfoRow("Anulowane dostawy", order.cancelled.toString())
        InfoRow("Cena przed rabatem", formattedPrice(order.base))
        InfoRow("Rabat (${order.percent}%)", formattedPrice(order.discount))
        val paid = order.paid
        InfoRow(if (paid) "Punkty wydane przy zakupie" else "Punkty wybrane przy zakupie",
            formattedPoints(order.spent))
        InfoRow("Wpłaty Przelewy24 z dopłatami", formattedPrice(order.payments))
        InfoRow("Punkty przyznane i przywrócone", formattedPoints(order.credited))
        val paymentState = when {
            order.paymentStatus != null -> statusLabel(order.paymentStatus)
            paid && order.payable == 0L -> "Opłacono punktami"
            else -> "Brak zarejestrowanej płatności"
        }
        InfoRow("Płatność za zamówienie", paymentState)
        if (order.demo) Text("Płatność demonstracyjna")
        val available = order.available
        if (!available) Text("Ta dieta jest obecnie niedostępna w katalogu.")
        val offer = order.offer
        if (offer != null) InfoRow("Oferta przedłużenia ważna do", timeLabel(offer.expires))
        AccountSection(checkout.profile, Unit) { profile ->
            Primary(if (offer != null) "Przedłuż dietę z rabatem ${offer.percent}%" else if (available) "Zamów tę dietę ponownie" else "Wybierz inną dietę") {
                val record = CheckoutRecord(context, session.origin, profile.id)
                error = record.prepareNewOrder().orEmpty()
                if (error.isEmpty()) {
                    if (available) reorder(order.dietId, order.variantId, order.days, offer?.id)
                    else reorder(null, null, 1, offer?.id)
                }
            }
        }
        if (error.isNotEmpty()) Text(error)
        SectionTitle("Terminy dostaw")
        val savedChange = editRecord(context, session.origin, id).read()
        if (order.row.status == "ACTIVE" || savedChange != null) {
            OutlinedButton(onClick = { modifyDays(id, order.row.number) }) {
                Text(if (savedChange == null) "Zmień wybrane dostawy" else "Odbierz wynik zmiany dostaw")
            }
        }
        val pendingBatch = batchRecord(context, session.origin, id)
        if (order.row.status == "ACTIVE" || pendingBatch.read() != null) {
            OutlinedButton(onClick = { cancelDays(id, order.row.number) }) {
                Text(if (pendingBatch.read() == null) "Anuluj wybrane dostawy" else "Odbierz wynik anulowania")
            }
        }
        HistoryEntries(model.days, id, "Brak zapisanych terminów.") { delivery ->
            OutlinedButton(onClick = { day(delivery.id) }) {
                Text(dayDate(delivery.date) + " · " + statusLabel(delivery.status))
            }
        }
    }
}

internal fun changeLabel(kind: String) = when (kind) {
    "MODIFY_DAYS" -> "Zmiana wybranych dostaw"
    "CHANGE_DIET" -> "Zmiana diety"
    "CHANGE_CALORIES" -> "Zmiana kaloryczności"
    "MOVE_DAY" -> "Przeniesienie dostawy"
    "CHANGE_ADDRESS" -> "Zmiana adresu"
    "REMOVE_MEAL" -> "Usunięcie posiłku"
    "RESTORE_MEAL" -> "Przywrócenie posiłku"
    "CANCEL_DAY" -> "Anulowanie dostawy"
    else -> "Zmiana dostawy"
}

@Composable
internal fun HistoryDay(orderId: String, dayId: String) {
    val path = "orders/$orderId/days/$dayId"
    var revision by rememberSaveable { mutableIntStateOf(0) }
    var notice by remember { mutableStateOf("") }
    Heading("Szczegóły dostawy")
    if (notice.isNotEmpty()) Text(notice)
    val model: SettlementViewModel = hiltViewModel()
    AccountSection(model.day, path, revision) { detail ->
        DeliverySnapshot(detail) {
            DeliveryChanges(path, detail) { message -> notice = message; revision++ }
        }
    }
}

@Composable
internal fun DeliveryAddress(address: PostalAddress) {
    Text(address.display())
    if (address.instructions.isNotBlank()) Text(address.instructions)
}

@Composable
internal fun DeliverySnapshot(detail: DeliveryDetail, actions: @Composable () -> Unit = {}) {
    val day = detail.day
    Text(dayDate(day.date) + " · " + statusLabel(day.status))
    SectionTitle(day.diet + " · ${day.kcal} kcal")
    InfoRow("Rozliczona wartość dnia", formattedPrice(day.paid))
    DeliveryAddress(detail.address)
    InfoRow("Rzeczywista kaloryczność dnia", energyLabel(detail.actualKcal))
    actions()
    SectionTitle("Posiłki")
    if (detail.meals.isEmpty()) Text("Brak posiłków w tej dostawie.")
    detail.meals.forEach { meal -> key(meal.id) { MealDetails(meal) } }
    SectionTitle("Historia zmian")
    if (detail.history.isEmpty()) Text("Brak zmian tej dostawy.")
    detail.history.forEach { event ->
        Text(timeLabel(event.at) + " · " + changeLabel(event.kind))
        val before = event.before
        val after = event.after
        if (before.date != after.date) Text(dayDate(before.date) + " → " + dayDate(after.date))
        if (before.diet != after.diet) Text(before.diet + " → " + after.diet)
        if (before.kcal != after.kcal) Text("${before.kcal} → ${after.kcal} kcal")
        event.changedMeals.forEach { name -> InfoRow("Posiłek", name) }
        event.beforeAddress?.let { address ->
            SectionTitle("Poprzedni adres")
            if (address.label.isNotBlank()) Text(address.label)
            DeliveryAddress(address)
        }
        event.afterAddress?.let { address ->
            SectionTitle("Nowy adres")
            if (address.label.isNotBlank()) Text(address.label)
            DeliveryAddress(address)
        }
        if (event.refund > 0) InfoRow("Zwrot", formattedPoints(event.refund))
        if (event.surcharge > 0) InfoRow("Dopłata", formattedPrice(event.surcharge))
    }
}
