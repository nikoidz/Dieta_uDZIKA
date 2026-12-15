package pl.dietaudzika.app

import pl.dietaudzika.app.core.warsawToday
import pl.dietaudzika.app.demo.DeliveryStatus
import pl.dietaudzika.app.demo.DemoOrderStore

import android.content.ContextWrapper
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class OrderStorageTest {
    @get:Rule val temp = TemporaryFolder()

    @Test fun oldRefundSurvivesUpgradeAndStaleConfirmationDoesNotCancelChangedDiet() {
        val ctx = object : ContextWrapper(InstrumentationRegistry.getInstrumentation().targetContext) {
            override fun getFilesDir(): File = temp.root
        }
        val today = warsawToday()
        val day = today.plusDays(5)
        File(temp.root, "demo-order-v1.json").writeText(
            """{"first":"$today","refunds":[{"delivery":"$today","issued":"${today.minusDays(4)}","hundredths":7225}]}"""
        )
        val store = DemoOrderStore(ctx)
        val saved = store.updateDay(day, "forest", "classic")
        assertTrue(saved.applied)
        assertEquals(DeliveryStatus.CANCELLED, saved.order.status(today, today))
        val reopened = DemoOrderStore(ctx)
        assertFalse(reopened.updateDay(day, "forest", null).applied)
        assertEquals(DeliveryStatus.PLANNED, reopened.load(today).status(day, today))
        assertTrue(reopened.updateDay(day, "classic", null).applied)
        assertFalse(reopened.updateDay(day, "classic", null).applied)
        assertEquals(listOf(7225, 1700, 5525), store.load(today).refunds.map { it.hundredths })
    }
}
