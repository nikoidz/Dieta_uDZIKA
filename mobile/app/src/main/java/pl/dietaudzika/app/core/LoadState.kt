package pl.dietaudzika.app.core

internal sealed interface LoadState<out T> {
    data object Loading : LoadState<Nothing>
    data object Empty : LoadState<Nothing>
    data class Data<T>(val value: T) : LoadState<T>
    data class Failed(val message: String) : LoadState<Nothing>
}

internal fun loadMessage(error: Exception): String = accountMessage(error)
