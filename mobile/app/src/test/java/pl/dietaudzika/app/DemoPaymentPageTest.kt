package pl.dietaudzika.app

import java.net.URI
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class DemoPaymentPageTest {
    private val origin = "https://demo.example.org"
    private val path = "/platnosc/demo/059cf8bc-cb4a-4541-9064-96fb120589f5"

    @Test fun acceptsOnlyTheConfiguredHttpsPaymentPage() {
        val page = URI(origin + path)
        assertEquals(page, demoPaymentPage(page, origin))
        assertNull(demoPaymentPage(URI("https://other.example.org$path"), origin))
        assertNull(demoPaymentPage(URI("http://demo.example.org$path"), origin))
        assertNull(demoPaymentPage(URI("$origin$path/potwierdz"), origin))
        assertNull(demoPaymentPage(URI("$origin$path?redirect=other"), origin))
    }

    @Test fun mapsLoopbackOnlyForLocalEmulator() {
        val serverPage = URI("http://127.0.0.1:8000$path")
        val emulator = "http://10.0.2.2:8000"
        assertEquals(URI(emulator + path), demoPaymentPage(serverPage, emulator))
        assertNull(demoPaymentPage(serverPage, origin))
    }
}
