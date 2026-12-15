package pl.dietaudzika.app.presentation

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.ui.Modifier
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import coil3.compose.AsyncImage
import pl.dietaudzika.app.R
import pl.dietaudzika.app.core.LoadState
import pl.dietaudzika.app.core.formattedPrice
import pl.dietaudzika.app.data.AccountSession
import pl.dietaudzika.app.domain.CatalogDiet
import pl.dietaudzika.app.domain.EstimateRequest
import pl.dietaudzika.app.navigation.CatalogNavigation

// Pobieramy ilustracje z własnego API. Przy braku sieci używamy dołączonej kopii.
@Composable
internal fun CatalogImage(url: String) {
    val picture = when (url.substringAfterLast('/')) {
        "food_classic.webp" -> R.drawable.food_classic
        "food_fish.webp" -> R.drawable.food_fish
        "food_forest.webp" -> R.drawable.food_forest
        "food_keto.webp" -> R.drawable.food_keto
        "food_med.webp" -> R.drawable.food_med
        "food_strong.webp" -> R.drawable.food_strong
        "food_vegan.webp" -> R.drawable.food_vegan
        "food_veggie.webp" -> R.drawable.food_veggie
        else -> return
    }
    val origin = stringResource(R.string.api_origin)
    val bundled = painterResource(picture)
    val name = url.substringAfterLast('/')
    AsyncImage(model = url.takeIf { origin.isNotEmpty() && it == "$origin/assets/$name" },
        placeholder = bundled, error = bundled, fallback = bundled, contentDescription = null,
        modifier = Modifier.fillMaxWidth().height(164.dp), contentScale = ContentScale.Crop)
}

@Composable
internal fun CatalogList(select: (String) -> Unit, refresh: Int = 0, loaded: () -> Unit = {},
                         model: CatalogViewModel = hiltViewModel()) {
    val state by model.state.collectAsStateWithLifecycle()
    LaunchedEffect(refresh) {
        if (refresh > 0) model.handle(CatalogEvent.Reload)
    }
    LaunchedEffect(state.content) {
        if (state.content !is LoadState.Loading) loaded()
    }
    OutlinedTextField(state.query, { model.handle(CatalogEvent.Search(it)) }, Modifier.fillMaxWidth(),
        singleLine = true, label = { Text("Szukaj nazwy lub rodzaju") })
    TextButton(onClick = { model.handle(CatalogEvent.Reload) },
        enabled = state.content !is LoadState.Loading) { Text("Odśwież katalog") }
    when (val result = state.content) {
        LoadState.Loading -> LoadingPlaceholder()
        LoadState.Empty -> Text("Brak dostępnych diet.")
        is LoadState.Failed -> {
            Text(result.message)
            OutlinedButton(onClick = { model.handle(CatalogEvent.Reload) }) { Text("Spróbuj ponownie") }
        }
        is LoadState.Data -> {
            if (result.value.isEmpty()) {
                Text("Nie znaleźliśmy pasujących diet.")
                OutlinedButton(onClick = { model.handle(CatalogEvent.Search("")) }) { Text("Wyczyść wyszukiwanie") }
            }
            result.value.forEach { diet -> CatalogCard(diet) { select(diet.id) } }
        }
    }
}

@Composable
internal fun CatalogCard(diet: CatalogDiet, open: () -> Unit) {
    Card(onClick = open, modifier = Modifier.fillMaxWidth()) {
        CatalogImage(diet.image)
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(diet.name, style = MaterialTheme.typography.titleLarge)
            Text(diet.description)
            Text("Od ${formattedPrice(diet.price)} za dzień")
        }
    }
}

@Composable
internal fun AccountCatalog(session: AccountSession, initialDiet: String?, promotionId: String?, canEstimate: Boolean,
                            initialVariant: String?, initialDays: Int, linkReceipt: String?, home: () -> Unit) {
    if (canEstimate) {
        CheckoutGate(session, home) { confirm ->
            CatalogSelection(initialDiet, promotionId, confirm, initialVariant, initialDays, linkReceipt)
        }
    } else CatalogSelection(initialDiet, promotionId, null)
}

