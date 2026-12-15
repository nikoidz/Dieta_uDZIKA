package pl.dietaudzika.app.data

import android.net.Uri
import javax.inject.Inject
import org.json.JSONObject
import pl.dietaudzika.app.domain.PostalAddress
import pl.dietaudzika.app.domain.ProfileRepository

internal class RemoteProfileRepository @Inject constructor(private val session: AccountSession) : ProfileRepository {
    override suspend fun register(email: String, first: String, last: String, birth: String, password: String, consent: Boolean) =
        session.postAccountRequest("register", JSONObject().put("email", email.trim()).put("first_name", first.trim())
            .put("last_name", last.trim()).put("birth_date", birth).put("password", password).put("accepted_demo_terms", consent))
    override suspend fun resend(email: String) =
        session.postAccountRequest("resend-verification", JSONObject().put("email", email.trim()))
    override suspend fun verify(token: String) =
        session.postAccountRequest("verify-email", JSONObject().put("token", token))
    override suspend fun forgot(email: String) { session.requestPasswordReset(email) }
    override suspend fun reset(token: String, password: String) { session.resetPassword(token, password) }
    override suspend fun change(owner: String, current: String, password: String) {
        session.changePassword(owner, current, password)
    }
    override suspend fun requestEmail(owner: String, email: String, password: String) {
        session.requestEmailChange(owner, email, password)
    }
    override suspend fun confirmEmail(owner: String, token: String) { session.confirmEmailChange(owner, token) }
    override suspend fun delete(owner: String, password: String) { session.deleteAccount(owner, password) }
    override suspend fun validate(owner: String, address: PostalAddress) =
        region(session.postForSession(owner, "addresses/validate", address.body()))
    override suspend fun save(owner: String, id: String?, address: PostalAddress) {
        if (id == null) session.requestForSession(owner, "addresses", "POST", address.body())
        else session.requestForSession(owner, "addresses/${Uri.encode(id)}", "PUT", address.body())
    }
    override suspend fun setDefault(owner: String, id: String) {
        session.requestForSession(owner, "addresses/${Uri.encode(id)}/set-default", "POST")
    }
    override suspend fun remove(owner: String, id: String) {
        session.requestForSession(owner, "addresses/${Uri.encode(id)}", "DELETE")
    }
}
