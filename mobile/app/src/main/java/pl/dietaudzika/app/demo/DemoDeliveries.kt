package pl.dietaudzika.app.demo

import android.content.Context
import android.util.AtomicFile
import java.io.File
import java.io.FileNotFoundException
import java.math.BigDecimal
import java.time.LocalDate
import org.json.JSONArray
import org.json.JSONObject
import pl.dietaudzika.app.core.warsawToday

internal data class DemoRefund(val delivery: LocalDate, val issued: LocalDate, val hundredths: Int, val newDietId: String? = null) {
    val expires: LocalDate get() = issued.plusYears(1)
    val isCancellation get() = newDietId == null
}

internal enum class DeliveryStatus(val label: String) {
    PLANNED("Zaplanowana"), LOCKED("Przyjęta do realizacji"), COMPLETED("Zakończona"), CANCELLED("Anulowana")
}

// Niezmienne dane przykładowego, opłaconego zamówienia w wersji 1 demonstracji.
internal data class DemoOrder(val first: LocalDate, val refunds: List<DemoRefund> = emptyList()) {
    val diet = DemoCatalog.diets.first { it.id == "forest" }
    val dates = List(31) { first.plusDays(it.toLong()) }
    val paidPerDelivery = 7225 // grosze po rabacie 15% od 85 zł

    fun dietOn(date: LocalDate): Diet {
        val id = refunds.lastOrNull { it.delivery == date && !it.isCancellation }?.newDietId ?: diet.id
        return DemoCatalog.diets.first { it.id == id }
    }

    fun settledPrice(date: LocalDate): Int =
        paidPerDelivery - refunds.filter { it.delivery == date && !it.isCancellation }.sumOf { it.hundredths }

    fun changePrice(target: Diet): Int {
        val quote = DemoCatalog.quote(target, 2000, dates.size)
        return quote.daily * (100 - quote.percent)
    }

    fun cheaperDiets(date: LocalDate) = DemoCatalog.diets.filter { changePrice(it) < settledPrice(date) }

    fun changeDiet(date: LocalDate, today: LocalDate, targetId: String): DemoOrder {
        if (date !in dates || status(date, today) != DeliveryStatus.PLANNED) return this
        val target = cheaperDiets(date).firstOrNull { it.id == targetId } ?: return this
        val difference = settledPrice(date) - changePrice(target)
        return copy(refunds = refunds + DemoRefund(date, today, difference, target.id))
    }

    fun status(date: LocalDate, today: LocalDate): DeliveryStatus {
        require(date in dates)
        return when {
            refunds.any { it.delivery == date && it.isCancellation } -> DeliveryStatus.CANCELLED
            date < today -> DeliveryStatus.COMPLETED
            !DemoCatalog.available(date, today, false) -> DeliveryStatus.LOCKED
            else -> DeliveryStatus.PLANNED
        }
    }

    fun cancel(date: LocalDate, today: LocalDate): DemoOrder {
        if (date !in dates || status(date, today) != DeliveryStatus.PLANNED) return this
        return copy(refunds = refunds + DemoRefund(date, today, settledPrice(date)))
    }

    fun balance(today: LocalDate) = refunds.filter { today < it.expires }.sumOf { it.hundredths }
}

internal fun points(hundredths: Int): String =
    BigDecimal.valueOf(hundredths.toLong(), 2).toPlainString().replace('.', ',') + " pkt"

internal data class DayUpdate(val order: DemoOrder, val applied: Boolean)

// Status dostawy i saldo wynikają z tego samego trwale zapisanego wpisu zwrotu.
internal class DemoOrderStore(context: Context) {
    private val file = AtomicFile(File(context.filesDir, "demo-order-v1.json"))

    fun load(today: LocalDate): DemoOrder = synchronized(lock) {
        val bytes = try {
            file.readFully()
        } catch (missing: FileNotFoundException) {
            if (file.baseFile.exists()) throw missing
            return@synchronized DemoOrder(today.minusDays(1)).also(::write)
        }
        val json = JSONObject(bytes.toString(Charsets.UTF_8))
        val array = json.getJSONArray("refunds")
        DemoOrder(LocalDate.parse(json.getString("first")), List(array.length()) { index ->
            val row = array.getJSONObject(index)
            val target = if (row.has("newDietId")) row.getString("newDietId") else null
            DemoRefund(LocalDate.parse(row.getString("delivery")), LocalDate.parse(row.getString("issued")), row.getInt("hundredths"), target)
        })
    }

    fun updateDay(date: LocalDate, expectedDiet: String, targetDiet: String?): DayUpdate = synchronized(lock) {
        val today = warsawToday()
        val current = load(today)
        if (current.dietOn(date).id != expectedDiet) return@synchronized DayUpdate(current, false)
        val updated = if (targetDiet == null) current.cancel(date, today) else current.changeDiet(date, today, targetDiet)
        if (updated !== current) write(updated)
        DayUpdate(updated, updated !== current)
    }

    private fun write(order: DemoOrder) {
        val rows = JSONArray()
        for (refund in order.refunds) rows.put(JSONObject().apply {
            put("delivery", refund.delivery.toString())
            put("issued", refund.issued.toString())
            put("hundredths", refund.hundredths)
            refund.newDietId?.let { put("newDietId", it) }
        })
        val json = JSONObject().put("first", order.first.toString()).put("refunds", rows)
        val stream = file.startWrite()
        try {
            stream.write(json.toString().toByteArray(Charsets.UTF_8))
            file.finishWrite(stream)
        } catch (error: Exception) {
            file.failWrite(stream)
            throw error
        }
    }

    private companion object { val lock = Any() }
}
