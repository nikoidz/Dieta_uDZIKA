package pl.dietaudzika.app.domain

import pl.dietaudzika.app.core.polish

internal data class AccountProfile(val name: String, val email: String, val verified: Boolean, val admin: Boolean,
                                   val firstName: String, val birthDate: String, val id: String)

internal data class PostalAddress(val label: String = "", val city: String = "", val postal: String = "",
    val street: String = "", val building: String = "", val apartment: String = "", val instructions: String = "") {
    val valid get() = label.isNotBlank() && city.isNotBlank() && building.isNotBlank() && postal.matches(Regex("[0-9]{2}-[0-9]{3}"))
    fun display() = listOf(street, building + if (apartment.isBlank()) "" else "/$apartment",
        "·", postal, city).filter { it.isNotBlank() }.joinToString(" ")
}

internal data class DeliveryRegion(val deliverable: Boolean, val city: String, val km: Double) {
    val distance get() = String.format(polish, "%.2f km", km)
}
internal data class SavedAddress(val id: String, val value: PostalAddress, val default: Boolean, val region: DeliveryRegion)

internal data class SelectableDay(val id: String, val date: String, val version: Int, val eligible: Boolean) {
    val selectionKey = "$id/$version"
}
