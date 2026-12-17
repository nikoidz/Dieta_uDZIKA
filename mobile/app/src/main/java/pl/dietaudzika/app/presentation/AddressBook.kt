package pl.dietaudzika.app.presentation

import androidx.activity.compose.BackHandler
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.platform.LocalUriHandler
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import pl.dietaudzika.app.domain.PostalAddress

@Composable
internal fun AddressBook(close: () -> Unit) {
    val editor: AddressViewModel = hiltViewModel()
    val login by editor.sessionId.collectAsStateWithLifecycle()
    val owner = login ?: return
    val visit = rememberSaveable { java.util.UUID.randomUUID().toString() }
    val current by editor.state.collectAsStateWithLifecycle()
    LaunchedEffect(owner, visit) { editor.open(owner, visit) }
    val state = current?.takeIf { it.visit == visit && it.owner == owner } ?: return
    val busy = state.busy
    val notice = state.message
    BackHandler(enabled = state.form == null && state.removal == null) { if (!busy) close() }
    if (state.form != null) {
        AddressEditor(editor, state)
        return
    }
    SectionTitle("Adresy dostawy")
    val model: CheckoutViewModel = hiltViewModel()
    AccountSection(model.addresses, Unit, state.revision) { list ->
        if (list.isEmpty()) Text("Nie masz jeszcze zapisanego adresu dostawy.")
        list.forEach { a ->
            Text(a.value.label + if (a.default) " · domyślny" else "", style = MaterialTheme.typography.titleMedium)
            Text(a.value.display())
            Text("${a.region.city} · ${a.region.distance} w linii prostej")
            if (a.value.instructions.isNotBlank()) Text(a.value.instructions)
            if (!a.default) TextButton(enabled = !busy, onClick = { editor.setDefault(a.id) }) { Text("Ustaw jako domyślny") }
            TextButton(enabled = !busy, onClick = { editor.edit(a) }) { Text("Edytuj adres") }
            TextButton(enabled = !busy, onClick = { editor.selectRemoval(a) }) { Text("Usuń z książki adresowej") }
            HorizontalDivider()
        }
    }
    Primary("Dodaj adres", !busy) { editor.edit(null) }
    if (notice.isNotEmpty()) Text(notice)
    TextButton(enabled = !busy, onClick = close) { Text("Wróć") }
    state.removal?.let { address ->
        AlertDialog(onDismissRequest = { editor.selectRemoval(null) }, title = { Text("Usunąć adres „${address.value.label}”?") },
            text = { Text("Zaplanowane dostawy zachowają przypisany adres.") },
            confirmButton = { TextButton(onClick = { editor.remove() }) { Text("Usuń") } },
            dismissButton = { TextButton(onClick = { editor.selectRemoval(null) }) { Text("Anuluj") } })
    }
}

@Composable
private fun AddressEditor(model: AddressViewModel, state: AddressState) {
    val form = state.form ?: return
    val checked = state.checked
    val error = state.message
    val busy = state.busy
    val id = state.editId
    fun edit(value: PostalAddress) = model.change(value)
    BackHandler { if (!busy) model.cancel() }
    SectionTitle(if (id == null) "Nowy adres" else "Edycja adresu")
    AccountField("Nazwa adresu", form.label, !busy) { edit(form.copy(label = it)) }
    AccountField("Miejscowość", form.city, !busy) { edit(form.copy(city = it)) }
    AccountField("Kod pocztowy (00-000)", form.postal, !busy) { edit(form.copy(postal = it)) }
    AccountField("Ulica (jeśli występuje)", form.street, !busy) { edit(form.copy(street = it)) }
    AccountField("Numer budynku", form.building, !busy) { edit(form.copy(building = it)) }
    AccountField("Numer mieszkania (opcjonalnie)", form.apartment, !busy) { edit(form.copy(apartment = it)) }
    AccountField("Instrukcje dla dostawcy (opcjonalnie)", form.instructions, !busy) { edit(form.copy(instructions = it)) }
    OutlinedButton(enabled = form.valid && !busy, onClick = { model.submit(false) }) { Text("Sprawdź zasięg") }
    checked?.let {
        Text(if (it.deliverable) "Dostarczamy pod ten adres." else "Adres jest poza promieniem dostaw 20 km.")
        InfoRow("Najbliższe miasto", it.city)
        InfoRow("Szacowana odległość w linii prostej", it.distance)
    }
    if (error.isNotEmpty()) Text(error)
    Primary(if (busy) "Weryfikacja…" else "Zapisz adres", form.valid && !busy && checked?.deliverable != false) { model.submit(true) }
    TextButton(enabled = !busy, onClick = { model.cancel() }) { Text("Anuluj") }
    val links = LocalUriHandler.current
    TextButton(onClick = { links.openUri("https://www.openstreetmap.org/copyright") }) {
        Text("Geokodowanie: Nominatim · © OpenStreetMap contributors", style = MaterialTheme.typography.bodySmall)
    }
    TextButton(onClick = { links.openUri("https://geo.stat.gov.pl/api/fts/") }) {
        Text("Geokodowanie: Główny Urząd Statystyczny", style = MaterialTheme.typography.bodySmall)
    }
}
