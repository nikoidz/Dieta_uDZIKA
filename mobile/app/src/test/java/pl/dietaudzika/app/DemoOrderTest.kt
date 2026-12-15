package pl.dietaudzika.app

import pl.dietaudzika.app.demo.DeliveryStatus
import pl.dietaudzika.app.demo.DemoCatalog
import pl.dietaudzika.app.demo.DemoOrder
import pl.dietaudzika.app.demo.deliveryMenus

import org.junit.Assert.*
import org.junit.Test
import java.time.LocalDate

class DemoOrderTest {
    private val today = LocalDate.of(2028, 2, 29)
    private val order = DemoOrder(today.minusDays(1))

    @Test fun downgradeAndCancellationReturnOnlyOriginalPayment() {
        val day = today.plusDays(4)
        val changed = order.changeDiet(day, today, "classic")
        assertEquals("classic", changed.dietOn(day).id)
        assertEquals("forest", changed.dietOn(day.plusDays(1)).id)
        assertEquals(1700, changed.balance(today))
        assertEquals(5525, changed.settledPrice(day))
        assertEquals(DeliveryStatus.PLANNED, changed.status(day, today))
        assertSame(changed, changed.changeDiet(day, today, "classic"))
        assertSame(changed, changed.changeDiet(day, today, "forest"))
        val cancelled = changed.cancel(day, today)
        assertEquals(listOf(1700, 5525), cancelled.refunds.map { it.hundredths })
        assertEquals(7225, cancelled.balance(today))
        assertSame(cancelled, cancelled.cancel(day, today))
        assertSame(cancelled, cancelled.changeDiet(day, today, "classic"))
    }

    @Test fun successiveDowngradesUseCurrentDayValueAndRespectCutoff() {
        val day = today.plusDays(4)
        assertSame(order, order.changeDiet(day, today.plusDays(1), "classic"))
        assertSame(order, order.changeDiet(day.plusMonths(1), today, "classic"))
        val middle = order.changeDiet(day, today, "strong")
        val lower = middle.changeDiet(day, today, "classic")
        assertEquals(listOf(850, 850), lower.refunds.map { it.hundredths })
        assertEquals(7225, lower.cancel(day, today).balance(today))
    }

    @Test fun everyDietHasFiveMatchingPortionsAtTwoThousandKcal() {
        for (diet in DemoCatalog.diets) {
            val portions = deliveryMenus.getValue(diet.id)
            assertEquals(diet.meals.size, portions.size)
            assertEquals(diet.name, 2000, portions.sumOf { it.kcal })
        }
    }

    @Test fun enforcesThreeFullDaysAndMembership() {
        assertEquals(DeliveryStatus.COMPLETED, order.status(today.minusDays(1), today))
        for (offset in 0L..3L) {
            val date = today.plusDays(offset)
            assertEquals(DeliveryStatus.LOCKED, order.status(date, today))
            assertSame(order, order.cancel(date, today))
        }
        assertSame(order, order.cancel(today.plusDays(31), today))
        assertEquals(DeliveryStatus.PLANNED, order.status(today.plusDays(4), today))
        assertSame(order, order.cancel(today.plusDays(4), today.plusDays(1)))
    }

    @Test fun refundIsNetOfDiscountAndIssuedOnce() {
        val date = today.plusDays(4)
        val updated = order.cancel(date, today)
        assertEquals(DeliveryStatus.CANCELLED, updated.status(date, today))
        assertEquals(7225, updated.balance(today))
        assertSame(updated, updated.cancel(date, today))
        assertEquals(14450, updated.cancel(date.plusDays(1), today).balance(today))
    }

    @Test fun refundExpiresOnAnniversaryAndHistoryRemains() {
        val updated = order.cancel(today.plusDays(5), today)
        val expiry = LocalDate.of(2029, 2, 28)
        assertEquals(expiry, updated.refunds.single().expires)
        assertEquals(7225, updated.balance(expiry.minusDays(1)))
        assertEquals(0, updated.balance(expiry))
        assertEquals(1, updated.refunds.size)
    }
}
