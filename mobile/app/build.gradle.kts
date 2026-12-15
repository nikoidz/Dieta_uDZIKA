import java.net.URI

plugins {
    alias(libs.plugins.android)
    alias(libs.plugins.compose)
    alias(libs.plugins.ksp)
    alias(libs.plugins.hilt)
}
android {
    namespace = "pl.dietaudzika.app"
    compileSdk = 37
    defaultConfig {
        applicationId = "pl.dietaudzika.app"
        minSdk = 26
        targetSdk = 37
        versionCode = 1
        versionName = "0.1"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }
    val apiOrigin = providers.gradleProperty("dietaApiOrigin").orNull?.trimEnd('/')
    if (apiOrigin != null) {
        val uri = URI(apiOrigin)
        require(uri.scheme == "https" && uri.host != null && uri.userInfo == null &&
                uri.rawPath.isNullOrEmpty() && uri.fragment == null && uri.query == null) {
            "dietaApiOrigin wymaga adresu HTTPS serwera, bez ścieżki."
        }
    }
    defaultConfig.manifestPlaceholders["passwordLinkHost"] = apiOrigin?.let { URI(it).host } ?: "reset.invalid"
    buildTypes {
        getByName("debug") { resValue("string", "api_origin", apiOrigin ?: "http://10.0.2.2:8000") }
        getByName("release") { resValue("string", "api_origin", apiOrigin ?: "") }
    }
    buildFeatures { compose = true; resValues = true }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}
dependencies {
    implementation(libs.hilt.android)
    ksp(libs.hilt.compiler)
    implementation(libs.hilt.compose)
    implementation(libs.navigation.compose)
    implementation(libs.lifecycle.compose)
    implementation(libs.retrofit.core)
    implementation(libs.retrofit.moshi)
    implementation(libs.moshi.kotlin)
    implementation(libs.okhttp)
    implementation(libs.coil.compose)
    implementation(libs.coil.okhttp)
    implementation(libs.datastore.preferences)
    implementation(platform(libs.compose.bom))
    implementation(libs.activity)
    implementation(libs.compose.material)
    implementation(libs.compose.icons)
    testImplementation(libs.junit)
    testImplementation(libs.mockwebserver)
    testImplementation(libs.mockk)
    testImplementation(libs.json.jvm)
    androidTestImplementation(platform(libs.compose.bom))
    androidTestImplementation(libs.compose.test)
    androidTestImplementation(libs.runner)
    androidTestImplementation(libs.espresso)
    debugImplementation(libs.compose.testManifest)
}
