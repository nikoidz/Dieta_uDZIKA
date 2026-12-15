package pl.dietaudzika.app.data

import android.content.Context
import android.os.SystemClock
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import dagger.hilt.android.qualifiers.ApplicationContext
import java.io.IOException
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import org.json.JSONObject
import pl.dietaudzika.app.R
import pl.dietaudzika.app.core.AccountError
import pl.dietaudzika.app.domain.AccountProfile

private class TokenVault(context: Context, private val origin: String) {
    private val prefs = context.getSharedPreferences("account_session", Context.MODE_PRIVATE)
    private val alias = "dieta_udzika_session_v1"
    private val pendingKey = "logout:$origin"
    fun present() = prefs.contains(origin)
    fun pendingLogout() = prefs.contains(pendingKey)

    fun removeInvalidKey() {
        KeyStore.getInstance("AndroidKeyStore").apply { load(null); deleteEntry(alias) }
    }

    private fun key(): SecretKey {
        val keys = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (keys.getKey(alias, null) as? SecretKey)?.let { return it }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(KeyGenParameterSpec.Builder(alias,
            KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
        return generator.generateKey()
    }

    fun save(token: String) {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key())
        cipher.updateAAD(origin.toByteArray(Charsets.UTF_8))
        val blob = cipher.iv + cipher.doFinal(token.toByteArray(Charsets.UTF_8))
        if (!prefs.edit().putString(origin, Base64.encodeToString(blob, Base64.NO_WRAP)).commit()) throw IOException()
    }

    fun read(pending: Boolean): String {
        val encoded = prefs.getString(if (pending) pendingKey else origin, null) ?: throw AccountError(401)
        val blob = Base64.decode(encoded, Base64.NO_WRAP)
        require(blob.size > 28)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, blob, 0, 12))
        cipher.updateAAD(origin.toByteArray(Charsets.UTF_8))
        return String(cipher.doFinal(blob, 12, blob.size - 12), Charsets.UTF_8)
    }

    fun stageLogout() {
        val encrypted = prefs.getString(origin, null) ?: return
        if (!prefs.edit().putString(pendingKey, encrypted).remove(origin).commit()) throw IOException()
    }

    fun clear(pending: Boolean = false) {
        if (!prefs.edit().remove(if (pending) pendingKey else origin).commit()) throw IOException()
    }
}

