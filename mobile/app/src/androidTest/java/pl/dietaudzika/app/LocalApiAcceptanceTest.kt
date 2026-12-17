package pl.dietaudzika.app

import android.graphics.Rect
import android.os.Bundle
import android.os.ParcelFileDescriptor
import android.view.accessibility.AccessibilityNodeInfo
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.test.platform.app.InstrumentationRegistry
import java.util.UUID
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test
import pl.dietaudzika.app.core.formattedPrice
import pl.dietaudzika.app.core.warsawToday
import pl.dietaudzika.app.presentation.dateLabel

class LocalApiAcceptanceTest {
    @get:Rule val ui = createAndroidComposeRule<MainActivity>()
    private val visualTheme = InstrumentationRegistry.getArguments().getString("visualTheme")

    private fun capture(screen: String) {
        val directory = when (visualTheme) {
            null -> return
            "Dzienny" -> "day"
            "Nocny" -> "night"
            else -> error("Nieznany motyw odbioru")
        }
        check(ui.activity.resources.configuration.fontScale >= 1.5f)
        ui.waitForIdle()
        val shell = InstrumentationRegistry.getInstrumentation().uiAutomation
        val path = "/data/local/tmp/dieta-odbior/$directory"
        fun run(command: String): String {
            return ParcelFileDescriptor.AutoCloseInputStream(shell.executeShellCommand(command))
                .bufferedReader().use { it.readText().trim() }
        }
        run("mkdir -p $path")
        val file = "$path/$screen.png"
        run("screencap -p $file")
        check((run("stat -c %s $file").toLongOrNull() ?: 0L) > 0) { "Nie zapisano ekranu $screen" }
    }

    private fun awaitText(text: String, substring: Boolean = false): SemanticsNodeInteraction {
        ui.waitUntil(20_000) {
            ui.onAllNodesWithText(text, substring = substring).fetchSemanticsNodes().isNotEmpty()
        }
        return ui.onAllNodesWithText(text, substring = substring).onFirst()
    }

    private fun tap(text: String) {
        val button = hasText(text) and isEnabled() and hasClickAction()
        ui.waitUntil(20_000) { ui.onAllNodes(button).fetchSemanticsNodes().isNotEmpty() }
        ui.onNode(button).performScrollTo().assertIsDisplayed().performClick()
    }

    private fun login(email: String, password: String) {
        val emailField = hasText("Adres e-mail") and hasSetTextAction()
        val passwordField = hasText("Hasło") and hasSetTextAction()
        ui.waitUntil(20_000) {
            ui.onAllNodes(emailField and isEnabled()).fetchSemanticsNodes().isNotEmpty()
        }
        ui.onNode(emailField).performTextReplacement(email)
        ui.onNode(passwordField).performTextInput(password)
        tap("Zaloguj się")
    }

    private fun completeDemoPayment() {
        val automation = InstrumentationRegistry.getInstrumentation().uiAutomation
        fun find(node: AccessibilityNodeInfo?, text: String): AccessibilityNodeInfo? {
            if (node == null) return null
            if (node.text?.toString() == text || node.contentDescription?.toString() == text) return node
            return (0 until node.childCount).firstNotNullOfOrNull { find(node.getChild(it), text) }
        }
        fun element(text: String): AccessibilityNodeInfo {
            ui.waitUntil(20_000) { find(automation.rootInActiveWindow, text) != null }
            return checkNotNull(find(automation.rootInActiveWindow, text))
        }
        fun tapWeb(text: String) {
            val bounds = Rect()
            element(text).getBoundsInScreen(bounds)
            check(!bounds.isEmpty) { "Element poza ekranem: $text" }
            val input = automation.executeShellCommand("input tap ${bounds.centerX()} ${bounds.centerY()}")
            ParcelFileDescriptor.AutoCloseInputStream(input).use { it.readBytes() }
        }
        tap("Przejdź do płatności")
        try {
            tapWeb("BLIK")
            tapWeb("Podaj kod BLIK")
            for (command in listOf("input text 123456", "input keyevent 4")) {
                ParcelFileDescriptor.AutoCloseInputStream(automation.executeShellCommand(command)).use { it.readBytes() }
            }
            tapWeb("Zatwierdź płatność")
            element("Płatność zakończona pomyślnie.")
            tapWeb("Wróć do aplikacji")
        } catch (failure: ComposeTimeoutException) {
            val screenshot = automation.executeShellCommand("screencap -p /data/local/tmp/dieta-platnosc.png")
            ParcelFileDescriptor.AutoCloseInputStream(screenshot).use { it.readBytes() }
            throw failure
        }
        awaitText("Dieta jest aktywna.").assertExists()
    }

