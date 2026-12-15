package pl.dietaudzika.app.presentation

import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.*
import java.time.Instant
import java.time.LocalDate
import java.time.YearMonth
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.time.format.TextStyle
import pl.dietaudzika.app.core.money
import pl.dietaudzika.app.core.polish
import pl.dietaudzika.app.demo.DemoCatalog
import pl.dietaudzika.app.demo.Draft
import pl.dietaudzika.app.navigation.Page

fun dateLabel(date: LocalDate): String = date.format(DateTimeFormatter.ofPattern("EEE, d MMM yyyy", polish))

@OptIn(ExperimentalLayoutApi::class)
@Composable fun <T> Choices(items: List<T>, selected: T, label: (T) -> String = { it.toString() }, choose: (T) -> Unit) {
    FlowRow(horizontalArrangement = Arrangement.spacedBy(7.dp)) {
        items.forEach { item -> FilterChip(selected = item == selected, onClick = { choose(item) }, label = { Text(label(item)) }) }
    }
}

@Composable fun Options(draft: Draft, next: () -> Unit) {
    Eyebrow("1 z 4  ·  Konfiguracja"); Heading(draft.diet.name)
    SectionTitle("Kaloryczność")
    Choices(DemoCatalog.calories, draft.kcal, { "$it kcal" }) { draft.kcal = it }
    if (draft.kcal == 1000) Text("1000 kcal to bardzo niska kaloryczność. Skonsultuj wybór ze specjalistą.")
    SectionTitle("Liczba dni dostawy")
    var count by rememberSaveable { mutableStateOf(draft.days.toString()) }
    val value = count.toIntOrNull()
    val valid = value != null && value in 1..365
    Choices(listOf(5, 10, 20, 31), value ?: 0, { "$it dni" }) { count = it.toString(); draft.changeDays(it) }
    OutlinedTextField(count, { raw ->
        if (raw.length <= 3 && raw.all(Char::isDigit)) {
            count = raw
            raw.toIntOrNull()?.takeIf { it in 1..365 }?.let(draft::changeDays)
        }
    }, Modifier.fillMaxWidth(), label = { Text("Liczba dostaw (1–365)") }, singleLine = true, isError = !valid,
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number))
    if (valid) {
        InfoRow("Cena dzienna", money(draft.quote.daily))
        InfoRow("Rabat ilościowy", "${draft.quote.percent}%")
        val threshold = listOf(11 to 5, 21 to 10, 31 to 15).firstOrNull { it.first > draft.days }
        Text(threshold?.let { "Jeszcze ${it.first - draft.days} dni do rabatu ${it.second}%." } ?: "Korzystasz z najwyższego rabatu ilościowego.")
    }
    Primary("Wybierz terminy", valid, next)
}

