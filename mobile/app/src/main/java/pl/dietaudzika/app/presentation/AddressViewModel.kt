package pl.dietaudzika.app.presentation

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import pl.dietaudzika.app.core.AccountError
import pl.dietaudzika.app.core.accountMessage
import pl.dietaudzika.app.domain.*

private fun addressError(e: Exception) = when ((e as? AccountError)?.code) {
    "GEOCODER_UNAVAILABLE" -> "Weryfikacja adresu jest chwilowo niedostępna. Spróbuj ponownie później."
    "ADDRESS_NOT_FOUND" -> (e as AccountError).detail?.takeIf { it.isNotBlank() }
        ?: "Nie udało się jednoznacznie odnaleźć budynku. Sprawdź miejscowość, kod, ulicę i numer."
    "ADDRESS_OUT_OF_RANGE" -> "Adres jest poza zasięgiem dostawy."
    "GEOCODER_BUSY" -> "Geokoder jest zajęty. Spróbuj ponownie za chwilę."
    else -> accountMessage(e)
}

internal data class AddressState(
    val owner: String, val visit: String, val revision: Int = 0,
    val form: PostalAddress? = null, val editId: String? = null,
    val removal: SavedAddress? = null, val checked: DeliveryRegion? = null,
    val busy: Boolean = false, val message: String = ""
)

@HiltViewModel
internal class AddressViewModel @Inject constructor(
    account: AccountRepository, private val profile: ProfileRepository
) : ViewModel() {
    val sessionId = account.sessionId
    private val current = MutableStateFlow<AddressState?>(null)
    val state = current.asStateFlow()
    private var job: Job? = null

    init {
        viewModelScope.launch {
            sessionId.collect { owner ->
                if (current.value?.owner != owner) {
                    job?.cancel()
                    current.value = null
                }
            }
        }
    }

    fun open(owner: String, visit: String) {
        if (owner != sessionId.value || current.value?.visit == visit) return
        job?.cancel()
        current.value = AddressState(owner, visit)
    }

    private fun update(change: (AddressState) -> AddressState) {
        val old = current.value ?: return
        if (!old.busy && old.owner == sessionId.value) current.value = change(old)
    }

    fun edit(address: SavedAddress?) = update {
        it.copy(form = address?.value ?: PostalAddress(), editId = address?.id, checked = null, message = "")
    }
    fun change(form: PostalAddress) = update { it.copy(form = form, checked = null, message = "") }
    fun cancel() = update { it.copy(form = null, editId = null, checked = null, message = "") }
    fun selectRemoval(address: SavedAddress?) = update { it.copy(removal = address) }

    private fun execute(work: suspend (AddressState) -> AddressState) {
        val old = current.value ?: return
        if (old.busy || old.owner != sessionId.value) return
        current.value = old.copy(busy = true, removal = null, message = "")
        job = viewModelScope.launch {
            val result = try { work(old) }
            catch (e: CancellationException) { throw e }
            catch (e: Exception) {
                old.copy(removal = null, checked = null, message = addressError(e), revision = old.revision + 1)
            }
            if (isActive && sessionId.value == old.owner && current.value?.visit == old.visit) current.value = result
        }
    }

    fun remove() = execute { old ->
        val address = old.removal ?: return@execute old
        profile.remove(old.owner, address.id)
        old.copy(removal = null, revision = old.revision + 1, message = "Usunięto adres z książki.")
    }

    fun setDefault(id: String) = execute { old ->
        profile.setDefault(old.owner, id)
        old.copy(revision = old.revision + 1, message = "Zmieniono adres domyślny.")
    }

    fun submit(save: Boolean) = execute { old ->
        try {
            submitAddress(old, save)
        } catch (e: AccountError) {
            if (e.code != "GEOCODER_BUSY") throw e
            // API odrzuca tę próbę przed zapisem i rezerwuje dostęp do geokodera na sekundę.
            delay(1_100)
            submitAddress(old, save)
        }
    }

    private suspend fun submitAddress(old: AddressState, save: Boolean): AddressState {
        val form = old.form?.takeIf { it.valid } ?: return old
        val checked = if (save && old.checked != null) old.checked else profile.validate(old.owner, form)
        return if (!save || !checked.deliverable) old.copy(checked = checked, message = "")
        else {
            profile.save(old.owner, old.editId, form)
            AddressState(old.owner, old.visit, old.revision + 1, message = "Adres został zapisany.")
        }
    }
}
