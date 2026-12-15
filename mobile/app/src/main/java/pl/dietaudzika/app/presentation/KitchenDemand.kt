package pl.dietaudzika.app.presentation

import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Box
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import java.math.BigDecimal
import pl.dietaudzika.app.core.warsawToday

@Composable
internal fun KitchenDemand() {
    val model: AdminViewModel = hiltViewModel()
    val today = remember { warsawToday().toString() }
    var appliedStart by rememberSaveable { mutableStateOf(today) }
    var appliedEnd by rememberSaveable { mutableStateOf(today) }
    var diet by rememberSaveable { mutableStateOf("") }
    var category by rememberSaveable { mutableStateOf("") }
    var cursors by rememberSaveable { mutableStateOf<List<String>>(arrayListOf()) }
    var refresh by remember { mutableIntStateOf(0) }

    Heading("Zapotrzebowanie kuchni")
    ReportPeriod(today, "Dzień dostawy") { start, end ->
        appliedStart = start; appliedEnd = end
        diet = ""; category = ""; cursors = arrayListOf(); refresh++
    }

    val query = Uri.Builder().appendQueryParameter("from", appliedStart).appendQueryParameter("to", appliedEnd).apply {
        if (diet.isNotEmpty()) appendQueryParameter("diet_id", diet)
        if (category.isNotEmpty()) appendQueryParameter("category", category)
    }.build().encodedQuery.orEmpty()
    val path = "admin/ingredient-demand?" + query + "&limit=30" +
        (cursors.lastOrNull()?.let { "&cursor=" + Uri.encode(it) } ?: "")
    SectionTitle(if (appliedStart == appliedEnd) dayDate(appliedStart) else dayDate(appliedStart) + " – " + dayDate(appliedEnd))
    TextButton(onClick = { cursors = arrayListOf(); refresh++ }) { Text("Odśwież zestawienie") }
    KitchenExport(model, query, "skladniki-$appliedStart-$appliedEnd.csv")
    AccountSection(model.kitchen, path, refresh) { report ->
        val diets = report.diets
        val dietOptions = diets.map { it.id to it.name }
        SingleChoice("Dieta", dietOptions.find { it.first == diet }?.second ?: if (diet.isEmpty()) "Wszystkie" else "Wybrana dieta",
            listOf("" to "Wszystkie") + dietOptions) {
            diet = it; category = ""; cursors = arrayListOf()
        }
        InfoRow("Zestawy dzienne", report.deliveries.toString())
        InfoRow("Posiłki do przygotowania", report.meals.toString())
        if (diet.isEmpty() && diets.isNotEmpty()) {
            SectionTitle("Według rodzaju diety")
            diets.forEach { d ->
                InfoRow(d.name, "Zestawy: " + d.deliveries + " · posiłki: " + d.meals)
            }
        }
        SectionTitle("Składniki")
        val categories = report.categories
        SingleChoice("Kategoria", category.ifEmpty { "Wszystkie" },
            listOf("" to "Wszystkie") + categories.map { it to it }) {
            category = it; cursors = arrayListOf()
        }
        val items = report.items
        if (items.isEmpty()) Text("Brak składników dla wybranego okresu i filtrów.")
        var group = ""
        items.forEach { item ->
            if (group != item.category) {
                group = item.category
                Text(group, style = MaterialTheme.typography.titleMedium)
            }
            InfoRow(item.name, kitchenQuantity(item.quantity) + " " + item.unit)
            if (item.piece != null) {
                Text("Masa netto " + kitchenQuantity(item.grams) + " g · 1 szt. = " + kitchenQuantity(item.piece) + " g",
                    style = MaterialTheme.typography.bodySmall)
            }
        }
        if (cursors.isNotEmpty()) OutlinedButton(onClick = { cursors = ArrayList(cursors.dropLast(1)) }) { Text("Poprzednia strona") }
        if (report.next != null && report.next !in cursors) OutlinedButton(onClick = {
            cursors = ArrayList(cursors + report.next)
        }) { Text("Następna strona") }
    }
}

internal fun kitchenQuantity(value: BigDecimal): String =
    value.stripTrailingZeros().toPlainString().replace('.', ',')

@Composable
internal fun ReportPeriod(today: String, dayLabel: String, apply: (String, String) -> Unit) {
    var start by rememberSaveable { mutableStateOf(today) }
    var end by rememberSaveable { mutableStateOf(today) }
    var range by rememberSaveable { mutableStateOf(false) }
    SingleChoice("Zakres", if (range) "Przedział dat" else "Jeden dzień",
        listOf("day" to "Jeden dzień", "range" to "Przedział dat")) {
        range = it == "range"
        if (range && end < start) end = start
    }
    ReportDateFilter(if (range) "Od" else dayLabel, start, clearable = false) { start = it }
    if (range) ReportDateFilter("Do", end, clearable = false) { end = it }
    if (range && start > end) Text("Data końcowa musi przypadać w dniu początkowym lub później.")
    Primary("Pokaż zestawienie", !range || start <= end) {
        apply(start, if (range) end else start)
    }
}

@Composable
private fun SingleChoice(label: String, current: String, options: List<Pair<String, String>>, select: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        OutlinedButton(onClick = { open = true }) { Text("$label: $current") }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            options.forEach { (value, title) ->
                DropdownMenuItem(text = { Text(title) }, onClick = { open = false; select(value) })
            }
        }
    }
}

@Composable
private fun KitchenExport(model: AdminViewModel, query: String, filename: String) {
    val owner by model.sessionId.collectAsStateWithLifecycle()
    val result by model.exportState.collectAsStateWithLifecycle()
    val export = result?.takeIf { it.owner == owner }
    var exportQuery by rememberSaveable { mutableStateOf("") }
    var exportOwner by rememberSaveable { mutableStateOf<String?>(null) }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/csv")) { uri ->
        val login = exportOwner
        if (uri != null && login != null) model.export(login, exportQuery, uri)
        exportOwner = null
    }
    OutlinedButton(onClick = {
        exportQuery = query
        exportOwner = owner
        picker.launch(filename)
    }, enabled = owner != null && export?.busy != true && exportOwner == null) { Text("Zapisz pełne zestawienie CSV") }
    if (export?.busy == true) LinearProgressIndicator()
    else if (export?.query == query && export.message.isNotEmpty()) Text(export.message)
}
