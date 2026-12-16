package pl.dietaudzika.app

import android.os.Build
import android.os.SystemClock
import androidx.test.platform.app.InstrumentationRegistry
import org.json.JSONObject
import org.junit.Assume.assumeTrue
import org.junit.Test
import pl.dietaudzika.app.data.SessionTransport
import pl.dietaudzika.app.di.NetworkModule

class LocalIdleConnectionAcceptanceTest {
    @Test fun firstRequestAfterIdleSucceeds() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        assumeTrue(InstrumentationRegistry.getArguments().getString("idleConnection") == "1")
        val context = instrumentation.targetContext
        check(context.getString(R.string.api_origin) == "http://10.0.2.2:8000")
        if (Build.VERSION.SDK_INT >= 37) {
            instrumentation.uiAutomation.grantRuntimePermission(
                context.packageName, android.Manifest.permission.ACCESS_LOCAL_NETWORK
            )
        }
        val retrofit = NetworkModule.retrofit(context)
        val transport = SessionTransport(NetworkModule.sessionApi(retrofit))
        repeat(3) { attempt ->
            if (attempt > 0) SystemClock.sleep(8_000)
            val diets = JSONObject(transport.request("diets?limit=1"))
            check(diets.getJSONArray("items").length() == 1)
        }
    }
}
