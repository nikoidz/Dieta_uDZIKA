package pl.dietaudzika.app.core

import java.math.BigDecimal
import java.text.NumberFormat
import java.time.LocalDate
import java.time.ZoneId
import java.util.Locale

val polish = Locale.forLanguageTag("pl-PL")
fun money(n: Number): String = NumberFormat.getCurrencyInstance(polish).format(n)

internal fun formattedPrice(grosz: Long): String = money(BigDecimal.valueOf(grosz, 2))
internal fun formattedPoints(units: Long): String = BigDecimal.valueOf(units, 2).toPlainString().replace('.', ',') + " pkt"

internal fun warsawToday(): LocalDate = LocalDate.now(ZoneId.of("Europe/Warsaw"))
