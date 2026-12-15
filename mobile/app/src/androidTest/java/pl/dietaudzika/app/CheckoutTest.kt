package pl.dietaudzika.app

import pl.dietaudzika.app.core.money

import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import org.junit.Before
import org.junit.Rule
import org.junit.Test

class CheckoutTest {
    @get:Rule val ui = createAndroidComposeRule<MainActivity>()

    @Before fun openDemo() {
        ui.activity.getSharedPreferences("studio_diety", android.content.Context.MODE_PRIVATE).edit().clear().commit()
        tap("Otwórz wersję demonstracyjną")
    }

    private fun tap(text: String) = ui.onNodeWithText(text).performScrollTo().performClick()

    @Test fun catalogCanBeFilteredAndReturnsFromDetails() {
        ui.onNodeWithText("Diety").performClick()
        ui.onNodeWithText("Szukaj nazwy lub rodzaju").performTextInput("wegańska")
        ui.onNodeWithText("Dzika Klasyka").assertDoesNotExist()
        tap("Roślinny Dzik")
        ui.onNodeWithText("Curry z ciecierzycy").assertExists()
        ui.onNodeWithContentDescription("Wstecz").performClick()
        ui.onNodeWithText("Katalog diet").assertExists()
    }

    @Test fun configuresThirtyOneWeekdayDeliveriesAndSavesDraft() {
        tap("Poznaj dietę   →")
        tap("Wybierz tę dietę")
        tap("31 dni")
        tap("Wybierz terminy")
        ui.onNodeWithContentDescription("Pomiń weekendy").performScrollTo().performClick()
        tap("Wybierz kolejne dni automatycznie")
        ui.onNodeWithText("31 z 31").assertExists()
        tap("Przejdź do adresu")
        ui.onNodeWithText("Pokaż podsumowanie").assertIsNotEnabled()
        ui.onNodeWithText("Miejscowość").performScrollTo().performTextInput("Warszawa")
        ui.onNodeWithText("Kod pocztowy (00-000)").performScrollTo().performTextInput("00-001")
        ui.onNodeWithText("Numer budynku").performScrollTo().performTextInput("12")
        tap("Pokaż podsumowanie")
        ui.onNodeWithText(money(java.math.BigDecimal("2239.75"))).assertExists()
        tap("Zapisz konfigurację")
        ui.onNodeWithText("Konfiguracja zapisana").assertExists()
        tap("Przejdź na start")
        ui.activityRule.scenario.recreate()
        tap("Wróć do zapisanej konfiguracji")
        ui.onNodeWithText("15%").assertExists()
    }
}
