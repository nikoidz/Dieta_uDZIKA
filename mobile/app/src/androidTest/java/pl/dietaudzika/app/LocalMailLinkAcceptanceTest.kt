package pl.dietaudzika.app

import android.annotation.SuppressLint
import android.net.Uri
import android.os.Build
import android.os.SystemClock
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import org.json.JSONObject
import org.junit.Assume.assumeTrue
import org.junit.Test

class LocalMailLinkAcceptanceTest {
    @SuppressLint("SetJavaScriptEnabled")
    @Test fun accountAndRenewalWebPagesFromMailpit() {
        val arguments = InstrumentationRegistry.getArguments()
        val verification = arguments.getString("verifyLink")
        val reset = arguments.getString("resetLink")
        val password = arguments.getString("resetPassword")
        assumeTrue("Wymaga jednorazowego API z Mailpit", verification != null && reset != null && password != null)

        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            lateinit var browser: WebView
            scenario.onActivity { activity ->
                if (Build.VERSION.SDK_INT >= 37) {
                    InstrumentationRegistry.getInstrumentation().uiAutomation.grantRuntimePermission(
                        activity.packageName, android.Manifest.permission.ACCESS_LOCAL_NETWORK
                    )
                }
                check(activity.getString(R.string.api_origin) == "http://10.0.2.2:8000")
                browser = WebView(activity).apply {
                    settings.javaScriptEnabled = true
                    settings.allowFileAccess = false
                    settings.allowContentAccess = false
                    webViewClient = object : WebViewClient() {
                        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean =
                            request.url.scheme != "http" || request.url.encodedAuthority != "10.0.2.2:8000"
                    }
                }
                activity.setContentView(browser)
            }
            fun load(messageUrl: String, path: String) {
                val link = Uri.parse(messageUrl)
                check(link.scheme == "http" && link.encodedAuthority == "127.0.0.1:8000")
                check(link.encodedPath == path && link.encodedQuery == null)
                val emulatorUrl = link.buildUpon().encodedAuthority("10.0.2.2:8000").build()
                scenario.onActivity {
                    // Nawigacja przez pustą stronę także przy ponownym użyciu tego samego linku.
                    browser.loadUrl("about:blank")
                }
                await(scenario, browser, "location.href === 'about:blank'", "pusta karta")
                scenario.onActivity { browser.loadUrl(emulatorUrl.toString()) }
            }
            fun awaitStatus(text: String) {
                val condition = "document.getElementById('status')?.textContent.includes(${JSONObject.quote(text)})"
                await(scenario, browser, condition, text)
            }
            try {
                load(requireNotNull(verification), "/potwierdz-email")
                val readyVerify = "document.getElementById('confirm')?.disabled === false && !location.hash"
                await(scenario, browser, readyVerify, "przycisk potwierdzenia adresu")
                evaluate(scenario, browser, "document.getElementById('confirm').click()")
                awaitStatus("Adres potwierdzony. Twoje konto jest aktywne.")
                load(verification, "/potwierdz-email")
                await(scenario, browser, readyVerify, "ponownie otwarty link potwierdzający")
                evaluate(scenario, browser, "document.getElementById('confirm').click()")
                awaitStatus("Link jest nieważny, został już użyty lub wygasł.")

                val readyReset = "document.getElementById('reset')?.hidden === false && !location.hash"
                val enterPassword = """
                    document.getElementById('password').value = ${JSONObject.quote(requireNotNull(password))};
                    document.getElementById('repeat').value = document.getElementById('password').value;
                    document.querySelector('#reset button').click();
                """.trimIndent()
                load(requireNotNull(reset), "/reset-hasla")
                await(scenario, browser, readyReset, "formularz nowego hasła")
                evaluate(scenario, browser, enterPassword)
                awaitStatus("Hasło zostało zmienione.")
                load(reset, "/reset-hasla")
                await(scenario, browser, readyReset, "ponownie otwarty formularz nowego hasła")
                evaluate(scenario, browser, enterPassword)
                awaitStatus("Link jest nieważny, został już użyty lub wygasł.")

                fun checkCode(argument: String, path: String, field: String, panel: String) {
                    val url = requireNotNull(arguments.getString(argument))
                    val token = JSONObject.quote(requireNotNull(Uri.parse(url).encodedFragment))
                    load(url, path)
                    await(scenario, browser, """
                        !location.hash && document.getElementById('$panel')?.hidden === false &&
                        document.getElementById('$field')?.value === $token
                    """.trimIndent(), "kod na stronie $path")
                }
                checkCode("emailChangeLink", "/zmiana-email", "code", "instructions")
                checkCode("renewalLink", "/przedluz-diete", "token", "code")
            } finally {
                scenario.onActivity {
                    (browser.parent as? android.view.ViewGroup)?.removeView(browser)
                    browser.destroy()
                }
            }
        }
    }

    private fun evaluate(scenario: ActivityScenario<MainActivity>, browser: WebView, js: String): String? {
        val finished = CountDownLatch(1)
        var result: String? = null
        scenario.onActivity {
            browser.evaluateJavascript(js) {
                result = it
                finished.countDown()
            }
        }
        check(finished.await(5, TimeUnit.SECONDS)) { "WebView nie wykonał testu strony." }
        return result
    }

    private fun await(scenario: ActivityScenario<MainActivity>, browser: WebView, condition: String, label: String) {
        val deadline = SystemClock.elapsedRealtime() + 15_000
        do {
            if (evaluate(scenario, browser, condition) == "true") return
            SystemClock.sleep(100)
        } while (SystemClock.elapsedRealtime() < deadline)
        error("Nie wyświetlono oczekiwanego stanu strony: $label")
    }
}
