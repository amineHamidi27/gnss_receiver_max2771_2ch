plugins {
    kotlin("jvm") version "2.0.20"
    application
}

val nativeSource = file("../android_app/elisesdr-android/app/src/main/cpp")
val nativeBuild = layout.buildDirectory.dir("native")
val jniIncludeRoot = providers.gradleProperty("jniIncludeRoot").orNull
val jniAwtLibrary = providers.gradleProperty("jniAwtLibrary").orNull
val jniJvmLibrary = providers.gradleProperty("jniJvmLibrary").orNull

tasks.register<Exec>("configureNative") {
    val args = mutableListOf(
        "cmake", "-S", nativeSource.absolutePath, "-B", nativeBuild.get().asFile.absolutePath,
        "-DCMAKE_BUILD_TYPE=Release",
    )
    if (jniIncludeRoot != null) {
        args += "-DJAVA_INCLUDE_PATH=$jniIncludeRoot/include"
        args += "-DJAVA_INCLUDE_PATH2=$jniIncludeRoot/include/linux"
        args += "-DJAVA_AWT_INCLUDE_PATH=$jniIncludeRoot/include"
    }
    if (jniAwtLibrary != null) args += "-DJAVA_AWT_LIBRARY=$jniAwtLibrary"
    if (jniJvmLibrary != null) args += "-DJAVA_JVM_LIBRARY=$jniJvmLibrary"
    commandLine(args)
    inputs.dir(nativeSource)
    outputs.file(nativeBuild.map { it.file("Makefile") })
}

tasks.register<Exec>("buildNative") {
    dependsOn("configureNative")
    commandLine("cmake", "--build", nativeBuild.get().asFile.absolutePath, "--target", "pocketsdr_jni", "--parallel")
    inputs.dir(nativeSource)
    outputs.file(nativeBuild.map { it.file("libpocketsdr_jni.so") })
}

tasks.register<Copy>("copyReceiverConfigs") {
    from("../android_app/elisesdr-android/app/src/main/assets/conf") {
        include("pocket_board*.conf")
    }
    into(layout.buildDirectory.dir("conf"))
}

application {
    mainClass.set("com.hamidi.pocketsdr.desktop.DesktopAppKt")
    applicationDistribution.from(nativeBuild) {
        include("libpocketsdr_jni.so")
        into("lib/native")
    }
    applicationDistribution.from(layout.buildDirectory.dir("conf")) {
        into("conf")
    }
    applicationDistribution.from("elisesdr-linux") {
        into("bin")
    }
}

tasks.named<JavaExec>("run") {
    dependsOn("buildNative", "copyReceiverConfigs")
    jvmArgs(
        "-Djava.library.path=${nativeBuild.get().asFile.absolutePath}",
        "-Delisesdr.confDir=${layout.buildDirectory.dir("conf").get().asFile.absolutePath}",
        "-Delisesdr.outputDir=${projectDir.absolutePath}/output",
    )
}

tasks.named("startScripts") {
    dependsOn("buildNative", "copyReceiverConfigs")
}
