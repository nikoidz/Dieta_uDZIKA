package pl.dietaudzika.app.presentation

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import pl.dietaudzika.app.R
import pl.dietaudzika.app.core.formattedPoints
import pl.dietaudzika.app.data.AccountSession
import pl.dietaudzika.app.data.CheckoutRecord
import pl.dietaudzika.app.domain.AccountProfile
import pl.dietaudzika.app.domain.CustomerHome

@Composable
internal fun LoadingPlaceholder() {
    Column(Modifier.fillMaxWidth().semantics { contentDescription = "Ładowanie danych" },
        verticalArrangement = Arrangement.spacedBy(10.dp)) {
        LinearProgressIndicator(Modifier.fillMaxWidth())
        listOf(.55f, .9f, .72f).forEach { width ->
            Spacer(Modifier.fillMaxWidth(width).height(16.dp)
                .background(MaterialTheme.colorScheme.surfaceVariant, RoundedCornerShape(8.dp)))
        }
    }
}

@Composable
internal fun AccountHome(session: AccountSession, profile: () -> Unit, history: () -> Unit, renewal: () -> Unit,
                         onAccount: (AccountProfile) -> Unit, wallet: () -> Unit, adminOrders: () -> Unit, adminCustomers: () -> Unit, deliveries: () -> Unit, payments: () -> Unit, kitchen: () -> Unit, production: () -> Unit,
                         openDay: (String, String) -> Unit, cancelDays: (String, String) -> Unit, modifyDays: (String, String) -> Unit,
                         catalog: (String?, String?, Boolean) -> Unit) {
    val model: AccountViewModel = hiltViewModel()
    var revision by rememberSaveable { mutableIntStateOf(0) }
    AccountSection(model.profile, Unit, revision) { account ->
        LaunchedEffect(account.id, account.verified, account.admin) {
            onAccount(account)
        }
        Heading("Witaj, ${account.firstName}!")
        if (account.verified && !account.admin) OutlinedButton(onClick = history) { Text("Historia zamówień") }
        if (account.verified && !account.admin && CheckoutRecord(LocalContext.current, session.origin, account.id).read() != null) {
            OutlinedButton(onClick = { catalog(null, null, true) }) { Text("Otwórz potwierdzenie zamówienia") }
        }
        when {
            !account.verified -> {
                Text("Potwierdź adres ${account.email}, aby otworzyć panel konta.")
                val activation by model.activation.collectAsStateWithLifecycle()
                OutlinedButton(enabled = !activation.busy, onClick = { model.resend(account) }) {
                    Text(if (activation.busy) "Wysyłanie…" else "Wyślij nowy link aktywacyjny")
                }
                if (activation.message.isNotEmpty()) Text(activation.message)
                Primary("Przeglądaj katalog") { catalog(null, null, false) }
                OutlinedButton(onClick = profile) { Text("Przejdź do profilu") }
            }
            account.admin -> {
                SectionTitle("Centrum dowodzenia dzika")
                OutlinedButton(onClick = adminCustomers) { Text("Klienci") }
                OutlinedButton(onClick = adminOrders) { Text("Zamówienia klientów") }
                OutlinedButton(onClick = payments) { Text("Płatności i dopłaty") }
                OutlinedButton(onClick = deliveries) { Text("Dostawy na dzień") }
                OutlinedButton(onClick = production) { Text("Raport produkcyjny") }
                OutlinedButton(onClick = kitchen) { Text("Zapotrzebowanie kuchni") }
                AccountSection(model.admin, Unit) { totals ->
                    AdminStatistics(model, totals)
                }
            }
            else -> AccountSection(model.customer, Unit) { data ->
                val context = LocalContext.current
                var offerError by remember { mutableStateOf("") }
                fun openDiet(diet: String?, offer: String?) {
                    offerError = if (offer == null) "" else CheckoutRecord(context, session.origin, account.id).prepareNewOrder().orEmpty()
                    if (offerError.isEmpty()) catalog(diet, offer, true)
                }
                if (offerError.isNotEmpty()) Text(offerError)
                if (data.tiers.isNotEmpty()) {
                    Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer)) {
                        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            SectionTitle("Im dłużej z dzikiem, tym taniej!")
                            data.tiers.forEach { tier ->
                                Text(if (tier.through == null) "${tier.percent}% od ${tier.from} dni"
                                     else "${tier.percent}% przy zamówieniu na ${tier.from}–${tier.through} dni")
                            }
                        }
                    }
                }
                PendingOrders(session, account.id) { catalog(null, null, true) }
                if (data.orders.isEmpty()) {
                    Image(painterResource(R.drawable.dzik), null, Modifier.size(80.dp))
                    Text("Nie masz obecnie aktywnej diety. Wybierz posiłki na najbliższe dni.")
                    Primary("Wybierz swoją dietę") { catalog(null, null, true) }
                    SectionTitle("Katalog diet")
                    AccountSection(model.diets, Unit) { diets ->
                        if (diets.isEmpty()) Text("Brak dostępnych diet.")
                        diets.forEach { diet -> CatalogCard(diet) { catalog(diet.id, null, true) } }
                    }
                } else {
                    DeliveryPanel(model, data, openDay, cancelDays, modifyDays, ::openDiet)
                }
                InfoRow("Dostępne punkty", formattedPoints(data.balance))
                OutlinedButton(onClick = wallet) { Text("Otwórz Leśną skarbonkę") }
                SectionTitle("Promocje")
                OutlinedButton(onClick = renewal) { Text("Otwórz ofertę z e-maila") }
                if (data.offers.isEmpty()) Text("Brak aktywnych promocji na Twoim koncie.")
                data.offers.forEach { offer ->
                    Text("Przedłużenie z rabatem ${offer.percent}% · ważne do ${dateLabel(offer.until)}")
                    if (offer.reserved) Text("Rabat zarezerwowany w zamówieniu.")
                    else OutlinedButton(onClick = { openDiet(data.days.find { it.order == offer.order }?.dietId, offer.id) }) {
                        Text("Wybierz dietę z rabatem")
                    }
                }
            }
        }
        TextButton(onClick = { revision++ }) { Text("Odśwież dane") }
    }
}