    private fun selectTheme(theme: String) {
        tap(theme)
        ui.waitUntil(10_000) {
            ui.onAllNodes(hasText(theme) and (isSelected() or isOn())).fetchSemanticsNodes().isNotEmpty()
        }
    }

    private fun checkDeliveryAddresses(gus: Boolean) {
        fun fill(field: String, value: String) {
            awaitText(field).performScrollTo().performTextReplacement(value)
        }
        fun enterAddress(label: String, city: String, postal: String, street: String, number: String) {
            tap("Dodaj adres")
            fill("Nazwa adresu", label)
            fill("Miejscowość", city)
            fill("Kod pocztowy (00-000)", postal)
            fill("Ulica (jeśli występuje)", street)
            fill("Numer budynku", number)
            androidx.test.espresso.Espresso.closeSoftKeyboard()
        }
        tap("Adresy dostawy")
        val nearPostal = if (gus) "00-110" else "00-001"
        val nearStreet = if (gus) "Plac Defilad" else "Testowa"
        val building = if (gus) "1" else "2"
        enterAddress("Adres testowy", "Warszawa", nearPostal, nearStreet, building)
        tap("Sprawdź zasięg")
        awaitText("Dostarczamy pod ten adres.").performScrollTo().assertIsDisplayed()
        tap("Zapisz adres")
        awaitText("Adres został zapisany.").assertExists()
        awaitText("Adres testowy").performScrollTo().assertIsDisplayed()
        if (gus) {
            tap("Ustaw jako domyślny")
            awaitText("Adres testowy · domyślny").performScrollTo().assertIsDisplayed()
        }

        enterAddress("Poza zasięgiem", "Suwałki", "16-400", if (gus) "Adama Mickiewicza" else "Testowa", building)
        tap("Sprawdź zasięg")
        awaitText("Adres jest poza promieniem dostaw 20 km.").performScrollTo().assertIsDisplayed()
        ui.onNodeWithText("Zapisz adres").assertIsNotEnabled()

        fill("Kod pocztowy (00-000)", if (gus) "99-999" else "16-401")
        androidx.test.espresso.Espresso.closeSoftKeyboard()
        // API wpuszcza jedno zapytanie do geokodera na sekundę.
        android.os.SystemClock.sleep(1050)
        tap("Zapisz adres")
        val expected = if (gus) "Sprawdź miejscowość i kod pocztowy."
            else "Weryfikacja adresu jest chwilowo niedostępna."
        awaitText(expected, substring = true)
            .performScrollTo().assertIsDisplayed()
        tap("Anuluj")
        ui.onNodeWithText("Poza zasięgiem").assertDoesNotExist()
        tap("Wróć")
    }

