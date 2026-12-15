package pl.dietaudzika.app.presentation

import android.content.Context
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp
import androidx.datastore.preferences.SharedPreferencesMigration
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import java.io.IOException
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.map
import pl.dietaudzika.app.R

private val Context.settingsStore by preferencesDataStore(
    name = "appearance",
    produceMigrations = { context ->
        listOf(SharedPreferencesMigration(context, "studio_diety", keysToMigrate = setOf("theme")))
    }
)
private val themeKey = stringPreferencesKey("theme")
internal fun Context.themeChoices() = applicationContext.settingsStore.data
    .map { it[themeKey] ?: "Systemowy" }
    .catch { if (it is IOException) emit("Systemowy") else throw it }

internal suspend fun Context.persistTheme(choice: String) {
    applicationContext.settingsStore.edit { it[themeKey] = choice }
}

@Composable
internal fun ForestBanner(dark: Boolean) {
    Box(Modifier.fillMaxWidth().height(170.dp).clip(RoundedCornerShape(24.dp))) {
        Canvas(Modifier.matchParentSize()) {
            val w = size.width
            val h = size.height
            drawRect(if (dark) Color(0xFF192E36) else Color(0xFFE6EEDF))
            val sun = Offset(w * .73f, h * .31f)
            drawCircle(if (dark) Color(0xFFA5B9C7) else Color(0xFFE89B43), h * .16f, sun)
            if (dark) {
                drawCircle(Color(0xFF192E36), h * .15f, sun + Offset(h * .07f, -h * .05f))
                repeat(23) { i ->
                    drawCircle(Color(0xFFDFB16B), (1 + i % 2).dp.toPx() * .65f,
                        Offset(w * ((i * 43 + 11) % 100) / 100, h * ((i * 17 + 3) % 45) / 100))
                }
            }
            repeat(2) { layer ->
                val color = if (dark) listOf(0xFF466469, 0xFF102529) else listOf(0xFF86A873, 0xFF294B36)
                val tree = Color(color[layer])
                val n = 11 + layer * 3
                for (i in 0..n) {
                    val x = w * i / n
                    val height = h * (.29f + (i * 7 % 11) * .029f + if (layer == 0) .16f else 0f)
                    repeat(3) { tier ->
                        val y = h - height + tier * height * .23f
                        val radius = w / n * (.53f + tier * .19f)
                        drawPath(Path().apply {
                            moveTo(x, y)
                            lineTo(x - radius, y + height * .55f)
                            lineTo(x + radius, y + height * .55f)
                            close()
                        }, tree)
                    }
                }
            }
        }
        Image(painterResource(if (dark) R.drawable.dzik_noc else R.drawable.dzik),
            null, Modifier.align(Alignment.Center).size(100.dp))
    }
}

@Composable
internal fun Welcome(dark: Boolean, login: () -> Unit, register: () -> Unit, demo: () -> Unit) {
    ForestBanner(dark)
    Eyebrow("Dieta Udzika")
    Heading("Dziko dobre jedzenie!")
    Text("Wybierz dietę i dni dostaw. Jadłospis, adresy i rozliczenia znajdziesz na swoim koncie.")
    Primary("Zaloguj się", click = login)
    OutlinedButton(onClick = register, modifier = Modifier.fillMaxWidth()) { Text("Załóż konto") }
    TextButton(onClick = demo) { Text("Otwórz wersję demonstracyjną") }
    Text("Demo korzysta z przykładowych danych na tym urządzeniu. Nie składa zamówień.",
        style = MaterialTheme.typography.bodySmall)
}

@Composable
internal fun HelpScreen(dark: Boolean) {
    Heading("Pomoc i informacje")
    ForestBanner(dark)
    SectionTitle("Jak zaplanować dostawy?")
    Text("Po potwierdzeniu e-maila otwórz Diety. Wybierz kaloryczność i liczbę dni, oblicz cenę i przejdź do wyboru adresu oraz terminów. Kalendarz zakupu wskazuje dostępne daty.")
    SectionTitle("Gdzie znajdę jadłospis?")
    Text("W Kalendarzu wybierz dzień i zamówienie. Dotknij posiłku, aby sprawdzić skład i alergeny. Dostępne zmiany i ich koszt zobaczysz przed potwierdzeniem.")
    SectionTitle("Czy płatność się powiodła?")
    Text("Po powrocie z przeglądarki sprawdź status w potwierdzeniu zamówienia. Jeśli płatność oczekuje na weryfikację, odśwież status przed kolejną próbą.")
    SectionTitle("Co stanie się z punktami?")
    Text("W zakładce Punkty sprawdzisz dostępne saldo, rezerwacje i daty ważności. Punkty przywrócone po anulowaniu zachowują swój pierwotny termin.")
    SectionTitle("O aplikacji")
    Text("Dieta Udzika to projekt akademicki. Korzysta z płatności testowych Przelewy24 Sandbox. Dane żywieniowe służą do demonstracji. Używaj fikcyjnych danych.")
}
