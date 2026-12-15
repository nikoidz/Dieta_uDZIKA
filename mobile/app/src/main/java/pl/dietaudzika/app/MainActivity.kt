package pl.dietaudzika.app

import android.content.Context
import android.content.Intent
import android.content.res.Configuration
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.runtime.*
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import dagger.hilt.android.AndroidEntryPoint
import javax.inject.Inject
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import pl.dietaudzika.app.core.polish
import pl.dietaudzika.app.data.AccountSession
import pl.dietaudzika.app.presentation.DietaApp
import pl.dietaudzika.app.presentation.renewalCode

@AndroidEntryPoint
class MainActivity : ComponentActivity() {
    @Inject internal lateinit var session: AccountSession
    private var renewal by mutableStateOf<String?>(null)

    private fun readRenewal(intent: Intent?): String? {
        val link = intent?.data ?: return null
        val origin = Uri.parse(getString(R.string.api_origin))
        return link.encodedFragment?.takeIf {
            intent.action == Intent.ACTION_VIEW && origin.scheme == "https" && link.scheme == "https" &&
                link.encodedAuthority == origin.encodedAuthority && link.encodedPath == "/przedluz-diete" &&
                link.encodedQuery == null && renewalCode.matches(it)
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        readRenewal(intent)?.let { setIntent(intent); renewal = it }
    }

    override fun attachBaseContext(newBase: Context) {
        val config = Configuration(newBase.resources.configuration).apply { setLocale(polish) }
        super.attachBaseContext(newBase.createConfigurationContext(config))
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                while (true) {
                    try { session.maintain() }
                    catch (e: CancellationException) { throw e }
                    catch (_: java.io.IOException) { /* Ponów po odzyskaniu połączenia. */ }
                    catch (_: java.security.GeneralSecurityException) { /* Magazyn może być zablokowany. */ }
                    catch (_: org.json.JSONException) { /* Zachowaj sesję po niepełnej odpowiedzi. */ }
                    delay(30_000)
                }
            }
        }
        renewal = readRenewal(intent)
        setContent { DietaApp(session, renewal) { renewal = null; intent.data = null } }
    }
}

