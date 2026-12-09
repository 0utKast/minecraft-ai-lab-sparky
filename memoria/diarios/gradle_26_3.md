# Diario Episódico — `gradle_26_3` (Mods_Minecraft (S.P.A.R.K.Y.))

Descubrimientos técnicos verificados y trampas semánticas del ámbito `gradle_26_3`.

---

## [MC-EP-001] Toolchain Fabric Loom y cambios de API unobfuscated en Minecraft 26.3 (Java 25)
- **Estado:** `VERIFIED`
- **Fecha:** `2026-12-07`
- **Ámbito:** `gradle_26_3`
- **Entorno / Herramientas:** `Windows 11, Eclipse Temurin JDK 25.0.5.1, Gradle 9.8.2, Fabric Loom 1.19.7, Minecraft 26.3 unobfuscated, Fabric Loader 0.20.1, Fabric API 0.169.0+26.3`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Errores de compilacion o configuracion Gradle al crear mods de Fabric para Minecraft 26.3 usando plantillas antiguas de 1.21.x.
- **Trampa Semántica (Hipótesis Descartadas):** Asumir firmas clasicas de 1.20/1.21 (mappings Yarn, modImplementation, remapJar, ResourceKey.location(), Level.getDayTime(), Entity.setInvulnerable(), Entity.getTags(), EntityType.ALLAY, Player.drop(ItemStack, boolean)) rompe compilacion en Minecraft 26.3 unobfuscated.
- **Causa Raíz:** A partir de Minecraft 26.1/26.3 el bytecode de Java Edition es no ofuscado y Mojang refactorizo varias APIs de clase/metodo respecto a 1.21.x (incluyendo el salto a Java 25, cambio de EntityType a EntityTypes para constantes de entidades y metodos nuevos en Entity/ServerLevel/Player).
- **Solución Determinista:** En build.gradle usar plugin net.fabricmc.fabric-loom 1.19-SNAPSHOT sin bloque mappings ni modImplementation ni remapJar (usar implementation y java toolchain 25). En codigo Java contra 26.3 verificar firmas con javap: ResourceKey#identifier(), ServerLevel#getOverworldClockTime(), Entity#setPermanentlyInvulnerable(boolean), Entity#entityTags(), EntityTypes.ALLAY, ServerPlayer#spawnAtLocation(ServerLevel, ItemStack), ServerPlayer#sendOverlayMessage(Component), UseItemCallback -> InteractionResult.
- **Evidencia de Verificación (Provenance):** Compilado sparky-mc-0.2.0.jar con exit_code 0 (BUILD SUCCESSFUL in 7s) tras validar cada firma con javap sobre minecraft-26.3-client.jar y probado Sparky 0.1 en vivo en Prism Launcher (latest.log sin errores).
