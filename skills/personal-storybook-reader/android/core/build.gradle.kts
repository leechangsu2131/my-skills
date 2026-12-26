plugins { id("org.jetbrains.kotlin.jvm") }

// 자바 8 에 있는 함수만 쓰게 막는다. 새 자바 함수(Stream.toList 등)는 PC 시험은 통과하고 노트9(안드로이드 10)에서만 멈추는데,
// 안드로이드 lint 는 이 모듈의 그런 실수를 잡지 못했다(2026-12-26 일부러 넣어 확인).
java { sourceCompatibility = JavaVersion.VERSION_1_8; targetCompatibility = JavaVersion.VERSION_1_8 }
kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_1_8)
        freeCompilerArgs.add("-Xjdk-release=1.8")
    }
}

dependencies {
    // 폰에서는 app 이 org.opencv:opencv(안드로이드용)를 넣는다. 여기 것은 PC 시험용이고 부르는 이름이 같다.
    compileOnly("org.openpnp:opencv:4.9.0-0")
    testImplementation("org.openpnp:opencv:4.9.0-0")
    testImplementation(kotlin("test-junit5"))
    testRuntimeOnly("org.junit.platform:junit-platform-launcher")
}

tasks.test {
    useJUnitPlatform()
    testLogging { events("passed", "failed", "skipped"); showStandardStreams = true }
}