@Composable fun Dates(draft: Draft, today: LocalDate, next: () -> Unit) {
    val first = today.plusDays(4)
    var monthIndex by rememberSaveable { mutableLongStateOf((draft.dates.firstOrNull() ?: first).withDayOfMonth(1).toEpochDay()) }
    val month = YearMonth.from(LocalDate.ofEpochDay(monthIndex))
    val startMonth = YearMonth.from(first)
    val lastDate = today.plusYears(2)
    var start by rememberSaveable { mutableStateOf((draft.dates.firstOrNull() ?: first).toString()) }
    var end by rememberSaveable { mutableStateOf<String?>(null) }
    var picker by rememberSaveable { mutableStateOf("") }
    var weekendNotice by rememberSaveable { mutableStateOf("") }
    val startDate = LocalDate.parse(start)
    val automatic = if (startDate in first..lastDate)
        DemoCatalog.dates(startDate, today, draft.days, draft.skipWeekends) else emptyList()
    val autoOK = automatic.isNotEmpty() && automatic.last() <= lastDate
    val endDate = end?.let(LocalDate::parse)
    val range = remember(startDate, endDate, today, draft.skipWeekends) {
        if (endDate == null) emptyList() else generateSequence(startDate) { it.plusDays(1) }
            .takeWhile { it <= endDate }.filter { DemoCatalog.available(it, today, draft.skipWeekends) }.toList()
    }
    Eyebrow("2 z 4  ·  Terminy"); Heading("Kalendarz dostaw")
    Text("Pierwszy możliwy termin: ${dateLabel(first)}. Wybierz ${draft.days} dni.")
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text("Pomiń weekendy", Modifier.weight(1f))
        Switch(draft.skipWeekends, {
            val before = draft.dates.size
            draft.skipWeekends = it
            draft.dates = draft.dates.filter { date -> DemoCatalog.available(date, today, it) }
            val removed = before - draft.dates.size
            weekendNotice = if (removed > 0) "Usunięte terminy weekendowe: $removed." else ""
        }, modifier = Modifier.semantics { contentDescription = "Pomiń weekendy" })
    }
    if (weekendNotice.isNotEmpty()) Text(weekendNotice, Modifier.semantics { liveRegion = LiveRegionMode.Polite })
    Row(verticalAlignment = Alignment.CenterVertically) {
        IconButton(onClick = { monthIndex = month.minusMonths(1).atDay(1).toEpochDay() }, enabled = month > startMonth) { Icon(Icons.Outlined.ChevronLeft, "Poprzedni miesiąc") }
        Text(month.month.getDisplayName(TextStyle.FULL_STANDALONE, polish).replaceFirstChar(Char::uppercase) + " " + month.year, Modifier.weight(1f).wrapContentWidth(), fontWeight = FontWeight.Bold)
        IconButton(onClick = { monthIndex = month.plusMonths(1).atDay(1).toEpochDay() }, enabled = month < YearMonth.from(lastDate)) { Icon(Icons.Outlined.ChevronRight, "Następny miesiąc") }
    }
    Column {
        Row { listOf("Pn","Wt","Śr","Cz","Pt","Sb","Nd").forEach { Box(Modifier.weight(1f), contentAlignment = Alignment.Center) { Text(it, style = MaterialTheme.typography.labelMedium) } } }
        val offset = month.atDay(1).dayOfWeek.value - 1
        val weeks = (offset + month.lengthOfMonth() + 6) / 7
        repeat(weeks) { week ->
            Row {
                repeat(7) { weekday ->
                    val day = week * 7 + weekday - offset + 1
                    if (day !in 1..month.lengthOfMonth()) Spacer(Modifier.weight(1f)) else {
                        val date = month.atDay(day)
                        val isSelected = date in draft.dates
                        val enabled = date <= lastDate && DemoCatalog.available(date, today, draft.skipWeekends) && (isSelected || draft.dates.size < draft.days)
                        Box(Modifier.weight(1f).height(46.dp).padding(1.dp).clip(CircleShape)
                            .background(if (isSelected) MaterialTheme.colorScheme.primary else Color.Transparent)
                            .clickable(enabled = enabled) {
                                draft.dates = if (isSelected) draft.dates - date else (draft.dates + date).sorted()
                            }.semantics { selected = isSelected; contentDescription = dateLabel(date) }, contentAlignment = Alignment.Center) {
                            Text(day.toString(), color = when {
                                isSelected -> MaterialTheme.colorScheme.onPrimary
                                enabled -> MaterialTheme.colorScheme.onSurface
                                else -> MaterialTheme.colorScheme.onSurface.copy(alpha = .36f)
                            })
                        }
                    }
                }
            }
        }
    }
    InfoRow("Wybrane terminy", "${draft.dates.size} z ${draft.days}")
    Primary("Przejdź do adresu", draft.dates.size == draft.days, next)
    SectionTitle("Wybór automatyczny")
    TextButton(onClick = { picker = "start" }) { Text("Od: " + dateLabel(startDate)) }
    if (!autoOK) Text("Podaj datę od ${first} tak, aby dostawy zmieściły się w ciągu dwóch lat.")
    OutlinedButton(onClick = { draft.dates = automatic; monthIndex = automatic.first().withDayOfMonth(1).toEpochDay() }, enabled = autoOK, modifier = Modifier.fillMaxWidth()) {
        Text("Wybierz kolejne dni automatycznie")
    }
    TextButton(onClick = { picker = "end" }) { Text(endDate?.let { "Do: " + dateLabel(it) } ?: "Wybierz koniec przedziału") }
    if (endDate != null) {
        Text("Dostępne dni w przedziale: ${range.size}. Potrzebne: ${draft.days}.")
        OutlinedButton(onClick = {
            draft.dates = range
            monthIndex = range.first().withDayOfMonth(1).toEpochDay()
        }, enabled = range.size == draft.days) { Text("Zastosuj przedział") }
    }
    if (picker.isNotEmpty()) {
        val isStart = picker == "start"
        DeliveryDatePicker(if (isStart) startDate else endDate ?: startDate,
            if (isStart) first else maxOf(first, startDate), lastDate, { picker = "" }) { selected ->
            if (isStart) {
                start = selected.toString()
                if (endDate != null && endDate < selected) end = null
            } else end = selected.toString()
            picker = ""
        }
    }
    if (draft.dates.isNotEmpty()) TextButton(onClick = { draft.dates = emptyList() }) { Text("Wyczyść wybór") }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable private fun DeliveryDatePicker(initial: LocalDate, min: LocalDate, max: LocalDate, dismiss: () -> Unit, select: (LocalDate) -> Unit) {
    fun asMillis(date: LocalDate) = date.atStartOfDay(ZoneOffset.UTC).toInstant().toEpochMilli()
    val state = rememberDatePickerState(initialSelectedDateMillis = asMillis(initial.coerceIn(min, max)),
        yearRange = min.year..max.year, selectableDates = object : SelectableDates {
            override fun isSelectableDate(utcTimeMillis: Long) = utcTimeMillis in asMillis(min)..asMillis(max)
        })
    DatePickerDialog(onDismissRequest = dismiss, confirmButton = {
        TextButton(enabled = state.selectedDateMillis != null, onClick = {
            state.selectedDateMillis?.let { select(Instant.ofEpochMilli(it).atZone(ZoneOffset.UTC).toLocalDate()) }
        }) { Text("Wybierz") }
    }, dismissButton = { TextButton(onClick = dismiss) { Text("Anuluj") } }) { DatePicker(state) }
}

