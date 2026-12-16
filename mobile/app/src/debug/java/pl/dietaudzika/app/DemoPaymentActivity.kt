package pl.dietaudzika.app

import android.net.Uri
import android.os.Bundle
import android.view.ViewGroup
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.ComponentActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat

class DemoPaymentActivity : ComponentActivity() {
    private var browser: WebView? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val page = intent.data
        if (page == null || !isDemoPage(page)) {
            finish()
            return
        }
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
                return !request.isForMainFrame || !isDemoPage(request.url)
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

    private fun isDemoPage(uri: Uri): Boolean =
        uri.scheme == "http" && uri.encodedAuthority == "10.0.2.2:8000" &&
            uri.encodedQuery == null && uri.encodedFragment == null &&
            uri.encodedPath?.matches(demoPath) == true

    private companion object {
        val demoPath = Regex("/platnosc/demo/[0-9a-f-]{36}(/(potwierdz|anuluj))?")
    }
}
