package pl.dietaudzika.app.presentation

import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.platform.LocalContext
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import java.util.UUID
import pl.dietaudzika.app.data.AccountSession
import pl.dietaudzika.app.data.CheckoutRecord

internal val renewalCode = Regex("[A-Za-z0-9_-]{43}")

@Composable
internal fun RenewalScreen(session: AccountSession, incoming: String?, profile: () -> Unit, start: (String, String?) -> Unit) {
    val context = LocalContext.current
    val model: CheckoutViewModel = hiltViewModel()
    val owner by model.sessionId.collectAsStateWithLifecycle()
    val visit = rememberSaveable { UUID.randomUUID().toString() }
    val screen = CheckoutScreen(owner ?: return, visit)
    val result by model.state.collectAsStateWithLifecycle()
    val state = result?.takeIf { it.screen == screen } ?: CheckoutState(screen)
    var code by remember(incoming) { mutableStateOf(incoming.orEmpty()) }
    var storageError by remember { mutableStateOf("") }
    val busy = state.busy
    val error = storageError.ifEmpty { state.error }
    fun validate() = model.validateOffer(screen, code)

    Heading("Przedłuż dietę")
    LaunchedEffect(incoming, screen) { if (incoming != null && result?.screen != screen) validate() }
    val current = state.offer
    if (current == null) {
        val validCode = renewalCode.matches(code)
        val malformed = code.isNotEmpty() && !validCode
        if (incoming == null) OutlinedTextField(code, { code = it.trim(); model.clear(screen) },
            isError = malformed, supportingText = if (malformed) { { Text("Wklej cały 43-znakowy kod oferty.") } } else null,
            label = { Text("Kod oferty z e-maila") }, singleLine = true, enabled = !busy)
        if (!busy) Primary("Sprawdź ofertę", validCode) { validate() }
        TextButton(onClick = profile, enabled = !busy) { Text("Przejdź do profilu, aby zmienić konto") }
    } else {
        InfoRow("Rabat za przedłużenie", "${current.percent}%")
        InfoRow("Ważny do", timeLabel(current.expires))
        current.earliestDelivery?.let { earliest ->
            if (current.deliveryGap && current.sourceLastDelivery != null) {
                Text("Między dostawami będzie przerwa. Ostatnia dostawa poprzedniego zamówienia przypada " +
                    dateLabel(current.sourceLastDelivery) + ".")
            }
            InfoRow("Najwcześniejsza dostawa nowego zamówienia", dateLabel(earliest))
        }
        if (current.reserved) Text("Ta oferta jest zarezerwowana w zamówieniu oczekującym na płatność.")
        else {
            Text("Możesz wybrać dowolną dietę i kaloryczność. Przy zakupie zastosujemy korzystniejszy z rabatów.")
            AccountSection(model.profile, Unit) { profileData ->
                Primary("Wybierz dietę z rabatem", !busy) {
                    val record = CheckoutRecord(context, session.origin, profileData.id)
                    storageError = record.prepareNewOrder().orEmpty()
                    if (storageError.isEmpty()) start(current.id, current.receipt)
                }
            }
        }
    }
    if (busy) CircularProgressIndicator()
    if (error.isNotBlank()) Text(error)
}
