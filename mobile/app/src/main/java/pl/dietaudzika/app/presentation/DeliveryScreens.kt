package pl.dietaudzika.app.presentation

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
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
import androidx.compose.ui.unit.*
import java.math.BigDecimal
import java.time.LocalDate
import java.time.YearMonth
import java.time.format.DateTimeFormatter
import pl.dietaudzika.app.core.money
import pl.dietaudzika.app.core.polish
import pl.dietaudzika.app.demo.DeliveryStatus
import pl.dietaudzika.app.demo.DemoCatalog
import pl.dietaudzika.app.demo.DemoOrder
import pl.dietaudzika.app.demo.Diet
import pl.dietaudzika.app.demo.deliveryMenus
import pl.dietaudzika.app.demo.points

private val monthFormat = DateTimeFormatter.ofPattern("LLLL yyyy", polish)

@Composable internal fun DeliveryCalendar(order: DemoOrder, today: LocalDate, date: LocalDate, select: (LocalDate) -> Unit, open: () -> Unit) {
    val month = YearMonth.from(date)
    Eyebrow("Zamówienie demonstracyjne")
    Heading(order.diet.name)
    Text("2000 kcal  ·  31 dostaw  ·  Rabat 15%")
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        IconButton(enabled = month > YearMonth.from(order.first), onClick = {
            select(month.minusMonths(1).atEndOfMonth())
        }) { Icon(Icons.Outlined.ChevronLeft, "Poprzedni miesiąc") }
        Text(month.format(monthFormat).replaceFirstChar { it.uppercase(polish) }, Modifier.weight(1f).wrapContentWidth(), fontWeight = FontWeight.Bold)
        IconButton(enabled = month < YearMonth.from(order.dates.last()), onClick = {
            select(month.plusMonths(1).atDay(1))
        }) { Icon(Icons.Outlined.ChevronRight, "Następny miesiąc") }
    }
    Column {
        Row {
            listOf("Pn","Wt","Śr","Cz","Pt","Sb","Nd").forEach {
                Box(Modifier.weight(1f), contentAlignment = Alignment.Center) { Text(it, style = MaterialTheme.typography.labelMedium) }
            }
        }
        val offset = month.atDay(1).dayOfWeek.value - 1
        repeat((offset + month.lengthOfMonth() + 6) / 7) { week ->
            Row {
                repeat(7) { weekday ->
                    val number = week * 7 + weekday + 1 - offset
                    if (number !in 1..month.lengthOfMonth()) Spacer(Modifier.weight(1f))
                    else {
                        val day = month.atDay(number)
                        val status = if (day in order.dates) order.status(day, today) else null
                        val active = day == date
                        val colors = MaterialTheme.colorScheme
                        val symbol = when (status) {
                            DeliveryStatus.CANCELLED -> "×"
                            DeliveryStatus.LOCKED -> "◆"
                            DeliveryStatus.COMPLETED -> "✓"
                            DeliveryStatus.PLANNED -> "•"
                            null -> ""
                        }
                        Column(Modifier.weight(1f).heightIn(min = 50.dp).padding(1.dp).clip(RoundedCornerShape(10.dp))
                            .background(if (active) colors.primary else if (status != null) colors.surfaceVariant else Color.Transparent)
                            .clickable(enabled = status != null) { select(day) }
                            .clearAndSetSemantics {
                                contentDescription = dateLabel(day) + ", " + (status?.label ?: "Bez dostawy") + if (day == today) ", dzisiaj" else ""
                                selected = active
                                if (status != null) onClick { select(day); true } else disabled()
                            }, horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center) {
                            val fg = if (active) colors.onPrimary else if (status == null) colors.onSurfaceVariant else colors.onSurface
                            Text(number.toString(), color = fg, fontWeight = if (day == today) FontWeight.Black else FontWeight.Normal)
                            Text(symbol, color = fg, style = MaterialTheme.typography.labelSmall, lineHeight = 12.sp)
                        }
                    }
                }
            }
        }
    }
    Text("• Zaplanowana     ◆ W realizacji     ✓ Zakończona     × Anulowana", style = MaterialTheme.typography.bodySmall)
    SectionTitle(dateLabel(date))
    InfoRow("Dieta w tym dniu", order.dietOn(date).name)
    InfoRow("Status dostawy", order.status(date, today).label)
    Primary("Zobacz jadłospis", click = open)
}