@Composable
private fun CatalogSelection(initialDiet: String?, promotionId: String?, confirm: ((String) -> Unit)?,
                             initialVariant: String? = null, initialDays: Int = 1, linkReceipt: String? = null) {
    CatalogNavigation(initialDiet) { id ->
        val model: DietViewModel = hiltViewModel()
        val state by model.state.collectAsStateWithLifecycle()
        val details = when (val result = state) {
            is LoadState.Data -> result.value
            is LoadState.Failed -> {
                Text(result.message)
                OutlinedButton(onClick = model::reload) { Text("Spróbuj ponownie") }
                return@CatalogNavigation
            }
            LoadState.Loading -> { LoadingPlaceholder(); return@CatalogNavigation }
            LoadState.Empty -> { Text("Dieta jest niedostępna."); return@CatalogNavigation }
        }
        CatalogImage(details.image)
        Heading(details.name)
        Text(details.description)
        var expanded by rememberSaveable(id) { mutableStateOf(false) }
        TextButton(onClick = { expanded = !expanded }) {
            Text(if (expanded) "Zwiń przykładowe menu" else "Przykładowe menu, skład i alergeny")
        }
        if (expanded) {
            SectionTitle("Przykładowy dzień")
            details.samples.forEach { Text("• $it") }
            SectionTitle("Składniki diety")
            Text(details.ingredients.joinToString(", "))
            SectionTitle("Alergeny w diecie")
            Text(details.allergens.joinToString(", ").ifBlank { "Brak oznaczonych alergenów." })
        }
        if (details.variants.isEmpty()) Text("Brak dostępnych wariantów.")
        else {
            var variantId by rememberSaveable { mutableStateOf(
                details.variants.find { id == initialDiet && it.id == initialVariant }?.id ?: details.variants.first().id) }
            val variant = details.variants.find { it.id == variantId } ?: details.variants.first()
            SectionTitle("Kaloryczność")
            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                items(details.variants, key = { it.id }) { v ->
                    FilterChip(selected = v.id == variant.id, onClick = { variantId = v.id },
                        label = { Text("${v.kcal} kcal") })
                }
            }
            InfoRow("Cena za dzień", formattedPrice(variant.price))
            if (confirm == null) {
                Text("Potwierdź adres e-mail, aby przejść do wyceny.")
                return@CatalogNavigation
            }
            var count by rememberSaveable { mutableStateOf(if (id == initialDiet) initialDays.toString() else "1") }
            val days = count.toIntOrNull()
            val validDays = days != null && days in 1..365
            val focus = LocalFocusManager.current
            OutlinedTextField(count, { count = it }, singleLine = true, label = { Text("Liczba dni") },
                isError = count.isNotEmpty() && !validDays,
                supportingText = if (count.isNotEmpty() && !validDays) { { Text("Wpisz liczbę dni od 1 do 365.") } } else null,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number))
            if (promotionId != null) Text("Wycena uwzględni dostępny rabat za przedłużenie.")
            key(variant.id, days, promotionId) {
                var requested by rememberSaveable { mutableStateOf(false) }
                if (requested && days != null) {
                    val checkout: CheckoutViewModel = hiltViewModel()
                    AccountSection(checkout.estimate, EstimateRequest(variant.id, days, promotionId)) { estimate ->
                        SectionTitle("Wstępna wycena")
                        InfoRow("Rabat", "${estimate.discount}%")
                        InfoRow(if (estimate.days == 1) "Cena za 1 dzień" else "Cena za ${estimate.days} dni", formattedPrice(estimate.payable))
                        estimate.next?.let {
                            val daysLabel = if (it.additionalDays == 1) "1 dzień" else "${it.additionalDays} dni"
                            Text("Zamów jeszcze $daysLabel, aby uzyskać ${it.percent}% rabatu.")
                        }
                        var delivery by rememberSaveable { mutableStateOf(false) }
                        val steps = rememberSaveableStateHolder()
                        if (delivery) steps.SaveableStateProvider("delivery") {
                            CheckoutDelivery(details.name, variant, estimate.days, promotionId, linkReceipt, confirm,
                                configure = { delivery = false })
                        }
                        else Primary("Wybierz terminy dostaw") { delivery = true }
                    }
                } else Primary("Oblicz cenę", validDays) {
                    focus.clearFocus()
                    requested = true
                }
            }
        }
    }
}