    private fun checkAccountForms() {
        tap("Załóż konto")
        awaitText("Adres e-mail").performScrollTo().performTextReplacement("brak-domeny")
        awaitText("Podaj poprawny adres e-mail.").performScrollTo().assertIsDisplayed()
        ui.onNodeWithText("Zarejestruj konto").assertIsNotEnabled()
        awaitText("Adres e-mail").performTextReplacement("test@dietaudzika.test")
        ui.onNodeWithText("Podaj poprawny adres e-mail.").assertDoesNotExist()
        awaitText("Hasło").performTextReplacement("przykladowe-haslo")
        awaitText("Powtórz hasło").performTextReplacement("inne-haslo")
        awaitText("Hasła muszą być jednakowe.").performScrollTo().assertIsDisplayed()
        awaitText("Powtórz hasło").performTextReplacement("przykladowe-haslo")
        ui.onNodeWithText("Hasła muszą być jednakowe.").assertDoesNotExist()
        ui.onNodeWithContentDescription("Wstecz").performClick()

        tap("Nie pamiętasz hasła?")
        awaitText("Adres e-mail").performTextReplacement("brak-domeny")
        awaitText("Podaj poprawny adres e-mail.").performScrollTo().assertIsDisplayed()
        ui.onNodeWithText("Wyślij link").assertIsNotEnabled()
        capture("odzyskanie")
        awaitText("Adres e-mail").performTextReplacement("pokaz@dietaudzika.test")
        tap("Wyślij link")
        awaitText("Jeśli istnieje konto z tym adresem", substring = true).performScrollTo().assertIsDisplayed()

        login("pokaz@dietaudzika.test", "niepoprawne-haslo")
        awaitText("Niepoprawny e-mail lub hasło.").performScrollTo().assertIsDisplayed()
        ui.onNodeWithText("Zaloguj się").assertIsNotEnabled()
        capture("logowanie")
    }

    private fun changeDeliveryAndOpenOffer(code: String) {
        ui.onNodeWithText("Start").performClick()
        tap("POKAZ-DZIS")
        tap("Szczegóły i zmiany dostawy")
        awaitText("Zmiany i anulowanie tej dostawy są niedostępne.").performScrollTo().assertIsDisplayed()
        ui.onNodeWithText("Zmień lub anuluj dostawę").assertDoesNotExist()
        capture("blokada")
        ui.onNodeWithContentDescription("Wstecz").performClick()

        tap("POKAZ-PLAN")
        tap("Szczegóły i zmiany dostawy")
        tap("Zmień lub anuluj dostawę")
        tap("Zmiana kaloryczności")
        tap("Wyceń 1500 kcal")
        awaitText("Zwrot do Skarbonki").assertExists()
        awaitText("8,00 pkt").assertExists()
        awaitText("Potwierdź zmianę").performScrollTo().assertIsDisplayed()
        capture("zmiana")
        tap("Potwierdź zmianę")
        awaitText("Zmiana dostawy została zastosowana.").assertExists()
        awaitText("2000 → 1500 kcal").performScrollTo().assertIsDisplayed()
        ui.onNodeWithContentDescription("Wstecz").performClick()

        tap("Otwórz ofertę z e-maila")
        awaitText("Kod oferty z e-maila").performTextReplacement("abc")
        ui.onNodeWithText("Sprawdź ofertę").assertIsNotEnabled()
        awaitText("Wklej cały 43-znakowy kod oferty.").assertExists()
        awaitText("Kod oferty z e-maila").performTextReplacement("x".repeat(43))
        tap("Sprawdź ofertę")
        awaitText("Oferta jest niedostępna na tym koncie lub wygasła.").performScrollTo().assertIsDisplayed()
        awaitText("Kod oferty z e-maila").performTextReplacement(code)
        tap("Sprawdź ofertę")
        awaitText("Rabat za przedłużenie").performScrollTo().assertIsDisplayed()
        awaitText("10%").assertExists()
        capture("oferta")
        tap("Wybierz dietę z rabatem")
    }

