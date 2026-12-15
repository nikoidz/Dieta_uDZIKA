package pl.dietaudzika.app.data

import android.content.Context

// Only opaque identifiers are stored. Each account and API environment has a separate entry.
internal class CheckoutRecord(context: Context, origin: String, resource: String, store: String = "order_confirmation") {
    private val prefs = context.getSharedPreferences(store, Context.MODE_PRIVATE)
    private val key = "$origin/$resource"
    fun read(): String? = prefs.getString(key, null)
    fun prepareNewOrder(): String? = when {
        read()?.startsWith("quote/") == true -> "Na ekranie Start otwórz potwierdzenie poprzedniego zamówienia, aby sprawdzić jego wynik."
        save(null) -> null
        else -> "Nie udało się otworzyć nowej konfiguracji."
    }
    fun save(value: String?): Boolean = prefs.edit().putString(key, value).commit()
}