@Composable fun Address(draft: Draft, next: () -> Unit) {
    Eyebrow("3 z 4  ·  Dostawa"); Heading("Adres dostawy")
    Text("Wpisz przykładowy adres. W tej wersji sprawdzamy format formularza. Dostępność dostawy wymaga połączenia z usługą adresową.")
    Field("Nazwa adresu", draft.label) { draft.label = it }
    Field("Miejscowość", draft.city) { draft.city = it }
    Field("Kod pocztowy (00-000)", draft.postal) { draft.postal = it.take(6) }
    Field("Ulica (jeśli występuje)", draft.street) { draft.street = it }
    Field("Numer budynku", draft.house) { draft.house = it }
    Field("Numer mieszkania (opcjonalnie)", draft.flat) { draft.flat = it }
    Field("Wskazówki dla dostawcy (opcjonalnie)", draft.notes) { draft.notes = it }
    Primary("Pokaż podsumowanie", draft.addressValid, next)
}

@Composable private fun Field(label: String, value: String, change: (String) -> Unit) {
    OutlinedTextField(value, change, Modifier.fillMaxWidth(), label = { Text(label) }, singleLine = true)
}

@Composable fun Summary(draft: Draft, today: LocalDate, edit: (Page) -> Unit, save: () -> Unit) {
    val quote = draft.quote
    Eyebrow("4 z 4  ·  Podsumowanie"); Heading("Twoja dieta")
    SectionTitle(draft.diet.name)
    InfoRow("Wariant", "${draft.kcal} kcal"); InfoRow("Dostawy", "${draft.days} dni × ${money(quote.daily)}")
    TextButton(onClick = { edit(Page.OPTIONS) }) { Text("Zmień wariant lub liczbę dni") }
    SectionTitle("Terminy i adres")
    var expanded by rememberSaveable { mutableStateOf(false) }
    if (draft.dates.isNotEmpty()) Text("${dateLabel(draft.dates.first())} – ${dateLabel(draft.dates.last())}")
    TextButton(onClick = { expanded = !expanded }) { Text(if (expanded) "Ukryj listę terminów" else "Pokaż wszystkie terminy") }
    if (expanded) Text(draft.dates.joinToString("  ·  ") { dateLabel(it) })
    TextButton(onClick = { edit(Page.DATES) }) { Text("Zmień terminy") }
    Text(draft.label + " • " + draft.address)
    if (draft.notes.isNotBlank()) Text(draft.notes)
    TextButton(onClick = { edit(Page.ADDRESS) }) { Text("Zmień adres") }
    SectionTitle("Wycena demonstracyjna")
    InfoRow("Przed rabatem", money(quote.subtotal))
    InfoRow("Rabat ${quote.percent}%", "−" + money(quote.saving))
    InfoRow("Dostawa", "W cenie")
    Surface(color = MaterialTheme.colorScheme.primaryContainer, shape = RoundedCornerShape(14.dp)) {
        Column(Modifier.fillMaxWidth().padding(16.dp)) { Text("Razem"); SectionTitle(money(quote.total)) }
    }
    Text("Zapisz szkic z adresem na tym urządzeniu. Możesz go usunąć w profilu.")
    val ready = draft.addressValid && draft.days == draft.dates.size && draft.dates.all { DemoCatalog.available(it, today, draft.skipWeekends) }
    if (!ready) Text("Uzupełnij terminy lub adres, aby zapisać konfigurację.")
    Primary("Zapisz konfigurację", ready, save)
}
