plugins {
    id("com.android.application")
}

android {
    namespace = "it.giacomos.treemaps"
    compileSdk = 35

    defaultConfig {
        applicationId = "it.giacomos.treemaps"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "0.1"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    lint {
        // The SDK installed for this build is 35, and the libraries are the newest known to work with it.
        disable += listOf("OldTargetApi", "GradleDependency", "AndroidGradlePluginVersion")
        warningsAsErrors = true
    }

    androidResources {
        localeFilters += listOf("en", "it")
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.activity:activity-ktx:1.9.2")
    implementation("androidx.webkit:webkit:1.12.1")
    testImplementation("junit:junit:4.13.2")
}