private val categories = listOf("Śniadanie", "II śniadanie", "Obiad", "Podwieczorek", "Kolacja")

private fun price(hundredths: Int) = money(BigDecimal.valueOf(hundredths.toLong(), 2))

@Composable internal fun DemoDeliveryDetail(order: DemoOrder, date: LocalDate, today: LocalDate, busy: Boolean, update: (String?) -> Unit, wallet: () -> Unit) {
    var confirm by rememberSaveable(date.toEpochDay()) { mutableStateOf(false) }
    var choosing by rememberSaveable(date.toEpochDay()) { mutableStateOf(false) }
    val diet = order.dietOn(date)
    val paid = order.settledPrice(date)
    val meals = deliveryMenus.getValue(diet.id)
    val status = order.status(date, today)
    Eyebrow("Dostawa demonstracyjna")
    Heading(dateLabel(date))
    SectionTitle(diet.name)
    InfoRow("Status", status.label)
    InfoRow("Adres przykładowy", "ul. Leśna 12, Warszawa")
    InfoRow("Kwota po rabacie", price(paid))
    when (status) {
        DeliveryStatus.PLANNED -> {
            if (order.cheaperDiets(date).isNotEmpty()) Primary("Zmień dietę", enabled = !busy) { choosing = true }
            OutlinedButton(onClick = { confirm = true }, enabled = !busy, modifier = Modifier.fillMaxWidth()) { Text("Anuluj dostawę") }
        }
        DeliveryStatus.CANCELLED -> {
            Text("Zwrot za anulowanie: " + points(paid))
        }
        DeliveryStatus.LOCKED -> Text("Minął termin anulowania. Zmiany wymagają trzech pełnych dni wyprzedzenia.")
        DeliveryStatus.COMPLETED -> Text("Termin tej dostawy już minął.")
    }
    val changes = order.refunds.filter { it.delivery == date && !it.isCancellation }
    if (changes.isNotEmpty()) InfoRow("Zwrot za zmiany diety", points(changes.sumOf { it.hundredths }))
    if (status == DeliveryStatus.CANCELLED || changes.isNotEmpty()) TextButton(onClick = wallet) { Text("Przejdź do punktów") }
    SectionTitle("Jadłospis dnia")
    Text("5 posiłków  ·  ${meals.sumOf { it.kcal }} kcal  ·  Menu przykładowe")
    meals.forEachIndexed { i, meal ->
        var expanded by rememberSaveable(date.toEpochDay(), diet.id, i) { mutableStateOf(false) }
        Surface(onClick = { expanded = !expanded }, color = MaterialTheme.colorScheme.surfaceVariant, shape = RoundedCornerShape(14.dp)) {
            Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(categories[i] + "  ·  " + meal.kcal + " kcal", style = MaterialTheme.typography.labelMedium)
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(diet.meals[i], Modifier.weight(1f), fontWeight = FontWeight.Medium)
                    Icon(if (expanded) Icons.Outlined.ExpandLess else Icons.Outlined.ExpandMore, if (expanded) "Zwiń szczegóły" else "Rozwiń szczegóły")
                }
                if (expanded) {
                    Text("Porcja ${meal.grams} g  ·  Białko ${meal.protein} g  ·  Tłuszcz ${meal.fat} g  ·  Węglowodany ${meal.carbs} g")
                    Text("Składniki: " + meal.ingredients)
                    Text("Alergeny: " + meal.allergens)
                }
            }
        }
    }
    if (confirm && status == DeliveryStatus.PLANNED) AlertDialog(onDismissRequest = { confirm = false },
        title = { Text("Anulować tę dostawę?") },
        text = { Text("Dostawa na " + dateLabel(date) + " zostanie anulowana. Do portfela wróci " + points(paid) + " za ten dzień po rabacie.") },
        confirmButton = { TextButton(enabled = !busy, onClick = { confirm = false; update(null) }) { Text("Potwierdź anulowanie") } },
        dismissButton = { TextButton(onClick = { confirm = false }) { Text("Zachowaj dostawę") } })
    if (choosing && status == DeliveryStatus.PLANNED && order.cheaperDiets(date).isNotEmpty()) {
        DietChangeDialog(order, date, busy, { choosing = false }) { target ->
            choosing = false
            update(target.id)
        }
    }
}

