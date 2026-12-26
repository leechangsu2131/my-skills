pluginManagement {
    repositories { google(); mavenCentral(); gradlePluginPortal() }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories { google(); mavenCentral() }
}
rootProject.name = "storybook-reader"
include(":core")
// 안드로이드 개발 도구가 없는 곳(웹 작업자 등)에서는 -PcoreOnly 로 core 만 시험한다.
if (!providers.gradleProperty("coreOnly").isPresent) include(":app")
