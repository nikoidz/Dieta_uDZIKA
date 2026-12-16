package pl.dietaudzika.app.presentation

import android.app.DatePickerDialog
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import java.time.LocalDate
import java.time.YearMonth
import java.time.format.DateTimeFormatter
import java.util.UUID
import pl.dietaudzika.app.core.polish
import pl.dietaudzika.app.core.warsawToday
import pl.dietaudzika.app.domain.CalendarQuery
import pl.dietaudzika.app.domain.CatalogVariant
import pl.dietaudzika.app.domain.DateRange
import pl.dietaudzika.app.domain.OrderSelection

@Composable
internal fun CheckoutDelivery(diet: String, variant: CatalogVariant, count: Int, promotion: String?, linkReceipt: String?, confirm: (String) -> Unit, configure: () -> Unit) {
    val model: CheckoutViewModel = hiltViewModel()
    var choosingAddress by rememberSaveable { mutableStateOf(false) }
    var editing by rememberSaveable { mutableStateOf(false) }
    var revision by rememberSaveable { mutableIntStateOf(0) }
    var selected by rememberSaveable { mutableStateOf<String?>(null) }
    val context = LocalContext.current
    val owner by model.sessionId.collectAsStateWithLifecycle()
    val visit = rememberSaveable { UUID.randomUUID().toString() }
    val screen = CheckoutScreen(owner ?: return, visit)
    val current by model.state.collectAsStateWithLifecycle()
    val state = current?.takeIf { it.screen == screen } ?: CheckoutState(screen)
    var monthText by rememberSaveable { mutableStateOf(YearMonth.from(warsawToday()).toString()) }
    val month = YearMonth.parse(monthText)
    var dates by rememberSaveable { mutableStateOf<List<String>>(arrayListOf()) }
    var skip by rememberSaveable { mutableStateOf(false) }
    var start by rememberSaveable { mutableStateOf(warsawToday().toString()) }
    var end by rememberSaveable { mutableStateOf<String?>(null) }
    val busy = state.busy
    val error = state.error
    fun resetResult() = model.clear(screen)
    LaunchedEffect(screen, state.generated) {
        val generated = state.generated ?: return@LaunchedEffect
        dates = ArrayList(generated)
        monthText = YearMonth.from(LocalDate.parse(generated.first())).toString()
        resetResult()
    }
    if (choosingAddress) {
        fun back() {
            if (editing) { editing = false; revision++ }
            else if (state.quote != null) resetResult()
            else { resetResult(); choosingAddress = false }
        }
        BackHandler(onBack = ::back)
        if (editing) {
            AddressBook { editing = false; revision++ }
            return
        }
        AccountSection(model.addresses, Unit, revision) { addresses ->
            val address = addresses.find { it.id == selected }
                ?: addresses.firstOrNull { it.default }
                ?: addresses.firstOrNull()
            fun price(units: Long) {
                if (address != null && dates.size == count) model.price(screen,
                    OrderSelection(variant.id, address.id, dates.toList(), skip, promotion, linkReceipt), units)
            }
            val quote = state.quote
            if (quote != null && address != null) {
                CheckoutReview(diet, variant.kcal, address.value.display(), dates, quote, busy, error,
                    reprice = ::price, edit = ::resetResult, confirm = confirm)
            } else {
                SectionTitle("Adres dostawy")
                if (address == null) Text("Dodaj adres, aby wycenić dostawy.")
                else {
                    LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        items(addresses, key = { it.id }) { item ->
                            FilterChip(selected = item.id == address.id, enabled = !busy,
                                onClick = { selected = item.id; resetResult() },
                                label = { Text(item.value.label + if (item.default) " · domyślny" else "") })
                        }
                    }
                    Text(address.value.display())
                    if (!address.region.deliverable) Text("Adres jest poza obszarem dostawy.")
                }
                OutlinedButton(enabled = !busy, onClick = { resetResult(); editing = true }) { Text("Zarządzaj adresami") }
                Primary("Pobierz wycenę dostaw", address?.region?.deliverable == true && !busy) { price(0) }
                if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
                if (error.isNotEmpty()) Text(error)
            }
        }
        OutlinedButton(enabled = !busy, onClick = { resetResult(); choosingAddress = false }) { Text("Wróć do wyboru terminów") }
        return
    }
    fun pick(initial: String, accept: (String) -> Unit) {
        val day = LocalDate.parse(initial)
        DatePickerDialog(context, { _,y,m,d -> accept(LocalDate.of(y,m+1,d).toString()) },
            day.year, day.monthValue-1, day.dayOfMonth).show()
    }
    fun backToConfiguration() { resetResult(); configure() }
    BackHandler(onBack = ::backToConfiguration)
    OutlinedButton(enabled = !busy, onClick = ::backToConfiguration) { Text("Wróć do konfiguracji diety") }
    fun generate() = model.generate(screen, DateRange(start, end, count, skip))
    SectionTitle("Terminy dostaw")
    Row(verticalAlignment = Alignment.CenterVertically) {
        Checkbox(checked = skip, enabled = !busy, onCheckedChange = { skip = it; dates = arrayListOf(); resetResult() })
        Text("Pomiń weekendy")
    }
    Row(verticalAlignment = Alignment.CenterVertically) {
        TextButton(enabled = !busy, onClick = { monthText = month.minusMonths(1).toString() }) { Text("Poprzedni") }
        Text(month.format(DateTimeFormatter.ofPattern("LLLL yyyy", polish)), modifier = Modifier.weight(1f))
        TextButton(enabled = !busy, onClick = { monthText = month.plusMonths(1).toString() }) { Text("Następny") }
    }
    AccountSection(model.calendar, CalendarQuery(month, skip)) { days ->
        var explanation by remember(month, skip, count) { mutableStateOf("") }
        Text("Dotknij przekreślonej daty, aby sprawdzić powód blokady.",
            style = MaterialTheme.typography.bodySmall)
        DeliveryMonth(month, selected = { it.toString() in dates },
            countForDate = { if (days[it]?.enabled == true) 1 else 0 },
            multiple = true, busy = busy, blocked = { days[it]?.reason }) { date ->
            val day = date.toString()
            val option = days[date] ?: return@DeliveryMonth
            explanation = when {
                day in dates -> { dates = ArrayList(dates - day); resetResult(); "" }
                !option.enabled -> option.reason.orEmpty()
                dates.size >= count -> "Wybrano już $count terminów. Odznacz dzień, aby wskazać inny."
                else -> { dates = ArrayList((dates + day).sorted()); resetResult(); "" }
            }
        }
        if (explanation.isNotEmpty()) Text(explanation, color = MaterialTheme.colorScheme.primary)
    }
    OutlinedButton(enabled = !busy, onClick = { pick(start) { start = it; if (end.orEmpty() < start) end = null } }) { Text("Od: " + dateLabel(LocalDate.parse(start))) }
    TextButton(enabled = !busy, onClick = { pick(end ?: start) { end = it } }) { Text(end?.let { "Do: " + dateLabel(LocalDate.parse(it)) } ?: "Ustaw koniec przedziału") }
    if (end != null) TextButton(enabled = !busy, onClick = { end = null }) { Text("Usuń koniec przedziału") }
    OutlinedButton(enabled = !busy, onClick = { generate() }) { Text(if (end == null) "Dobierz kolejne dni" else "Zastosuj przedział") }
    InfoRow("Wybrane terminy", "${dates.size} z $count")
    if (dates.isNotEmpty()) {
        LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            items(dates, key = { it }) { day -> InputChip(selected = true, enabled = !busy,
                onClick = { dates = ArrayList(dates - day); resetResult() }, label = { Text(dateLabel(LocalDate.parse(day)) + " ×") }) }
        }
        TextButton(enabled = !busy, onClick = { dates = arrayListOf(); resetResult() }) { Text("Wyczyść wybór") }
    }
    Primary("Wybierz adres dostawy", dates.size == count && !busy) { resetResult(); choosingAddress = true }
    if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
    if (error.isNotEmpty()) Text(error)
}
