plugins { id("com.android.application"); id("org.jetbrains.kotlin.android") }
android {
    namespace = "com.ceconnection.aoa"
    compileSdk = 34
    defaultConfig {
        applicationId = "com.ceconnection.aoa"
        minSdk = 33
        targetSdk = 34
        versionCode = 13
        versionName = "0.1.12-AOA"
    }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    kotlinOptions { jvmTarget = "17" }
    signingConfigs { getByName("debug") { storeFile = rootProject.file("../../android/.user-home/debug.keystore") } }
}
dependencies {
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")
    implementation("com.google.zxing:core:3.5.3")
}