@Composable
private fun DeliveryPanel(model: AccountViewModel, data: CustomerHome, openDay: (String, String) -> Unit,
                          cancelDays: (String, String) -> Unit, modifyDays: (String, String) -> Unit,
                          catalog: (String?, String?) -> Unit) {
    val nearest = data.days.firstOrNull()
    if (nearest != null) {
        SectionTitle("Najbliższa dostawa")
        Text("${dateLabel(nearest.date)} · ${nearest.diet} · ${nearest.kcal} kcal")
    }
    var selectedOrder by rememberSaveable { mutableStateOf(nearest?.order ?: data.orders.first().id) }
    val order = data.orders.find { it.id == selectedOrder } ?: data.orders.first()
    SectionTitle("Moje zamówienia")
    LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        items(data.orders, key = { it.id }) { item ->
            FilterChip(selected = order.id == item.id, onClick = { selectedOrder = item.id }, label = { Text(item.number) })
        }
    }
    val days = data.days.filter { it.order == order.id }
    InfoRow("Pozostałe dostawy", days.size.toString())
    val first = days.firstOrNull()
    if (first == null) Text("To zamówienie nie ma kolejnych zaplanowanych dostaw.")
    else {
        InfoRow("Ostatnia zaplanowana dostawa", dateLabel(days.last().date))
        var selectedDay by rememberSaveable(order.id) { mutableStateOf(first.id) }
        val day = days.find { it.id == selectedDay } ?: first
        SectionTitle("Kalendarz dostaw")
        LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            items(days, key = { it.id }) { delivery ->
                FilterChip(selected = delivery.id == day.id, onClick = { selectedDay = delivery.id },
                    label = { Text(dateLabel(delivery.date)) })
            }
        }
        Text("${day.diet} · ${day.kcal} kcal", style = MaterialTheme.typography.titleMedium)
        OutlinedButton(onClick = { openDay(order.id, day.id) }) { Text("Szczegóły i zmiany dostawy") }
        OutlinedButton(onClick = { modifyDays(order.id, order.number) }) { Text("Zmień wybrane dostawy") }
        OutlinedButton(onClick = { cancelDays(order.id, order.number) }) { Text("Anuluj wybrane dostawy") }
        AccountSection(model.menu, day) { meals ->
            if (meals.isEmpty()) Text("Brak posiłków w tej dostawie.")
            meals.forEach { Text(it) }
        }
    }
    val offer = data.offers.firstOrNull { it.order == order.id && !it.reserved }
    OutlinedButton(onClick = { catalog(first?.dietId, offer?.id) }) { Text("Przedłuż dietę") }
    Primary("Zamów kolejną dietę") { catalog(null, null) }
}
