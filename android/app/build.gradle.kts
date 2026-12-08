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
        versionCode = 1
        versionName = "0.1.0-local"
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
