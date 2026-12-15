package pl.dietaudzika.app.presentation

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import java.math.BigDecimal
import java.time.Duration
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import kotlinx.coroutines.delay
import pl.dietaudzika.app.core.formattedPoints
import pl.dietaudzika.app.core.formattedPrice
import pl.dietaudzika.app.domain.PurchaseQuote

private val pointInput = Regex("[0-9]{1,17}([,.][0-9]{1,2})?")

internal fun pointUnits(input: String): Long? =
    if (input.matches(pointInput)) BigDecimal(input.replace(',', '.')).movePointRight(2).toLongExactOrNull() else null

@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun CheckoutReview(diet: String, kcal: Int, address: String, dates: List<String>,
                            quote: PurchaseQuote, busy: Boolean, error: String, reprice: (Long) -> Unit, edit: () -> Unit, confirm: (String) -> Unit) {
    val used = quote.used
    var input by rememberSaveable { mutableStateOf("0") }
    val units = pointUnits(input)
    val expiry = quote.expiry
    var expired by remember(quote.id) { mutableStateOf(!expiry.toInstant().isAfter(Instant.now())) }
    LaunchedEffect(quote.id) {
        delay(Duration.between(Instant.now(), expiry.toInstant()).toMillis().coerceAtLeast(0) + 1)
        expired = true
    }
    var revision by remember { mutableIntStateOf(0) }
    SectionTitle("Podsumowanie zamówienia")
    Text("$diet · $kcal kcal")
    InfoRow("Cena dzienna", formattedPrice(quote.daily))
    InfoRow("Liczba dostaw", quote.count.toString())
    Text(dates.joinToString(", ") { LocalDate.parse(it).format(DateTimeFormatter.ofPattern("dd.MM.yyyy")) })
    Text(address)
    InfoRow("Dostawa", "Bezpłatna")
    OutlinedButton(enabled = !busy, onClick = edit) { Text("Zmień adres dostawy") }
    InfoRow("Cena przed rabatem", formattedPrice(quote.base))
    InfoRow("Rabat ilościowy", "${quote.quantityPercent}%")
    if (quote.renewalPercent > 0) InfoRow("Rabat za przedłużenie", "${quote.renewalPercent}%")
    val discountLabel = when (quote.appliedDiscount) {
        "RENEWAL" -> "Zastosowano rabat za przedłużenie"
        "QUANTITY" -> "Zastosowano rabat ilościowy"
        else -> "Zastosowany rabat"
    }
    InfoRow("$discountLabel (${quote.appliedPercent}%)", formattedPrice(quote.discount))
    InfoRow("Cena po rabacie", formattedPrice(quote.net))
    SectionTitle("Leśna Skarbonka")
    val model: SettlementViewModel = hiltViewModel()
    AccountSection(model.balance, quote.id, revision) { balance ->
        val priceLimit = quote.pointLimit
        val maximum = if (priceLimit >= 0) minOf(balance, priceLimit) else balance
        InfoRow("Dostępne saldo", formattedPoints(balance))
        val valid = units != null && units <= maximum
        OutlinedTextField(input, { input = it }, singleLine = true, enabled = !busy, isError = !valid,
            supportingText = if (valid) null else { { Text("Podaj liczbę od 0 do ${formattedPoints(maximum)}, z dokładnością do 0,01 pkt.") } },
            label = { Text("Punkty do wykorzystania") }, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal))
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            OutlinedButton(enabled = !busy, onClick = { input = "0" }) { Text("Bez punktów") }
            OutlinedButton(enabled = !busy && priceLimit >= 0, onClick = {
                input = BigDecimal.valueOf(maximum, 2).toPlainString().replace('.', ',')
            }) { Text("Użyj maksimum") }
        }
        if (units != used || expired || error.isNotEmpty()) {
            if (expired) Text("Wycena wygasła.")
            Primary("Przelicz wycenę", valid && !busy) {
                if (units != null) reprice(units)
            }
        } else {
            InfoRow("Wykorzystane punkty", formattedPoints(used))
            val payable = quote.payable
            InfoRow("Łączne oszczędności", formattedPrice(quote.savings))
            InfoRow("Do zapłaty", formattedPrice(payable))
            Text("Przy anulowaniu dostawy z co najmniej trzema pełnymi dniami wyprzedzenia zwrot jej rozliczonej wartości otrzymasz w punktach Leśnej Skarbonki.")
            val until = expiry.atZoneSameInstant(ZoneId.of("Europe/Warsaw"))
            Text("Wycena ważna do " + until.format(DateTimeFormatter.ofPattern("dd.MM.yyyy, HH:mm")) + ".")
            Primary(if (payable == 0L) "Zamawiam za punkty" else "Zamawiam z obowiązkiem zapłaty", valid && !busy) {
                confirm(quote.id)
            }
        }
        OutlinedButton(enabled = !busy, onClick = { revision++ }) { Text("Odśwież saldo") }
    }
    if (error.isNotEmpty()) Text(error)
}

private fun BigDecimal.toLongExactOrNull(): Long? = try { longValueExact() } catch (_: ArithmeticException) { null }
