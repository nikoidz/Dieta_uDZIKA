package pl.dietaudzika.app.presentation

import androidx.compose.animation.animateColorAsState
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.KeyboardArrowLeft
import androidx.compose.material.icons.automirrored.outlined.KeyboardArrowRight
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import java.time.LocalDate
import java.time.YearMonth
import java.time.format.DateTimeFormatter
import pl.dietaudzika.app.core.polish

@Composable
internal fun AccountCalendar(
    refresh: Int, loaded: () -> Unit, browse: () -> Unit, history: () -> Unit,
    open: (String, String) -> Unit
) {
    val model: AccountViewModel = hiltViewModel()
    var revision by remember { mutableIntStateOf(0) }
    var chosen by rememberSaveable { mutableStateOf<String?>(null) }
    Heading("Kalendarz dostaw")
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        TextButton(onClick = history) { Text("Historia zamówień") }
        TextButton(onClick = { revision++ }) { Text("Odśwież") }
    }
    // Zapamiętujemy wybór daty, ale po powrocie z edycji dostawy pobieramy nową listę.
    val visit = remember { java.util.UUID.randomUUID().toString() }
    AccountSection(model.customer, Unit, revision + refresh, loaded, visit) { home ->
        if (home.days.isEmpty()) {
            Text("Nie masz nadchodzących dostaw. Zakończone i anulowane dni znajdziesz w historii.")
            Primary("Wybierz dietę", click = browse)
            return@AccountSection
        }
        val grouped = remember(home) { home.days.groupBy { it.date }.toSortedMap() }
        val months = remember(grouped) { grouped.keys.groupBy { YearMonth.from(it) } }
        val selected = chosen?.let(LocalDate::parse)?.takeIf { it in grouped } ?: grouped.firstKey()
        val month = YearMonth.from(selected)
        val available = months.keys.toList()
        val index = available.indexOf(month)
        fun selectMonth(offset: Int) {
            available.getOrNull(index + offset)?.let { chosen = months.getValue(it).first().toString() }
        }
        Eyebrow("Miesiące z dostawami")
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween) {
            IconButton(onClick = { selectMonth(-1) }, enabled = index > 0) {
                Icon(Icons.AutoMirrored.Outlined.KeyboardArrowLeft, "Poprzedni miesiąc z dostawami")
            }
            Text(month.format(DateTimeFormatter.ofPattern("LLLL yyyy", polish)),
                style = MaterialTheme.typography.titleMedium)
            IconButton(onClick = { selectMonth(1) }, enabled = index < available.lastIndex) {
                Icon(Icons.AutoMirrored.Outlined.KeyboardArrowRight, "Następny miesiąc z dostawami")
            }
        }
        DeliveryMonth(month, selected = { it == selected }, countForDate = { grouped[it]?.size ?: 0 },
            onSelect = { chosen = it.toString() })
        Text("Kolor oznacza dzień z dostawą, a kropka kilka zamówień w tym dniu.",
            style = MaterialTheme.typography.bodySmall)
        SectionTitle(dateLabel(selected))
        grouped.getValue(selected).forEach { day ->
            val number = home.orders.firstOrNull { it.id == day.order }?.number
            Card(onClick = { open(day.order, day.id) }, modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    if (number != null) Eyebrow("Zamówienie " + number)
                    Text(day.diet + " · " + day.kcal + " kcal", style = MaterialTheme.typography.titleMedium)
                    Text("Jadłospis i szczegóły dostawy →", color = MaterialTheme.colorScheme.primary)
                }
            }
        }
    }
}

@Composable
internal fun DeliveryMonth(
    month: YearMonth,
    selected: (LocalDate) -> Boolean,
    countForDate: (LocalDate) -> Int,
    multiple: Boolean = false,
    busy: Boolean = false,
    blocked: (LocalDate) -> String? = { null },
    onSelect: (LocalDate) -> Unit
) {
    val offset = month.atDay(1).dayOfWeek.value - 1
    Column {
        Row(Modifier.fillMaxWidth()) {
            listOf("Pn", "Wt", "Śr", "Cz", "Pt", "So", "Nd").forEach {
                Box(Modifier.weight(1f), contentAlignment = Alignment.Center) {
                    Text(it, style = MaterialTheme.typography.labelMedium)
                }
            }
        }
        repeat((offset + month.lengthOfMonth() + 6) / 7) { week ->
            Row(Modifier.fillMaxWidth()) {
                repeat(7) { column ->
                    val number = week * 7 + column - offset + 1
                    if (number !in 1..month.lengthOfMonth()) Spacer(Modifier.weight(1f))
                    else {
                        val date = month.atDay(number)
                        val count = countForDate(date)
                        val chosen = selected(date)
                        val reason = blocked(date)
                        val colors = MaterialTheme.colorScheme
                        val background by animateColorAsState(when {
                            chosen -> colors.primary
                            count > 0 && !multiple -> colors.primaryContainer
                            else -> colors.surface
                        }, label = "Wybrany dzień")
                        val foreground = when {
                            chosen -> colors.onPrimary
                            count > 0 && !multiple -> colors.onPrimaryContainer
                            count > 0 -> colors.primary
                            else -> colors.onSurfaceVariant
                        }
                        val cell = Modifier.weight(1f).heightIn(min = 48.dp).padding(1.dp)
                            .clip(RoundedCornerShape(12.dp)).background(background)
                        val action = if (count > 0 || reason != null) Modifier.selectable(
                            selected = chosen, role = if (multiple) Role.Checkbox else Role.RadioButton, enabled = !busy,
                            onClick = { onSelect(date) }
                        ).semantics { contentDescription = dateLabel(date) + when {
                                reason != null -> ", niedostępny. $reason"
                                multiple -> ", dostępny"
                                else -> ", dostawy: " + count
                            } }
                        else Modifier.clearAndSetSemantics {}
                        Box(cell.then(action), contentAlignment = Alignment.Center) {
                            Text(number.toString(), color = foreground, modifier = Modifier.clearAndSetSemantics {},
                                textDecoration = if (reason != null && !chosen) androidx.compose.ui.text.style.TextDecoration.LineThrough else null)
                            if (count > 1) Box(Modifier.align(Alignment.BottomCenter).padding(bottom = 4.dp)
                                .size(5.dp).background(foreground, RoundedCornerShape(50)))
                        }
                    }
                }
            }
        }
    }
}