    private fun groupChanges() {
        tap("Historia zamówień")
        val details = hasText("Szczegóły zamówienia") and hasClickAction()
        ui.waitUntil(20_000) { ui.onAllNodes(details).fetchSemanticsNodes().isNotEmpty() }
        ui.onAllNodes(details).onFirst().performScrollTo().performClick()
        awaitText("POKAZ-PLAN", substring = true).assertExists()
        tap("Zmień wybrane dostawy")
        repeat(2) {
            val add = hasText(" · Dodaj", substring = true) and hasClickAction()
            ui.waitUntil(20_000) { ui.onAllNodes(add).fetchSemanticsNodes().isNotEmpty() }
            ui.onAllNodes(add).onFirst().performScrollTo().performClick()
            tap("Zmiana kaloryczności")
            tap("2250 kcal")
        }
        tap("Sprawdź wspólną wycenę")
        awaitText("Rozliczenie całej grupy").performScrollTo().assertIsDisplayed()
        capture("grupa-wycena")
        tap("Potwierdź zmiany wybranych dostaw")
        awaitText("Zmiany czekają na dopłatę").assertExists()
        tap("Wróć do zamówienia")
        tap("Odbierz wynik zmiany dostaw")
        awaitText("Zmiany czekają na dopłatę").assertExists()
        ui.activityRule.scenario.recreate()
        awaitText("Zmiany czekają na dopłatę").assertExists()
        capture("grupa-doplata")
        tap("Wróć do zamówienia")

        tap("Anuluj wybrane dostawy")
        val checkbox = SemanticsMatcher.expectValue(SemanticsProperties.Role, Role.Checkbox)
        ui.waitUntil(20_000) { ui.onAllNodes(checkbox).fetchSemanticsNodes().size >= 2 }
        repeat(2) { ui.onAllNodes(checkbox)[it].performScrollTo().performClick() }
        tap("Sprawdź łączny zwrot")
        tap("Potwierdź anulowanie wybranych dostaw")
        awaitText("Potwierdzenie anulowania").assertExists()
        capture("grupa-anulowanie")
        tap("Gotowe")
        tap("Zamów tę dietę ponownie")
        tap("Oblicz cenę")
        awaitText("Cena za 8 dni").performScrollTo().assertIsDisplayed()
        awaitText(formattedPrice(68_000)).assertExists()
        ui.onNodeWithContentDescription("Wstecz").performClick()
        repeat(2) { ui.onNodeWithContentDescription("Wstecz").performClick() }
    }