@Composable private fun DietChangeDialog(order: DemoOrder, date: LocalDate, busy: Boolean, dismiss: () -> Unit, apply: (Diet) -> Unit) {
    val options = order.cheaperDiets(date)
    var targetId by rememberSaveable(date.toEpochDay()) { mutableStateOf(options.first().id) }
    val target = options.firstOrNull { it.id == targetId } ?: options.first()
    var expanded by remember { mutableStateOf(false) }
    val cost = order.changePrice(target)
    AlertDialog(onDismissRequest = dismiss, title = { Text("Zmień dietę na jeden dzień") }, text = {
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(dateLabel(date) + "  ·  2000 kcal")
            Text("Obecnie: " + order.dietOn(date).name + " · " + price(order.settledPrice(date)))
            Box {
                OutlinedButton(onClick = { expanded = true }) { Text(target.name); Icon(Icons.Outlined.ExpandMore, "Wybierz tańszą dietę") }
                DropdownMenu(expanded, { expanded = false }) {
                    options.forEach { choice -> DropdownMenuItem(text = { Text(choice.name + " · " + price(order.changePrice(choice))) }, onClick = {
                        targetId = choice.id
                        expanded = false
                    }) }
                }
            }
            Text("Cena po zmianie: " + price(cost))
            Text("Zwrot do portfela: " + points(order.settledPrice(date) - cost), fontWeight = FontWeight.Bold)
        }
    }, confirmButton = { TextButton(enabled = !busy, onClick = { apply(target) }) { Text("Potwierdź zmianę") } },
        dismissButton = { TextButton(onClick = dismiss) { Text("Zachowaj dietę") } })
}

@Composable internal fun RefundWallet(order: DemoOrder, today: LocalDate, calendar: () -> Unit) {
    Heading("Leśna skarbonka")
    val available = order.balance(today)
    Surface(color = MaterialTheme.colorScheme.primaryContainer, shape = RoundedCornerShape(18.dp)) {
        Column(Modifier.fillMaxWidth().padding(18.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
            Text("Dostępne punkty"); SectionTitle(points(available))
            Text("Równowartość: " + money(BigDecimal.valueOf(available.toLong(), 2)))
        }
    }
    SectionTitle("Historia zwrotów")
    if (order.refunds.isEmpty()) Text("Tutaj pojawią się zwroty za zmianę diety lub anulowanie dostawy.")
    order.refunds.asReversed().forEach { refund ->
        val reason = refund.newDietId?.let { id -> "Zmiana na " + DemoCatalog.diets.first { it.id == id }.name } ?: "Anulowana dostawa"
        Text(reason + " • " + dateLabel(refund.delivery), fontWeight = FontWeight.Medium)
        InfoRow("Przyznano " + dateLabel(refund.issued), "+" + points(refund.hundredths))
        Text((if (today < refund.expires) "Wygasa " else "Wygasło ") + dateLabel(refund.expires), style = MaterialTheme.typography.bodySmall)
    }
    OutlinedButton(onClick = calendar) { Text("Wróć do dostaw") }
}
