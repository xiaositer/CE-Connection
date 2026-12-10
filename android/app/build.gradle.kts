plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}
android {
    namespace = "com.ceconnection.capture"
    compileSdk = 34
    defaultConfig {
        applicationId = "com.ceconnection.capture"
        minSdk = 33
        targetSdk = 34
        versionCode = 3
        versionName = "0.3.0-M1"
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    signingConfigs.getByName("debug") {
        storeFile = rootProject.file(".user-home/debug.keystore")
    }
}
dependencies {
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")
    implementation("com.google.zxing:core:3.5.3")
}
