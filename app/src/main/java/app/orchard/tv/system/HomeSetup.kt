package app.orchard.tv.system

import android.app.role.RoleManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.provider.Settings
import app.orchard.tv.guard.HomeGuardService

/** Configuration state only: a resolved HOME is not proof that a physical remote honours it. */
object HomeSetup {
    enum class Home { Default, Overridden, NotDefault, Unknown }
    enum class Guard { Running, Waiting, Off }
    data class State(val home: Home, val guard: Guard)

    fun read(context: Context): State {
        val resolved = runCatching {
            context.packageManager.resolveActivity(
                Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME),
                PackageManager.MATCH_DEFAULT_ONLY,
            )?.activityInfo?.packageName
        }.getOrNull()
        val held = Build.VERSION.SDK_INT >= 29 && runCatching {
            context.getSystemService(RoleManager::class.java)?.isRoleHeld(RoleManager.ROLE_HOME) == true
        }.getOrDefault(false)
        val listed = runCatching {
            Settings.Secure.getString(context.contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES)
        }.getOrNull()
        val component = ComponentName(context, HomeGuardService::class.java)
        return State(
            classifyHome(context.packageName, resolved, held),
            classifyGuard(listed, component, HomeGuardService.isRunning),
        )
    }

    internal fun classifyHome(ownPackage: String, resolved: String?, roleHeld: Boolean): Home = when {
        resolved == ownPackage -> Home.Default
        resolved == null -> Home.Unknown
        roleHeld -> Home.Overridden
        else -> Home.NotDefault // Android's chooser is not a selected default.
    }

    internal fun classifyGuard(listed: String?, component: ComponentName, running: Boolean): Guard = when {
        running -> Guard.Running
        listed.orEmpty().split(':').any { ComponentName.unflattenFromString(it) == component } -> Guard.Waiting
        else -> Guard.Off
    }
}
