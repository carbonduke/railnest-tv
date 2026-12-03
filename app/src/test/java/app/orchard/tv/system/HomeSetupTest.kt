package app.orchard.tv.system

import android.content.ComponentName
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class HomeSetupTest {
    private val pkg = "com.carbonduke.railnesttv"
    private val service = ComponentName(pkg, "app.orchard.tv.guard.HomeGuardService")

    @Test fun chooserIsNotDefault() {
        assertEquals(HomeSetup.Home.NotDefault, HomeSetup.classifyHome(pkg, "android", false))
    }

    @Test fun savedRoleAndActualResolverAreSeparate() {
        assertEquals(HomeSetup.Home.Overridden,
            HomeSetup.classifyHome(pkg, "com.google.android.apps.tv.launcherx", true))
        assertEquals(HomeSetup.Home.Default, HomeSetup.classifyHome(pkg, pkg, false))
        assertEquals(HomeSetup.Home.Unknown, HomeSetup.classifyHome(pkg, null, true))
    }

    @Test fun enabledServiceIsNotNecessarilyRunning() {
        assertEquals(HomeSetup.Guard.Waiting,
            HomeSetup.classifyGuard("other.app/.Reader:${service.flattenToString()}", service, false))
        assertEquals(HomeSetup.Guard.Running, HomeSetup.classifyGuard(null, service, true))
    }

    @Test fun sameClassInAnotherPackageIsNotOurService() {
        assertEquals(HomeSetup.Guard.Off,
            HomeSetup.classifyGuard("other.app/app.orchard.tv.guard.HomeGuardService", service, false))
        assertEquals(HomeSetup.Guard.Off, HomeSetup.classifyGuard("null", service, false))
    }

    @Test fun shorthandComponentsAreNormalized() {
        val local = ComponentName("test.app", "test.app.Service")
        assertEquals(HomeSetup.Guard.Waiting, HomeSetup.classifyGuard("test.app/.Service", local, false))
    }
}
