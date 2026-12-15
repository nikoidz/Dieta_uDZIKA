package pl.dietaudzika.app.presentation

import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import pl.dietaudzika.app.R
import pl.dietaudzika.app.core.formattedPoints
import pl.dietaudzika.app.core.formattedPrice
import pl.dietaudzika.app.data.AccountSession
import pl.dietaudzika.app.data.CheckoutRecord
import pl.dietaudzika.app.domain.*

private enum class WalletView(val label: String) {
    LOTS("Partie"), EXPIRING("Wygasające"), HISTORY("Historia")
}

@Composable
@OptIn(ExperimentalLayoutApi::class)
internal fun AccountWallet(session: AccountSession, owner: String, catalog: () -> Unit) {
    val context = LocalContext.current
    val history: HistoryViewModel = hiltViewModel()
    val model: AccountViewModel = hiltViewModel()
    var revision by rememberSaveable { mutableIntStateOf(0) }
    var view by rememberSaveable(owner) { mutableStateOf(WalletView.LOTS) }
    var withinDays by rememberSaveable(owner) { mutableIntStateOf(30) }
    var checkoutError by remember { mutableStateOf("") }

    Heading("Leśna skarbonka")
    AccountSection(model.wallet, Unit, revision) { summary ->
        val available = summary.available
        Surface(shape = RoundedCornerShape(18.dp), color = MaterialTheme.colorScheme.primaryContainer) {
            Row(Modifier.fillMaxWidth().padding(16.dp), verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Column(Modifier.weight(1f)) {
                    Text("Dostępne punkty")
                    SectionTitle(formattedPoints(available))
                    Text("Równowartość " + formattedPrice(summary.availableValue))
                }
                Image(painterResource(R.drawable.wallet_boar), "Dzik z żołędziami",
                    Modifier.width(108.dp).aspectRatio(1.44f))
            }
        }
        InfoRow("Zarezerwowane", formattedPoints(summary.reserved))
        InfoRow("Wygasną w ciągu 30 dni", formattedPoints(summary.expiring))
        if (summary.nextExpiry != null) InfoRow("Najbliższe wygaśnięcie", dayDate(summary.nextExpiry))
        else Text("Brak punktów z nadchodzącym terminem wygaśnięcia.")
        Primary("Przejdź do katalogu diet") {
            checkoutError = CheckoutRecord(context, session.origin, owner).prepareNewOrder().orEmpty()
            if (checkoutError.isEmpty()) catalog()
        }
        if (checkoutError.isNotEmpty()) Text(checkoutError)
    }
    TextButton(onClick = { revision++ }) { Text("Odśwież skarbonkę") }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        WalletView.entries.forEach { option ->
            FilterChip(selected = view == option, onClick = { view = option }, label = { Text(option.label) })
        }
    }
    key(owner, revision, view) {
        when (view) {
            WalletView.LOTS -> {
                SectionTitle("Aktywne partie punktów")
                HistoryEntries(history.lots, null, "Nie masz aktywnych partii punktów.") { WalletLot(it) }
            }
            WalletView.EXPIRING -> {
                SectionTitle("Punkty z bliskim terminem wygaśnięcia")
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf(7, 30).forEach { days ->
                        FilterChip(selected = withinDays == days, onClick = { withinDays = days }, label = { Text("$days dni") })
                    }
                }
                HistoryEntries(history.lots, withinDays,
                    "W tym okresie żadna partia punktów nie wygasa.") { WalletLot(it) }
            }
            WalletView.HISTORY -> {
                SectionTitle("Historia operacji")
                HistoryEntries(history.operations, Unit, "Nie masz jeszcze operacji punktowych.") { WalletEntry(it) }
            }
        }
    }
}

@Composable
private fun WalletLot(lot: PointLot) {
    SectionTitle("Wygasa " + dayDate(lot.expires))
    InfoRow("Przyznano " + timeLabel(lot.granted), formattedPoints(lot.initial))
    InfoRow("Pozostało w partii", formattedPoints(lot.balance))
    InfoRow("W tym zarezerwowane", formattedPoints(lot.reserved))
    WalletSource(lot.source)
    HorizontalDivider()
}

@Composable
private fun WalletEntry(entry: PointOperation) {
    val label = when (entry.type) {
        "GRANT" -> "Przyznanie punktów"
        "SPEND" -> "Wykorzystanie punktów"
        "RESTORE" -> "Przywrócenie punktów"
        "EXPIRE" -> "Wygaśnięcie punktów"
        else -> "Operacja punktowa"
    }
    val delta = entry.delta
    InfoRow(label, (if (delta > 0) "+" else "") + formattedPoints(delta))
    Text(timeLabel(entry.occurred))
    InfoRow("Data wygaśnięcia partii", dayDate(entry.expires))
    WalletSource(entry.source)
    HorizontalDivider()
}

@Composable
private fun WalletSource(source: PointSource) {
    source.number?.let { Text("Zamówienie $it") }
    source.change?.let { kind ->
        Text(if (kind == "CANCEL_DAYS") "Anulowanie wybranych dostaw" else changeLabel(kind))
    }
}
