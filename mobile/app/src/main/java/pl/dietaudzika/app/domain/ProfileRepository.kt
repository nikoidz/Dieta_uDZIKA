package pl.dietaudzika.app.domain

internal interface ProfileRepository {
    suspend fun register(email: String, first: String, last: String, birth: String, password: String, consent: Boolean): Int
    suspend fun resend(email: String): Int
    suspend fun verify(token: String): Int
    suspend fun forgot(email: String)
    suspend fun reset(token: String, password: String)
    suspend fun change(owner: String, current: String, password: String)
    suspend fun requestEmail(owner: String, email: String, password: String)
    suspend fun confirmEmail(owner: String, token: String)
    suspend fun delete(owner: String, password: String)
    suspend fun validate(owner: String, address: PostalAddress): DeliveryRegion
    suspend fun save(owner: String, id: String?, address: PostalAddress)
    suspend fun setDefault(owner: String, id: String)
    suspend fun remove(owner: String, id: String)
}
