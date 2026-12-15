package pl.dietaudzika.app.presentation

import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.lifecycle.ViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import java.util.UUID
import javax.inject.Inject
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import pl.dietaudzika.app.core.AccountError
import pl.dietaudzika.app.core.checkoutMessage
import pl.dietaudzika.app.domain.AccountRepository
import pl.dietaudzika.app.domain.ChangeQuote
import pl.dietaudzika.app.domain.ChangeRequest
import pl.dietaudzika.app.domain.SettlementRepository

internal data class QuoteScreen(val owner: String, val visit: String, val path: String)
internal data class QuoteState(
    val screen: QuoteScreen, val busy: Boolean = false, val error: String = "",
    val request: ChangeRequest? = null, val quote: ChangeQuote? = null
)

@HiltViewModel
internal class ChangeQuoteViewModel @Inject constructor(
    account: AccountRepository, private val repository: SettlementRepository
) : ViewModel() {
    val sessionId = account.sessionId
    private val current = MutableStateFlow<QuoteState?>(null)
    val state = current.asStateFlow()
    private var job: Job? = null

    init {
        viewModelScope.launch {
            sessionId.collect { id ->
                if (current.value?.screen?.owner != id) {
                    job?.cancel()
                    current.value = null
                }
            }
        }
    }

    fun clear(screen: QuoteScreen) {
        if (current.value?.screen == screen) {
            job?.cancel()
            current.value = null
        }
    }

    fun preview(screen: QuoteScreen, body: ChangeRequest) {
        val last = current.value?.takeIf { it.screen == screen }
        if (screen.owner != sessionId.value || last?.busy == true) return
        job?.cancel()
        val selected = when (body) {
            is ChangeRequest.Cancel -> body.days.map { it.selectionKey }
            is ChangeRequest.Group -> body.edits.map { it.first + "/" + it.second.version }
            is ChangeRequest.Single -> listOf(screen.path.substringBeforeLast("/").substringAfterLast("/") + "/" + body.edit.version)
        }
        current.value = (last ?: QuoteState(screen)).copy(busy = true, error = "")
        job = viewModelScope.launch {
            val result = try {
                val response = repository.preview(screen.owner, screen.path, body)
                val echoed = response.versions
                val wrongKind = body is ChangeRequest.Single && response.proposals.singleOrNull()?.kind != body.edit.kind
                if (wrongKind || echoed.size != selected.size || echoed.toSet() != selected.toSet()) throw ChangedSelection()
                QuoteState(screen, request = body, quote = response)
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) {
                val message = if (e is ChangedSelection) "Lista lub wersje dostaw uległy zmianie. Odśwież listę i wybierz dni ponownie."
                    else (e as? AccountError)?.detail?.takeIf { it.isNotBlank() } ?: checkoutMessage(e)
                val retryable = if (e is AccountError) e.status >= 500 || e.status == 429
                    else e is java.io.IOException
                QuoteState(screen, error = message, request = body.takeIf { retryable })
            }
            if (isActive && sessionId.value == screen.owner) current.value = result
        }
    }

    private class ChangedSelection : Exception()
}

@Composable
internal fun quoteState(model: ChangeQuoteViewModel, path: String): QuoteState {
    val owner by model.sessionId.collectAsStateWithLifecycle()
    val visit = rememberSaveable { UUID.randomUUID().toString() }
    val screen = QuoteScreen(owner.orEmpty(), visit, path)
    val result by model.state.collectAsStateWithLifecycle()
    return result?.takeIf { it.screen == screen } ?: QuoteState(screen)
}

@Composable
internal fun RetryChangeQuote(state: QuoteState, model: ChangeQuoteViewModel) {
    val request = state.request ?: return
    if (state.quote == null && state.error.isNotEmpty()) {
        OutlinedButton(enabled = !state.busy, onClick = { model.preview(state.screen, request) }) {
            Text("Ponów pobranie wyceny")
        }
    }
}
