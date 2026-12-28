pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
        // Weckwort (Issue #11): Bibliothek und Modell direkt aus den GitHub-Releases von sherpa-onnx.
        // Die Pruefsummen stehen in app/build.gradle.kts.
        exclusiveContent {
            forRepository {
                ivy {
                    name = "sherpaOnnxReleases"
                    url = uri("https://github.com/k2-fsa/sherpa-onnx/releases/download")
                    patternLayout {
                        artifact("v[revision]/[module]-[revision].[ext]")
                        artifact("[revision]/[module].[ext]")
                    }
                    metadataSources { artifact() }
                }
            }
            filter { includeGroup("k2-fsa.sherpa-onnx") }
        }
    }
}

rootProject.name = "HeyAgent"
include(":app")
