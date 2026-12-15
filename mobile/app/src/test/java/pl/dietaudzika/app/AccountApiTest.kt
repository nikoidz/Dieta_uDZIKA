package pl.dietaudzika.app

import android.content.Context
import android.net.Uri
import io.mockk.coEvery
import io.mockk.coVerify
import io.mockk.every
import io.mockk.mockk
import java.io.ByteArrayOutputStream
import java.net.SocketTimeoutException
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.yield
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.SocketPolicy
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import pl.dietaudzika.app.core.AccountError
import pl.dietaudzika.app.core.LoadState
import pl.dietaudzika.app.core.accountMessage
import pl.dietaudzika.app.data.*
import pl.dietaudzika.app.domain.Confirmation
import pl.dietaudzika.app.domain.ConfirmationResult
import pl.dietaudzika.app.presentation.AccountRead
import pl.dietaudzika.app.presentation.ReadKey
import retrofit2.Retrofit

class AccountApiTest {
    @Test fun distinguishesHttpFailuresEmptyResponseAndNetworkTimeout() {
        MockWebServer().use { server ->
            val http = OkHttpClient.Builder().readTimeout(250, TimeUnit.MILLISECONDS).build()
            val api = Retrofit.Builder().baseUrl(server.url("/api/v1/")).client(http)
                .build().create(SessionApi::class.java)
            val transport = SessionTransport(api)
            val messages = mapOf(
                400 to "Sprawdź poprawność danych.",
                401 to "Sesja wygasła.",
                403 to "Brak dostępu",
                404 to "Wybrane dane są już niedostępne.",
                500 to "Serwer jest chwilowo niedostępny."
            )
            for ((status, message) in messages) {
                server.enqueue(MockResponse().setResponseCode(status))
                val error = assertThrows(AccountError::class.java) { transport.request("users/me") }
                assertEquals(status, error.status)
                assertTrue(accountMessage(error).startsWith(message))
            }
            server.enqueue(MockResponse().setResponseCode(204))
            assertEquals("", transport.request("auth/logout", JSONObject()))
            server.enqueue(MockResponse().setSocketPolicy(SocketPolicy.NO_RESPONSE))
            val timeout = assertThrows(SocketTimeoutException::class.java) { transport.request("users/me") }
            assertTrue(accountMessage(timeout).startsWith("Serwer nie odpowiedział na czas."))
        }
    }

    @Test fun retriesReadAfterConnectionFailureAndDiscardsOldSession() = runBlocking {
        val owner = MutableStateFlow<String?>("pierwsza-sesja")
        val previous = CompletableDeferred<String>()
        var retries = 0
        val read = AccountRead(this, owner) { login, _: Unit ->
            if (login == "pierwsza-sesja") previous.await()
            else if (retries++ == 0) throw java.net.ConnectException()
            else "wynik"
        }
        val first = ReadKey("pierwsza-sesja", "widok", Unit, 0)
        read.load(first)
        assertEquals(first to LoadState.Loading, read.state.value)
        yield()
        owner.value = "nowa-sesja"
        read.discardOtherSessions(owner.value)
        previous.complete("dane innego konta")
        assertNull(read.state.value)
        val second = first.copy(owner = "nowa-sesja")
        read.load(second)
        yield()
        val error = read.state.value?.second as LoadState.Failed
        assertTrue(error.message.startsWith("Brak połączenia"))
        read.load(second, retry = true)
        yield()
        assertEquals(second to LoadState.Data("wynik"), read.state.value)
    }

    @Test fun groupCancellationRetryReusesQuoteAndReadsDatesWhenPresent() = runBlocking {
        val session = mockk<AccountSession>()
        val path = "orders/o/cancel-days"
        val ticket = Confirmation(path, "wycena")
        val payload = JSONObject("""{"changes":[
            {"day_id":"d1","refund_units":500,"date":"2026-12-17"},
            {"day_id":"d2","refund_units":300}
        ]}""")
        coEvery { session.postForSession("klient", path, any(), ticket.quote) } returns payload
        val repository = RemoteSettlementRepository(session)
        val result = repository.confirm("klient", ticket) as ConfirmationResult.Accepted
        assertEquals(listOf("2026-12-17", ""), result.receipt.lines.map { it.date })
        assertEquals(listOf(500L, 300L), result.receipt.lines.map { it.refund })
        assertEquals(result, repository.confirm("klient", ticket))
        coVerify(exactly = 2) {
            session.postForSession("klient", path, match { it.getString("quote_id") == ticket.quote }, ticket.quote)
        }
    }

    @Test fun exportWritesUtf8CsvToSelectedDocument() = runBlocking {
        val uri = mockk<Uri>()
        val session = mockk<AccountSession>()
        val context = mockk<Context>()
        val file = ByteArrayOutputStream()
        val query = "from=2026-12-17&to=2026-12-19"
        val csv = "name,quantity,unit\r\nJaja kurze,3,szt.\r\nBorówka,1,kg\r\n"
        every { uri.scheme } returns "content"
        every { session.sessionId } returns MutableStateFlow("administrator")
        every { context.contentResolver.openOutputStream(uri, "wt") } returns file
        coEvery { session.requestForSession("administrator", "admin/ingredient-demand/export?$query") } returns csv

        RemoteAdminRepository(session, context).export("administrator", query, uri)

        assertArrayEquals(csv.toByteArray(Charsets.UTF_8), file.toByteArray())
    }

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
