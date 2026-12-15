package pl.dietaudzika.app.domain

internal data class CatalogDiet(val id: String, val name: String, val description: String, val price: Long, val image: String)
internal data class CatalogVariant(val id: String, val kcal: Int, val price: Long)
internal data class CatalogDetails(val name: String, val description: String, val variants: List<CatalogVariant>,
    val image: String, val samples: List<String>, val allergens: List<String>, val ingredients: List<String>)

internal interface CatalogRepository {
    suspend fun diets(): List<CatalogDiet>
    suspend fun details(id: String): CatalogDetails
}
