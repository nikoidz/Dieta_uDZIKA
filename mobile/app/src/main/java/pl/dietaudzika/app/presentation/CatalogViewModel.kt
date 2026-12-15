package pl.dietaudzika.app.presentation

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch
import pl.dietaudzika.app.core.LoadState
import pl.dietaudzika.app.core.loadMessage
import pl.dietaudzika.app.domain.*

internal sealed interface CatalogEvent {
    data class Search(val text: String) : CatalogEvent
    data object Reload : CatalogEvent
}

internal data class CatalogUiState(
    val query: String = "",
    val content: LoadState<List<CatalogDiet>> = LoadState.Loading
)

@HiltViewModel
internal class CatalogViewModel @Inject constructor(
    private val repository: CatalogRepository,
    private val saved: SavedStateHandle
) : ViewModel() {
    private val result = MutableStateFlow<LoadState<List<CatalogDiet>>>(LoadState.Loading)
    private val query = saved.getStateFlow("query", "")
    val state = combine(query, result) { text, data ->
        val filtered = if (data is LoadState.Data) LoadState.Data(data.value.filter {
            it.name.contains(text.trim(), true) || it.description.contains(text.trim(), true)
        }) else data
        CatalogUiState(text, filtered)
    }.stateIn(viewModelScope, SharingStarted.Eagerly, CatalogUiState(query.value))
    private var request: Job? = null

    init { reload() }

    fun handle(event: CatalogEvent) {
        when (event) {
            is CatalogEvent.Search -> saved["query"] = event.text
            CatalogEvent.Reload -> reload()
        }
    }

    private fun reload() {
        request?.cancel()
        result.value = LoadState.Loading
        request = viewModelScope.launch {
            result.value = try {
                val diets = repository.diets()
                if (diets.isEmpty()) LoadState.Empty else LoadState.Data(diets)
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) { LoadState.Failed(loadMessage(e)) }
        }
    }
}

@HiltViewModel
internal class DietViewModel @Inject constructor(
    private val repository: CatalogRepository,
    saved: SavedStateHandle
) : ViewModel() {
    private val id = checkNotNull(saved.get<String>("dietId"))
    private val result = MutableStateFlow<LoadState<CatalogDetails>>(LoadState.Loading)
    val state = result.asStateFlow()
    private var request: Job? = null
    init { reload() }

    fun reload() {
        request?.cancel()
        result.value = LoadState.Loading
        request = viewModelScope.launch {
            result.value = try {
                LoadState.Data(repository.details(id))
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) { LoadState.Failed(loadMessage(e)) }
        }
    }
}
