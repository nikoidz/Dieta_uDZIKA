package pl.dietaudzika.app

import android.os.Bundle
import android.view.ViewGroup
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.ComponentActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import java.net.URI

internal fun demoPaymentPage(link: URI, apiOrigin: String): URI? {
    val path = link.rawPath ?: return null
    if (link.rawQuery != null || link.rawFragment != null || !path.matches(demoPaymentPath)) return null
    val origin = "${link.scheme}://${link.rawAuthority}"
    return when {
        apiOrigin == "http://10.0.2.2:8000" && origin == "http://127.0.0.1:8000" ->
            URI(apiOrigin + path)
        link.scheme == "https" && origin == apiOrigin -> link
        else -> null
    }
}

private val demoPaymentPath = Regex("/platnosc/demo/[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")

class DemoPaymentActivity : ComponentActivity() {
    private var browser: WebView? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val link = intent.dataString?.let { runCatching { URI(it) }.getOrNull() }
        val page = link?.let { demoPaymentPage(it, getString(R.string.api_origin)) }
        if (page == null) {
            finish()
            return
        }
        val resultPaths = setOf(page.rawPath, "${page.rawPath}/potwierdz", "${page.rawPath}/anuluj")
        val view = WebView(this)
        browser = view
        WindowInsetsControllerCompat(window, view).isAppearanceLightStatusBars = true
        view.settings.allowFileAccess = false
        view.settings.allowContentAccess = false
        view.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                if (request.isForMainFrame && request.url.toString() == "dietaudzika-demo://powrot") {
                    finish()
                    return true
                }
                val destination = request.url
                return !request.isForMainFrame || destination.scheme != page.scheme ||
                    destination.encodedAuthority != page.rawAuthority ||
                    destination.encodedQuery != null || destination.encodedFragment != null ||
                    destination.encodedPath !in resultPaths
            }
        }
        ViewCompat.setOnApplyWindowInsetsListener(view) { content, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars())
            content.setPadding(bars.left, bars.top, bars.right, bars.bottom)
            insets
        }
        setContentView(view)
        if (savedInstanceState == null || view.restoreState(savedInstanceState) == null) {
            view.loadUrl(page.toString())
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        browser?.saveState(outState)
    }

    override fun onDestroy() {
        browser?.let { view ->
            (view.parent as? ViewGroup)?.removeView(view)
            view.destroy()
        }
        browser = null
        super.onDestroy()
    }
}
