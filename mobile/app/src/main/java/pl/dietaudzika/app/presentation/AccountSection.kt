package pl.dietaudzika.app.presentation

import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import java.util.UUID
import pl.dietaudzika.app.core.LoadState
import pl.dietaudzika.app.domain.HistoryPage
import pl.dietaudzika.app.domain.PageRequest

@Composable
internal fun <K, T : Any> AccountSection(
    read: AccountRead<K, T>, input: K, refresh: Int = 0, loaded: () -> Unit = {},
    visit: String? = null, content: @Composable (T) -> Unit
) {
    val login by read.sessionId.collectAsStateWithLifecycle()
    val owner = login ?: return
    // Obrót zachowuje identyfikator widoku. Ponowne wejście pobiera aktualne dane.
    val screen = visit ?: rememberSaveable { UUID.randomUUID().toString() }
    val request = ReadKey(owner, screen, input, refresh)
    val result by read.state.collectAsStateWithLifecycle()
    val state = result?.takeIf { it.first == request }?.second ?: LoadState.Loading
    LaunchedEffect(request) { read.load(request) }
    LaunchedEffect(request, state) { if (state !is LoadState.Loading) loaded() }
    when (state) {
        LoadState.Loading -> LoadingPlaceholder()
        LoadState.Empty -> Text("Brak danych.")
        is LoadState.Failed -> {
            Text(state.message)
            OutlinedButton(onClick = { read.load(request, retry = true) }) { Text("Spróbuj ponownie") }
        }
        is LoadState.Data -> key(request) { content(state.value) }
    }
}

@Composable
internal fun <K, T> HistoryEntries(
    read: AccountRead<PageRequest<K>, HistoryPage<T>>, filter: K, empty: String,
    item: @Composable (T) -> Unit
) {
    var cursors by rememberSaveable(filter) { mutableStateOf<List<String>>(arrayListOf()) }
    AccountSection(read, PageRequest(filter, cursors.lastOrNull())) { page ->
        if (page.items.isEmpty()) Text(empty)
        page.items.forEach { item(it) }
        if (cursors.isNotEmpty()) OutlinedButton(onClick = {
            cursors = ArrayList(cursors.dropLast(1))
        }) { Text("Poprzednia strona") }
        val next = page.next
        if (next != null && next !in cursors) OutlinedButton(onClick = {
            cursors = ArrayList(cursors + next)
        }) { Text("Następna strona") }
    }
}
