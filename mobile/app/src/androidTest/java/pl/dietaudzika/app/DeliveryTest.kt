package pl.dietaudzika.app

import pl.dietaudzika.app.core.warsawToday
import pl.dietaudzika.app.demo.DemoOrderStore
import pl.dietaudzika.app.demo.points

import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import org.junit.Before
import org.junit.Rule
import org.junit.Test

class DeliveryTest {
    @get:Rule val ui = createAndroidComposeRule<MainActivity>()

    @Before fun openDemo() {
        ui.activity.deleteFile("demo-order-v1.json")
        tap("Otwórz wersję demonstracyjną")
    }

    private fun tap(text: String) = ui.onNodeWithText(text).performScrollTo().performClick()

    @Test fun cancellationUpdatesCalendarAndWalletAndSurvivesRecreation() {
        val expectedBalance = points(DemoOrderStore(ui.activity).load(warsawToday()).balance(warsawToday()) + 7225)
        tap("Moje dostawy")
        tap("Zobacz jadłospis")
        for (name in listOf("Jajecznica z rydzami", "Skyr z jeżynami i orzechami", "Gulasz z dzika z kaszą gryczaną", "Naleśniki z jagodami", "Sałatka z pieczonym jeleniem")) {
            ui.onNodeWithText(name).assertExists()
        }
        tap("Gulasz z dzika z kaszą gryczaną")
        ui.onNodeWithText("Składniki:", substring = true).assertExists()
        tap("Anuluj dostawę")
        ui.onNodeWithText("Zachowaj dostawę").performClick()
        ui.onNodeWithText("Zaplanowana").assertExists()
        tap("Anuluj dostawę")
        ui.onNodeWithText("Potwierdź anulowanie").performClick()
        ui.waitUntil(5000) { ui.onAllNodesWithText("Anulowana").fetchSemanticsNodes().isNotEmpty() }
        ui.onNodeWithText("Anuluj dostawę").assertDoesNotExist()
        tap("Przejdź do punktów")
        ui.onNodeWithText(expectedBalance).assertExists()
        ui.onNodeWithText("+72,25 pkt").assertExists()
        ui.activityRule.scenario.recreate()
        ui.waitUntil(5000) { ui.onAllNodesWithText(expectedBalance).fetchSemanticsNodes().isNotEmpty() }
        tap("Wróć do dostaw")
        ui.onNodeWithText("Anulowana").assertExists()
        tap("Zobacz jadłospis")
        ui.onNodeWithText("Anuluj dostawę").assertDoesNotExist()
    }

    @Test fun dietChangesOnOneDayAndCancellationRefundsTheRemainder() {
        val before = DemoOrderStore(ui.activity).load(warsawToday()).balance(warsawToday())
        tap("Moje dostawy")
        tap("Zobacz jadłospis")
        tap("Zmień dietę")
        ui.onNodeWithText("Zwrot do portfela: 17,00 pkt").assertExists()
        ui.onNodeWithText("Zachowaj dietę").performClick()
        ui.onNodeWithText("Leśna Uczta").assertExists()
        tap("Zmień dietę")
        ui.onNodeWithText("Dzika Klasyka").performClick()
        ui.onNodeWithText("Dzika Klasyka · ", substring = true).performClick()
        ui.onNodeWithText("Potwierdź zmianę").performClick()
        ui.waitUntil(5000) { ui.onAllNodesWithText("Owsianka z jagodami").fetchSemanticsNodes().isNotEmpty() }
        ui.onNodeWithText("Jajecznica z rydzami").assertDoesNotExist()
        tap("Przejdź do punktów")
        ui.onNodeWithText(points(before + 1700)).assertExists()
        tap("Wróć do dostaw")
        ui.onNodeWithText("Dzika Klasyka").assertExists()
        tap("Zobacz jadłospis")
        ui.activityRule.scenario.recreate()
        ui.waitUntil(5000) { ui.onAllNodesWithText("Dzika Klasyka").fetchSemanticsNodes().isNotEmpty() }
        tap("Anuluj dostawę")
        ui.onNodeWithText("55,25 pkt", substring = true).assertExists()
        ui.onNodeWithText("Potwierdź anulowanie").performClick()
        ui.waitUntil(5000) { ui.onAllNodesWithText("Anulowana").fetchSemanticsNodes().isNotEmpty() }
        tap("Przejdź do punktów")
        ui.onNodeWithText(points(before + 7225)).assertExists()
        ui.onNodeWithText("+17,00 pkt").assertExists()
        ui.onNodeWithText("+55,25 pkt").assertExists()
    }
}
