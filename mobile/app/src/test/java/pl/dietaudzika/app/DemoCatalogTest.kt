package pl.dietaudzika.app

import pl.dietaudzika.app.demo.DemoCatalog

import org.junit.Assert.*
import org.junit.Test
import java.math.BigDecimal
import java.time.DayOfWeek
import java.time.LocalDate

class DemoCatalogTest {
    private val forest = DemoCatalog.diets.first()
    @Test fun catalogProvidesAllVariants() {
        assertEquals(8, DemoCatalog.diets.map { it.id }.distinct().size)
        val prices = DemoCatalog.diets.flatMap { diet -> DemoCatalog.calories.map { DemoCatalog.quote(diet, it, 1) } }
        assertEquals(56, prices.size)
        assertEquals(69, DemoCatalog.quote(forest, 1000, 1).daily)
        assertEquals(93, DemoCatalog.quote(forest, 2500, 1).daily)
    }
    @Test fun discountThresholds() {
        mapOf(1 to 0, 10 to 0, 11 to 5, 20 to 5, 21 to 10, 30 to 10, 31 to 15).forEach { (days, pct) ->
            assertEquals(pct, DemoCatalog.quote(forest, 2000, days).percent)
        }
    }
    @Test fun thirtyOneForestDays() {
        val quote = DemoCatalog.quote(forest, 2000, 31)
        assertEquals(85, quote.daily)
        assertEquals(BigDecimal("395.25"), quote.saving)
        assertEquals(BigDecimal("2239.75"), quote.total)
    }
    @Test fun tuesdayAllowsSaturday() {
        val tue = LocalDate.of(2026, 12, 1)
        assertFalse(DemoCatalog.available(tue.plusDays(3), tue, false))
        assertTrue(DemoCatalog.available(tue.plusDays(4), tue, false))
    }
    @Test fun automaticDatesSkipWeekendsAcrossYearBoundary() {
        val today = LocalDate.of(2026, 12, 15)
        val dates = DemoCatalog.dates(today, today, 31, true)
        assertEquals(LocalDate.of(2026, 12, 21), dates.first())
        assertEquals(31, dates.distinct().size)
        assertEquals(2027, dates.last().year)
        assertFalse(dates.any { it.dayOfWeek in setOf(DayOfWeek.SATURDAY, DayOfWeek.SUNDAY) })
    }
}
