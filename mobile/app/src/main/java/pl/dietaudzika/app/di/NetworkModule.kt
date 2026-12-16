package pl.dietaudzika.app.di

import android.content.Context
import com.squareup.moshi.Moshi
import com.squareup.moshi.kotlin.reflect.KotlinJsonAdapterFactory
import dagger.Binds
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.android.qualifiers.ApplicationContext
import dagger.hilt.components.SingletonComponent
import java.io.IOException
import java.util.concurrent.TimeUnit
import javax.inject.Singleton
import okhttp3.ConnectionPool
import okhttp3.OkHttpClient
import pl.dietaudzika.app.R
import pl.dietaudzika.app.data.CatalogApi
import pl.dietaudzika.app.data.RemoteCatalogRepository
import pl.dietaudzika.app.data.SessionApi
import pl.dietaudzika.app.domain.CatalogRepository
import retrofit2.Retrofit
import retrofit2.converter.moshi.MoshiConverterFactory

@Module
@InstallIn(SingletonComponent::class)
internal abstract class NetworkModule {
    @Binds abstract fun profile(implementation: pl.dietaudzika.app.data.RemoteProfileRepository): pl.dietaudzika.app.domain.ProfileRepository
    @Binds abstract fun admin(implementation: pl.dietaudzika.app.data.RemoteAdminRepository): pl.dietaudzika.app.domain.AdminRepository
    @Binds abstract fun settlements(implementation: pl.dietaudzika.app.data.RemoteSettlementRepository): pl.dietaudzika.app.domain.SettlementRepository
    @Binds abstract fun checkout(implementation: pl.dietaudzika.app.data.RemoteCheckoutRepository): pl.dietaudzika.app.domain.CheckoutRepository
    @Binds abstract fun history(implementation: pl.dietaudzika.app.data.RemoteHistoryRepository): pl.dietaudzika.app.domain.HistoryRepository
    @Binds abstract fun account(implementation: pl.dietaudzika.app.data.RemoteAccountRepository): pl.dietaudzika.app.domain.AccountRepository
    @Binds abstract fun catalog(implementation: RemoteCatalogRepository): CatalogRepository

    companion object {
        @Provides @Singleton
        fun retrofit(@ApplicationContext context: Context): Retrofit {
            val origin = context.getString(R.string.api_origin)
            // Brak konfiguracji wydania nie może powodować połączenia z zastępczym hostem.
            val base = (origin.ifBlank { "https://unconfigured.invalid" }) + "/api/v1/"
            val client = OkHttpClient.Builder()
                .connectTimeout(10, TimeUnit.SECONDS)
                .readTimeout(15, TimeUnit.SECONDS)
                .writeTimeout(15, TimeUnit.SECONDS)
                .followRedirects(false)
                .followSslRedirects(false)
                .retryOnConnectionFailure(false)
                .apply {
                    if (origin == "http://10.0.2.2:8000") {
                        // Proxy emulatora może utrzymać gniazdo po zamknięciu go przez lokalne API.
                        connectionPool(ConnectionPool(0, 1, TimeUnit.SECONDS))
                    }
                }
                .addInterceptor { chain ->
                    val request = chain.request()
                    if (origin.isBlank() || !request.url.toString().startsWith(base)) {
                        throw IOException("Adres poza skonfigurowanym API.")
                    }
                    chain.proceed(request)
                }.build()
            val moshi = Moshi.Builder().addLast(KotlinJsonAdapterFactory()).build()
            return Retrofit.Builder().baseUrl(base).client(client)
                .addConverterFactory(MoshiConverterFactory.create(moshi)).build()
        }

        @Provides fun sessionApi(retrofit: Retrofit): SessionApi = retrofit.create(SessionApi::class.java)
        @Provides fun catalogApi(retrofit: Retrofit): CatalogApi = retrofit.create(CatalogApi::class.java)
    }
}
