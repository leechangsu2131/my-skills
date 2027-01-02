plugins { id("com.android.application") }

android {
    namespace = "com.mystorybook.reader"
    compileSdk = 36
    defaultConfig {
        applicationId = "com.mystorybook.reader"
        minSdk = 29          // 갤럭시 노트9 = 안드로이드 10
        targetSdk = 34
        versionCode = 10
        versionName = "0.6.1"
        ndk { abiFilters += listOf("arm64-v8a", "x86_64") }   // 노트9 + PC 에뮬레이터
    }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    buildFeatures { viewBinding = true }
    lint { error += "NewApi"; disable += "GradleDependency" }   // app 만 본다. core 는 core/build.gradle.kts 가 막는다
    providers.gradleProperty("coverDir").orNull?.let { sourceSets.getByName("main").assets.srcDir(file(it)) }
}

dependencies {
    implementation(project(":core"))
    implementation("org.opencv:opencv:4.13.0")
    val camerax = "1.5.0"
    implementation("androidx.camera:camera-camera2:$camerax")
    implementation("androidx.camera:camera-lifecycle:$camerax")
    implementation("androidx.camera:camera-view:$camerax")
    implementation("androidx.activity:activity-ktx:1.10.1")
    implementation("androidx.appcompat:appcompat:1.7.1")
}
