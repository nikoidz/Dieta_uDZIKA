package pl.dietaudzika.app.data

import java.io.IOException
import javax.inject.Inject
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.ResponseBody
import org.json.JSONObject
import pl.dietaudzika.app.core.AccountError
import retrofit2.Call
import retrofit2.http.*

internal interface SessionApi {
    @GET fun get(@Url path: String, @HeaderMap headers: Map<String, String>): Call<ResponseBody>
    @POST fun post(@Url path: String, @HeaderMap headers: Map<String, String>, @Body body: RequestBody): Call<ResponseBody>
    @PUT fun put(@Url path: String, @HeaderMap headers: Map<String, String>, @Body body: RequestBody): Call<ResponseBody>
    @DELETE fun delete(@Url path: String, @HeaderMap headers: Map<String, String>): Call<ResponseBody>
    @HTTP(method = "DELETE", hasBody = true)
    fun deleteWithBody(@Url path: String, @HeaderMap headers: Map<String, String>, @Body body: RequestBody): Call<ResponseBody>
}

// Wywołania wykonuje AccountSession na Dispatchers.IO. Odnowienie i zapis tokenu pozostają pod jednym mutexem.
internal class SessionTransport @Inject constructor(private val api: SessionApi) {
    fun postAccount(action: String, body: JSONObject): Int {
        val payload = body.toString().toRequestBody("application/json; charset=utf-8".toMediaType())
        val response = api.post("auth/$action", emptyMap(), payload).execute()
        response.body()?.close()
        response.errorBody()?.close()
        return response.code()
    }

    fun request(path: String, body: JSONObject? = null, access: String? = null,
                method: String = if (body == null) "GET" else "POST", idempotencyKey: String? = null): String {
        val headers = buildMap {
            if (access != null) put("Authorization", "Bearer $access")
            if (idempotencyKey != null) put("Idempotency-Key", idempotencyKey)
        }
        val payload = body?.toString()?.toRequestBody("application/json; charset=utf-8".toMediaType())
        val call = when (method) {
            "GET" -> api.get(path, headers)
            "POST" -> api.post(path, headers, payload ?: ByteArray(0).toRequestBody())
            "PUT" -> api.put(path, headers, payload ?: throw IOException())
            "DELETE" -> if (payload == null) api.delete(path, headers) else api.deleteWithBody(path, headers, payload)
            else -> throw IOException("Nieobsługiwana metoda.")
        }
        val response = call.execute()
        if (!response.isSuccessful) {
            val error = response.errorBody()?.use {
                if (response.code() in setOf(409, 422, 429, 503)) {
                    try { JSONObject(it.string()) } catch (_: org.json.JSONException) { null }
                } else null
            }
            throw AccountError(response.code(), error?.optString("code"), error?.optString("message"))
        }
        return response.body()?.use { it.string() }.orEmpty()
    }
}
