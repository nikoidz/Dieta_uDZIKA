package pl.dietaudzika.app.presentation

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.compose.LifecycleResumeEffect
import pl.dietaudzika.app.R

@Composable
internal fun localApiReady(): Boolean {
    val context = LocalContext.current
    if (Build.VERSION.SDK_INT < 37 || context.getString(R.string.api_origin) != "http://10.0.2.2:8000") return true
    val permission = Manifest.permission.ACCESS_LOCAL_NETWORK
    fun granted() = context.checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED
    var allowed by remember { mutableStateOf(granted()) }
    val request = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { allowed = it }
    LifecycleResumeEffect(Unit) {
        allowed = granted()
        onPauseOrDispose { }
    }
    if (!allowed) {
        Text("Aby połączyć się z serwerem na komputerze, zezwól aplikacji na dostęp do sieci lokalnej.")
        Primary("Zezwól na połączenie") { request.launch(permission) }
        TextButton(onClick = {
            context.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:${context.packageName}")))
        }) { Text("Ustawienia uprawnień") }
    }
    return allowed
}
