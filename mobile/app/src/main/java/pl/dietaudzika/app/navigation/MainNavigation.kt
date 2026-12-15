package pl.dietaudzika.app.navigation

import androidx.compose.animation.EnterTransition
import androidx.compose.animation.ExitTransition
import androidx.compose.runtime.*
import androidx.lifecycle.viewmodel.compose.LocalViewModelStoreOwner
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import kotlinx.coroutines.flow.first

private const val MAIN_GRAPH = "main"

enum class Page { START, DIETS, PLANNER, WALLET, PROFILE, DETAIL, OPTIONS, DATES, ADDRESS, SUMMARY, SAVED, DELIVERY, REGISTER,
    HELP, ACCOUNT_DIETS, ACCOUNT_CALENDAR, HISTORY, HISTORY_ORDER, HISTORY_DAY, CANCEL_DAYS, MODIFY_DAYS, RENEWAL, ACCOUNT_WALLET, ADMIN_ORDERS, ADMIN_ORDER, ADMIN_CUSTOMERS, ADMIN_CUSTOMER, KITCHEN, PRODUCTION, ADMIN_DELIVERIES, ADMIN_PAYMENTS }

private val adminPages = setOf(Page.ADMIN_ORDERS, Page.ADMIN_ORDER, Page.ADMIN_CUSTOMERS, Page.ADMIN_CUSTOMER,
    Page.KITCHEN, Page.PRODUCTION, Page.ADMIN_DELIVERIES, Page.ADMIN_PAYMENTS)
private val customerTabs = setOf(Page.ACCOUNT_WALLET, Page.ACCOUNT_CALENDAR, Page.ACCOUNT_DIETS)
private val guestPages = setOf(Page.START, Page.PROFILE, Page.REGISTER, Page.HELP)
private val demoPages = guestPages + setOf(Page.DIETS, Page.PLANNER, Page.WALLET, Page.DETAIL, Page.OPTIONS,
    Page.DATES, Page.ADDRESS, Page.SUMMARY, Page.SAVED, Page.DELIVERY)
private val sharedPages = setOf(Page.START, Page.PROFILE, Page.HELP)
private val customerPages = setOf(Page.HISTORY, Page.HISTORY_ORDER, Page.HISTORY_DAY, Page.CANCEL_DAYS, Page.MODIFY_DAYS)

internal fun Page.allowed(signed: Boolean, demo: Boolean, admin: Boolean, customer: Boolean): Boolean = when {
    !signed -> this in (if (demo) demoPages else guestPages)
    this in sharedPages -> true
    admin -> this in adminPages
    this in customerTabs || this in customerPages -> customer
    else -> this == Page.DIETS || this == Page.RENEWAL
}

internal class MainNavigator(val controller: NavHostController) {
    suspend fun awaitGraph() {
        if (controller.currentDestination == null) controller.currentBackStackEntryFlow.first()
    }

    // Ekran powrotu zależy od miejsca otwarcia dostawy lub zamówienia.
    // Nie zostawiamy w stosie potwierdzonych formularzy ani zakończonych płatności.
    fun open(target: Page) {
        if (controller.currentDestination?.route == target.name) return
        controller.navigate(target.name) {
            popUpTo(MAIN_GRAPH) { inclusive = false }
            launchSingleTop = true
        }
    }

    @Composable
    fun current(): Page {
        val entry by controller.currentBackStackEntryAsState()
        return entry?.destination?.route?.let(Page::valueOf) ?: Page.START
    }
}

@Composable
internal fun rememberMainNavigator(): MainNavigator {
    val controller = rememberNavController()
    return remember(controller) { MainNavigator(controller) }
}

@Composable
internal fun MainNavigation(navigator: MainNavigator, visible: Page, content: @Composable (Page) -> Unit) {
    val active by rememberUpdatedState(visible)
    val render by rememberUpdatedState(content)
    val activityOwner = checkNotNull(LocalViewModelStoreOwner.current)
    NavHost(navController = navigator.controller, route = MAIN_GRAPH, startDestination = Page.START.name,
        enterTransition = { EnterTransition.None }, exitTransition = { ExitTransition.None }) {
        Page.entries.forEach { destination ->
            composable(destination.name) {
                if (destination == active) {
                    // Wylogowanie usuwa graf sesji, a komunikat musi dotrzeć do ekranu logowania.
                    if (destination == Page.PROFILE) {
                        CompositionLocalProvider(LocalViewModelStoreOwner provides activityOwner) { render(destination) }
                    } else render(destination)
                }
            }
        }
    }
}
