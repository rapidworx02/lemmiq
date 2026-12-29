/* V21311_RELEASE */
/* V21310_PREDICT_Q */
/* V2138_COMBINED */
/* V2137_NOTIFICATIONS_CRICKET */
/* V21362_REFERRAL_LINKS */
/* V21361_NAV_TRANSFER_SCHEDULE */
/* V21360_CREATOR_UX */
/* V21356_STUDIO_DELETE */
/* V21354_CREATOR_AUTOPUBLISH */
import org.jetbrains.kotlin.gradle.dsl.JvmTarget
import java.util.Properties

val lemmiqLocalProperties = Properties().apply {
    val file = rootProject.file("local.properties")
    if (file.exists()) file.inputStream().use { load(it) }
}
val lemmiqReleaseProperties = Properties().apply {
    val file = rootProject.file("keystore.properties")
    if (file.exists()) file.inputStream().use { load(it) }
}

fun releaseValue(propertyName:String, envName:String):String? =
    lemmiqReleaseProperties.getProperty(propertyName)?.trim()?.takeIf { it.isNotEmpty() }
        ?: System.getenv(envName)?.trim()?.takeIf { it.isNotEmpty() }

val releaseStorePath = releaseValue("storeFile", "LEMMIQ_UPLOAD_STORE_FILE")
val releaseStorePassword = releaseValue("storePassword", "LEMMIQ_UPLOAD_STORE_PASSWORD")
val releaseKeyAlias = releaseValue("keyAlias", "LEMMIQ_UPLOAD_KEY_ALIAS")
val releaseKeyPassword = releaseValue("keyPassword", "LEMMIQ_UPLOAD_KEY_PASSWORD")
val releaseSigningConfigured =
    releaseStorePath != null &&
    releaseStorePassword != null &&
    releaseKeyAlias != null &&
    releaseKeyPassword != null &&
    rootProject.file(releaseStorePath).exists()

val lemmiqFirebaseConfigured = file("google-services.json").exists()
val lemmiqApiBaseUrl = (
    System.getenv("LEMMIQ_API_BASE_URL")
        ?: lemmiqLocalProperties.getProperty("lemmiq.apiBaseUrl", "https://lemmiq-api.onrender.com")
    ).trim().trimEnd('/')

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.plugin.compose")
}

// google-services.json is deliberately not committed.
// Add android/app/google-services.json locally, or let the release workflow restore it from a GitHub secret.
if (lemmiqFirebaseConfigured) {
    apply(plugin = "com.google.gms.google-services")
}

android {
    namespace="com.lemmiq.app"
    compileSdk=37

    defaultConfig {
        applicationId="com.lemmiq.app"
        manifestPlaceholders["appLabel"] = "LEMMIQ"
        minSdk=26
        targetSdk=37
        versionCode=120
        versionName="6.1.1"
        buildConfigField("String", "API_BASE_URL", "\"${lemmiqApiBaseUrl}\"")
        buildConfigField("boolean", "FCM_CONFIGURED", lemmiqFirebaseConfigured.toString())
    }

    signingConfigs {
        create("release") {
            if (releaseSigningConfigured) {
                storeFile = rootProject.file(releaseStorePath!!)
                storePassword = releaseStorePassword
                keyAlias = releaseKeyAlias
                keyPassword = releaseKeyPassword
            }
        }
    }

    buildTypes {
        getByName("debug") {
            versionNameSuffix = "-debug"
        }
        // Separate, non-debuggable test companion. Never replace the store app or its signing identity.
        if (System.getenv("LEMMIQ_BUILD_COMPANION") == "true" && !lemmiqFirebaseConfigured) {
            create("publicBeta") {
                applicationIdSuffix = ".lifebeta"
                versionNameSuffix = "-beta"
                isDebuggable = false
                manifestPlaceholders["appLabel"] = "LEMMIQ V6"
                signingConfig = signingConfigs.getByName("debug")
                matchingFallbacks += listOf("release")
            }
        }
        getByName("release") {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
            if (releaseSigningConfigured) {
                signingConfig = signingConfigs.getByName("release")
            }
        }
    }

    buildFeatures { compose=true; buildConfig=true }
    compileOptions {
        sourceCompatibility=JavaVersion.VERSION_17
        targetCompatibility=JavaVersion.VERSION_17
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}

dependencies {
    implementation("androidx.browser:browser:1.10.0")
    val composeBom=platform("androidx.compose:compose-bom:2026.08.00")
    implementation(composeBom)
    implementation("androidx.core:core-ktx:1.18.0")
    implementation("androidx.activity:activity-compose:1.13.0")
    implementation("androidx.fragment:fragment-ktx:1.9.1")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.10.0")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.10.0")
    implementation("androidx.navigation:navigation-compose:2.10.0")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.foundation:foundation")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("com.squareup.okhttp3:okhttp:5.1.0")
    implementation("com.google.code.gson:gson:2.13.1")
    implementation(platform("com.google.firebase:firebase-bom:34.18.0"))
    implementation("com.google.firebase:firebase-messaging")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.10.2")
    implementation("io.livekit:livekit-android:2.30.0")
    implementation("io.livekit:livekit-android-compose-components:2.4.2")
    implementation("io.coil-kt:coil-compose:2.7.0")
    debugImplementation("androidx.compose.ui:ui-tooling")
}
// V21318_MEDIA_INSTALLED
// V300_INSTALLED
// V301_INSTALLED
// V302_INSTALLED
// V303_INSTALLED
// V304_INSTALLED

// Pin the shipped Shield client to this APK. API calls still target the configured LEMMIQ origin.
val bundleShield by tasks.registering(Sync::class) {
    from(rootProject.file("../backend/web")) {
        include("life/**","meet/**","brand-icon.png","shield/**","safe5.js","icon-192.png")
    }
    into(layout.buildDirectory.dir("shieldAssets/web"))
}
android.sourceSets["main"].assets.srcDir(layout.buildDirectory.dir("shieldAssets").get().asFile)
tasks.named("preBuild").configure { dependsOn(bundleShield) }
