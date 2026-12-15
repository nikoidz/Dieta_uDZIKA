package pl.dietaudzika.app

import io.mockk.coEvery
import io.mockk.coVerify
import io.mockk.mockk
import kotlinx.coroutines.runBlocking
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import pl.dietaudzika.app.core.AccountError
import pl.dietaudzika.app.data.*
import retrofit2.Retrofit

class AccountApiTest {
    @Test fun confirmationCarriesKeyAndReturnsConflictFromApi() {
        MockWebServer().use { server ->
            val api = Retrofit.Builder().baseUrl(server.url("/api/v1/")).build().create(SessionApi::class.java)
            val transport = SessionTransport(api)
            server.enqueue(MockResponse().setResponseCode(409).setBody("""{"code":"QUOTE_EXPIRED","message":"Wycena wygasła."}"""))
            val error = assertThrows(AccountError::class.java) {
                transport.request("orders", JSONObject().put("quote_id", "wycena"), "sesja", idempotencyKey = "zakup")
            }
            val sent = server.takeRequest()
            assertEquals("POST", sent.method)
            assertEquals("/api/v1/orders", sent.path)
            assertEquals("Bearer sesja", sent.getHeader("Authorization"))
            assertEquals("zakup", sent.getHeader("Idempotency-Key"))
            assertEquals("wycena", JSONObject(sent.body.readUtf8()).getString("quote_id"))
            assertEquals(409, error.status)
            assertEquals("QUOTE_EXPIRED", error.code)
        }
    }

    @Test fun mapsChangedPortionByIdAndPreservesRedactedHistory() = runBlocking {
        val day = JSONObject("""{"id":"d","date":"2026-12-17","diet_id":"v","diet_name":"Klasyka","kcal":2000,
            "status":"SCHEDULED","paid_value_grosz":4900,"version":3,"can_modify":true,"can_cancel":true}""")
        val address = JSONObject("""{"city":"Warszawa","postal_code":"00-001","building":"3"}""")
        fun event(kind: String) = JSONObject().put("at", "2026-12-11T12:00:00Z").put("kind", kind)
            .put("before", day).put("after", day).put("refund_units", 0).put("surcharge_grosz", 0)
        fun meal(id: String, name: String, included: Boolean) = JSONObject().put("id", id)
            .put("included", included).put("meal", JSONObject().put("name", name))
        val unchanged = meal("1", "Zupa", true)
        val removed = event("REMOVE_MEAL")
            .put("previous_meals", JSONArray().put(unchanged).put(meal("2", "Sałatka", true)))
            .put("updated_meals", JSONArray().put(meal("2", "Sałatka", false)).put(unchanged))
        val history = JSONArray().put(removed).put(event("CHANGE_ADDRESS")).put(event("RESTORE_MEAL"))
        val payload = JSONObject().put("day", day).put("actual", JSONObject().put("kcal", 1700))
            .put("address", address).put("meals", JSONArray()).put("change_history", history)
        val session = mockk<AccountSession>()
        val path = "orders/o/days/d"
        coEvery { session.readForSession("klient", path) } returns payload
        val result = RemoteSettlementRepository(session).detail("klient", path).history
        assertEquals(listOf("Sałatka"), result[0].changedMeals)
        assertNull(result[1].beforeAddress)
        assertNull(result[1].afterAddress)
        assertTrue(result[2].changedMeals.isEmpty())
        coVerify(exactly = 1) { session.readForSession("klient", path) }
    }
}