@Singleton
internal class AccountSession @Inject constructor(
    @ApplicationContext context: Context,
    private val transport: SessionTransport
) {
    val origin = context.getString(R.string.api_origin)
    private val vault = TokenVault(context, origin)
    private val mutex = Mutex()
    // Identyfikator istnieje tylko w pamięci, nie jest tokenem i nie zmienia się przy odnowieniu.
    private val loginId = MutableStateFlow(if (vault.present()) java.util.UUID.randomUUID().toString() else null)
    val sessionId = loginId.asStateFlow()
    private val expired = MutableStateFlow(false)
    val sessionExpired = expired.asStateFlow()
    private var access = ""
    private var renewAt = 0L

    private fun accept(raw: String, login: Boolean = false) {
        val pair = JSONObject(raw)
        val bearer = pair.getString("access_token")
        val ttl = pair.getLong("expires_in")
        vault.save(pair.getString("refresh_token"))
        access = bearer
        renewAt = SystemClock.elapsedRealtime() + (ttl - 30).coerceAtLeast(0) * 1000
        if (login) {
            expired.value = false
            loginId.value = java.util.UUID.randomUUID().toString()
        }
    }

    private fun clear(sessionExpired: Boolean = false) {
        expired.value = sessionExpired
        access = ""
        renewAt = 0
        loginId.value = null
        vault.clear()
    }

    private fun refreshBody(pending: Boolean = false): JSONObject {
        val token = try {
            vault.read(pending)
        } catch (_: android.security.keystore.KeyPermanentlyInvalidatedException) {
            vault.removeInvalidKey()
            if (pending) vault.clear(true) else clear(sessionExpired = true)
            throw AccountError(401)
        } catch (_: javax.crypto.AEADBadTagException) {
            if (pending) vault.clear(true) else clear(sessionExpired = true)
            throw AccountError(401)
        } catch (_: IllegalArgumentException) {
            if (pending) vault.clear(true) else clear(sessionExpired = true)
            throw AccountError(401)
        }
        return JSONObject().put("refresh_token", token)
    }

    private fun renew(force: Boolean = false) {
        if (loginId.value == null) throw AccountError(401)
        if (!force && access.isNotEmpty() && SystemClock.elapsedRealtime() < renewAt) return
        try {
            accept(transport.request("auth/refresh", refreshBody()))
        } catch (e: AccountError) {
            if (e.status == 401 && loginId.value != null) clear(sessionExpired = true)
            throw e
        }
    }

    suspend fun login(email: String, password: String) = withContext(Dispatchers.IO) {
        mutex.withLock {
            finishLogout()
            accept(transport.request("auth/login", JSONObject().put("email", email.trim()).put("password", password)), login = true)
        }
    }

    suspend fun maintain() = withContext(Dispatchers.IO) {
        mutex.withLock {
            finishLogout()
            if (loginId.value != null) renew()
        }
    }

    // Wywołujący utrzymuje mutex przez odnowienie tokena i operację na koncie.
    private fun authorized(path: String, body: JSONObject? = null, method: String = if (body == null) "GET" else "POST",
                           idempotencyKey: String? = null): String {
        renew()
        try { return transport.request(path, body, access, method, idempotencyKey) }
        catch (e: AccountError) { if (e.status != 401) throw e }
        renew(force = true)
        try { return transport.request(path, body, access, method, idempotencyKey) }
        catch (e: AccountError) {
            if (e.status == 401 && loginId.value != null) clear(sessionExpired = true)
            throw e
        }
    }

    suspend fun deleteAccount(owner: String, password: String) = withContext(Dispatchers.IO) {
        mutex.withLock {
            if (owner != loginId.value) throw AccountError(401)
            authorized("users/me", JSONObject().put("current_password", password), "DELETE")
            clear()
        }
    }

    suspend fun changePassword(owner: String, current: String, replacement: String) = withContext(Dispatchers.IO) {
        mutex.withLock {
            if (owner != loginId.value) throw AccountError(401)
            authorized("users/me/change-password", JSONObject().put("current_password", current).put("new_password", replacement))
            clear()
        }
    }

    suspend fun requestEmailChange(owner: String, newEmail: String, password: String) = withContext(Dispatchers.IO) {
        mutex.withLock {
            if (owner != loginId.value) throw AccountError(401)
            authorized("users/me/change-email", JSONObject().put("new_email", newEmail.trim()).put("current_password", password))
        }
    }

    suspend fun confirmEmailChange(owner: String, token: String) = withContext(Dispatchers.IO) {
        mutex.withLock {
            if (owner != loginId.value) throw AccountError(401)
            authorized("users/me/confirm-email-change", JSONObject().put("token", token))
            clear()
        }
    }

    suspend fun requestPasswordReset(email: String) = withContext(Dispatchers.IO) {
        transport.request("auth/forgot-password", JSONObject().put("email", email.trim()))
    }

    suspend fun resetPassword(token: String, replacement: String) = withContext(Dispatchers.IO) {
        transport.request("auth/reset-password", JSONObject().put("token", token).put("new_password", replacement))
    }

    suspend fun requestForSession(owner: String, path: String, method: String = "GET",
                                  body: JSONObject? = null): String = withContext(Dispatchers.IO) {
        mutex.withLock {
            if (owner != loginId.value) throw AccountError(401)
            authorized(path, body, method)
        }
    }

    suspend fun readForSession(owner: String, path: String): JSONObject = withContext(Dispatchers.IO) {
        mutex.withLock {
            if (owner != loginId.value) throw AccountError(401)
            JSONObject(authorized(path))
        }
    }

    suspend fun profile(owner: String = sessionId.value ?: throw AccountError(401)): AccountProfile {
        val user = readForSession(owner, "users/me")
        return AccountProfile(user.getString("first_name") + " " + user.getString("last_name"),
            user.getString("email"), user.getBoolean("email_verified"), user.getString("role") == "ADMIN",
            user.getString("first_name"), user.getString("birth_date"), user.getString("id"))
    }

    suspend fun postForSession(owner: String, path: String, body: JSONObject? = null,
                               key: String? = null): JSONObject = withContext(Dispatchers.IO) {
        mutex.withLock {
            if (owner != loginId.value) throw AccountError(401)
            JSONObject(authorized(path, body, "POST", idempotencyKey = key))
        }
    }

    private fun finishLogout() {
        if (!vault.pendingLogout()) return
        transport.request("auth/logout", refreshBody(pending = true))
        vault.clear(pending = true)
    }

    suspend fun logout(): Boolean = withContext(Dispatchers.IO) {
        mutex.withLock {
            vault.stageLogout()
            expired.value = false
            access = ""
            renewAt = 0
            loginId.value = null
            try { finishLogout(); true }
            catch (_: IOException) { false }
        }
    }

    suspend fun postAccountRequest(action: String, body: JSONObject): Int = withContext(Dispatchers.IO) {
        transport.postAccount(action, body)
    }
}