    private fun exportKitchenCsv() {
        val filename = "dieta-odbior-${UUID.randomUUID()}.csv"
        val automation = InstrumentationRegistry.getInstrumentation().uiAutomation
        tap("Zapisz pełne zestawienie CSV")
        val downloads = setOf("Downloads", "Pobrane")
        val save = listOf("Save", "Zapisz")
        ui.waitUntil(20_000) {
            val root = automation.rootInActiveWindow ?: return@waitUntil false
            root.packageName.toString().endsWith(".documentsui") &&
                downloads.any { root.findAccessibilityNodeInfosByText(it).isNotEmpty() } &&
                save.any { root.findAccessibilityNodeInfosByText(it).any { node -> node.isClickable } }
        }
        val root = requireNotNull(automation.rootInActiveWindow)
        val filenameField = root.findAccessibilityNodeInfosByText("skladniki-")
            .first { it.isEditable }
        val value = Bundle().apply {
            putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, filename)
        }
        check(filenameField.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, value))
        val button = save.asSequence().flatMap { root.findAccessibilityNodeInfosByText(it).asSequence() }
            .first { it.isClickable }
        check(button.performAction(AccessibilityNodeInfo.ACTION_CLICK))
        awaitText("Zapisano plik CSV.").assertExists()
        val output = automation.executeShellCommand("cat /sdcard/Download/$filename")
        val content = ParcelFileDescriptor.AutoCloseInputStream(output).bufferedReader().use { it.readText() }
        check(content.lineSequence().first().removePrefix("\uFEFF").startsWith("ingredient_id,name,grams,"))
        check(content.lineSequence().drop(1).any { it.isNotBlank() })
    }

    @Test fun customerHistoryAndAdminDashboardFromLocalApi() {
        val arguments = InstrumentationRegistry.getArguments()
        val password = arguments.getString("acceptancePassword")
        val addresses = arguments.getString("addresses")
        assumeTrue("Wymaga lokalnej bazy odbiorowej z kontem pokazowym i administratorem", !password.isNullOrEmpty())
        check(ui.activity.getString(R.string.api_origin) == "http://10.0.2.2:8000")
        if (android.os.Build.VERSION.SDK_INT >= 37) {
            InstrumentationRegistry.getInstrumentation().uiAutomation.grantRuntimePermission(
                ui.activity.packageName, android.Manifest.permission.ACCESS_LOCAL_NETWORK
            )
        }
        tap("Zaloguj się")
        if (visualTheme != null) selectTheme(visualTheme)
        checkAccountForms()
        login("pokaz@dietaudzika.test", requireNotNull(password))
        awaitText("Witaj, Ola!").assertExists()
        if (addresses == "GUS") {
            ui.onNodeWithText("Profil").performClick()
            checkDeliveryAddresses(gus = true)
            ui.onNodeWithText("Start").performClick()
            awaitText("Witaj, Ola!").assertExists()
        }
        if (visualTheme != null) {
            ui.onNodeWithText("Profil").performClick()
            selectTheme(requireNotNull(visualTheme))
            ui.onNodeWithText("Start").performClick()
            awaitText("Witaj, Ola!").assertIsDisplayed()
            ui.onNodeWithText("Daty").assertIsDisplayed()
        }
        capture("start")
        if (InstrumentationRegistry.getArguments().getString("groupChanges") == "1") groupChanges()
        tap("Historia zamówień")
        awaitText("POKAZ-PLAN", substring = true).assertExists()
        ui.onNodeWithContentDescription("Wstecz").performClick()
        ui.onNodeWithText("Punkty").performClick()
        awaitText("Zarezerwowane").assertExists()
        capture("punkty")
        if (InstrumentationRegistry.getArguments().getString("groupChanges") == "1") {
            tap("Historia")
            awaitText("Anulowanie wybranych dostaw").assertExists()
            awaitText("Data wygaśnięcia partii").assertExists()
            awaitText("Historia operacji").performScrollTo().assertIsDisplayed()
            capture("historia-punktow")
            tap("Wygasające")
            awaitText("Punkty z bliskim terminem wygaśnięcia").assertExists()
            awaitText("Wygasa ", substring = true).assertExists()
        }
        val renewalCode = InstrumentationRegistry.getArguments().getString("renewalCode")
        if (renewalCode == null) ui.onNodeWithText("Diety").performClick()
        else changeDeliveryAndOpenOffer(renewalCode)
        tap("Dzika Klasyka")
        awaitText("Liczba dni").performTextReplacement("366")
        awaitText("Wpisz liczbę dni od 1 do 365.").performScrollTo().assertIsDisplayed()
        ui.onNodeWithText("Oblicz cenę").assertIsNotEnabled()
        capture("liczba-dni")
        awaitText("Liczba dni").performTextReplacement("1")
        tap("Oblicz cenę")
        tap("Wybierz terminy dostaw")
        if (addresses == "GUS") {
            val date = warsawToday().plusMonths(1).withDayOfMonth(12)
            val day = hasContentDescription("${dateLabel(date)}, dostępny")
            tap("Następny")
            ui.waitUntil(20_000) { ui.onAllNodes(day).fetchSemanticsNodes().isNotEmpty() }
            ui.onNode(day).performScrollTo().performClick().assertIsSelected()
            tap("Poprzedni")
            tap("Następny")
            ui.waitUntil(20_000) { ui.onAllNodes(day and isSelected()).fetchSemanticsNodes().isNotEmpty() }
        } else {
            tap("Dobierz kolejne dni")
        }
        if (visualTheme != null) {
            awaitText("Cena za 1 dzień").assertExists()
            awaitText("1 z 1").assertExists()
            awaitText("Dotknij przekreślonej", substring = true).assertExists()
            awaitText("Od: ", substring = true).performScrollTo()
        }
        capture("terminy")
        tap("Wybierz adres dostawy")
        if (addresses == "GUS") {
            awaitText("Plac Defilad 1", substring = true).assertExists()
        }
        tap("Pobierz wycenę dostaw")
        if (renewalCode != null) {
            awaitText("Zastosowano rabat za przedłużenie (10%)").assertExists()
            awaitText("Cena po rabacie").performScrollTo().assertIsDisplayed()
            capture("rabat")
        }
        awaitText("Punkty do wykorzystania").performTextReplacement("999")
        awaitText("Podaj liczbę od 0", substring = true).performScrollTo().assertIsDisplayed()
        ui.onNodeWithText("Przelicz wycenę").assertIsNotEnabled()
        if (visualTheme != null) {
            androidx.test.espresso.Espresso.closeSoftKeyboard()
            awaitText("Użyj maksimum").performScrollTo().assertIsDisplayed()
        }
        capture("limit-punktow")
        if (InstrumentationRegistry.getArguments().getString("demoPayment") == "1") {
            tap("Bez punktów")
            androidx.test.espresso.Espresso.closeSoftKeyboard()
            tap("Potwierdź zamówienie")
            completeDemoPayment()
        } else {
            tap("Użyj maksimum")
            tap("Przelicz wycenę")
            if (visualTheme != null) awaitText("Zamawiam za punkty").performScrollTo()
            capture("podsumowanie")
            tap("Zamawiam za punkty")
            awaitText("Zamówienie przyjęte").assertExists()
        }
        tap("Zakończ i wróć na start")
        if (renewalCode != null) {
            ui.onNodeWithText("Punkty").performClick()
            awaitText("83,90 pkt").performScrollTo().assertIsDisplayed()
            ui.onNodeWithText("Start").performClick()
            tap("Otwórz ofertę z e-maila")
            awaitText("Kod oferty z e-maila").performTextReplacement(renewalCode)
            tap("Sprawdź ofertę")
            awaitText("Oferta jest niedostępna na tym koncie lub wygasła.").performScrollTo().assertIsDisplayed()
            ui.onNodeWithContentDescription("Wstecz").performClick()
        }
        ui.onNodeWithText("Profil").performClick()
        if (addresses == "1") {
            checkDeliveryAddresses(gus = false)
        }
        selectTheme("Nocny")
        selectTheme("Dzienny")
        if (visualTheme == "Nocny") selectTheme("Nocny")
        tap("Wyloguj się")
        login("odbior-admin@dietaudzika.test", password)
        awaitText("Zarejestrowani użytkownicy").assertExists()
        if (visualTheme != null) {
            awaitText("Aktywne zamówienia").performScrollTo()
            val inTab = hasAnyAncestor(SemanticsMatcher.expectValue(SemanticsProperties.Role, Role.Tab))
            for (label in listOf("Start", "Zamówienia", "Klienci", "Profil")) {
                ui.onNode(hasText(label) and inTab, useUnmergedTree = true)
                    .performSemanticsAction(SemanticsActions.GetTextLayoutResult) { read ->
                        val layouts = mutableListOf<TextLayoutResult>()
                        check(read(layouts) && layouts.single().lineCount == 1) { "Podzielona etykieta: $label" }
                    }
            }
        }
        capture("administrator")
        tap("Zapotrzebowanie kuchni")
        awaitText("Posiłki do przygotowania").assertExists()
        if (visualTheme != null) awaitText("Posiłki do przygotowania").performScrollTo()
        capture("kuchnia")
        if (InstrumentationRegistry.getArguments().getString("exportCsv") == "1") exportKitchenCsv()
        ui.onNodeWithContentDescription("Wstecz").performClick()
        ui.onNodeWithText("Zamówienia").performClick()
        awaitText("POKAZ-PLAN", substring = true).assertExists()
        ui.onNodeWithText("Klienci").performClick()
        awaitText("Ola Pokazowa").assertExists()
    }
}
