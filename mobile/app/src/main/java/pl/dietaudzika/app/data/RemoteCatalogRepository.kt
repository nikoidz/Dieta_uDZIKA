package pl.dietaudzika.app.data

import com.squareup.moshi.Json
import java.io.IOException
import javax.inject.Inject
import pl.dietaudzika.app.core.AccountError
import pl.dietaudzika.app.domain.*
import retrofit2.HttpException
import retrofit2.http.GET
import retrofit2.http.Path
import retrofit2.http.Query

internal data class DietDto(
    val id: String, val name: String, val description: String,
    @param:Json(name = "daily_from_grosz") val price: Long,
    @param:Json(name = "image_url") val image: String
)
internal data class CatalogPageDto(val items: List<DietDto>, @param:Json(name = "next_cursor") val next: String?)
internal data class DetailDto(
    val diet: DietDto, @param:Json(name = "full_description") val description: String,
    @param:Json(name = "sample_meals") val samples: List<String>,
    val allergens: List<String>, val ingredients: List<String>
)
internal data class VariantDto(val id: String, val kcal: Int, @param:Json(name = "daily_price_grosz") val price: Long)

// Publiczne ścieżki katalogu nie wymagają wysyłania tokenów klienta.
internal interface CatalogApi {
    @GET("diets?limit=100") suspend fun page(@Query("cursor") cursor: String?): CatalogPageDto
    @GET("diets/{id}") suspend fun details(@Path("id") id: String): DetailDto
    @GET("diets/{id}/variants") suspend fun variants(@Path("id") id: String): List<VariantDto>
}

internal class RemoteCatalogRepository @Inject constructor(private val api: CatalogApi) : CatalogRepository {
    private suspend fun <T> read(load: suspend () -> T): T = try {
        load()
    } catch (e: HttpException) {
        e.response()?.errorBody()?.close()
        throw AccountError(e.code())
    }

    override suspend fun diets(): List<CatalogDiet> = read {
        val result = mutableListOf<CatalogDiet>()
        val seen = mutableSetOf<String>()
        var cursor: String? = null
        do {
            val page = api.page(cursor)
            result += page.items.map { CatalogDiet(it.id, it.name, it.description, it.price, it.image) }
            cursor = page.next
            if (cursor != null && !seen.add(cursor)) throw IOException("Powtórzony kursor katalogu.")
        } while (cursor != null)
        result
    }

    override suspend fun details(id: String): CatalogDetails = read {
        val dto = api.details(id)
        val variants = api.variants(id).map { CatalogVariant(it.id, it.kcal, it.price) }
        CatalogDetails(dto.diet.name, dto.description, variants, dto.diet.image, dto.samples, dto.allergens, dto.ingredients)
    }
}
