package pl.dietaudzika.app.navigation

import android.net.Uri
import androidx.compose.foundation.layout.*
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.ui.unit.dp
import androidx.navigation.NavType
import androidx.navigation.compose.*
import androidx.navigation.navArgument
import pl.dietaudzika.app.presentation.CatalogList
import pl.dietaudzika.app.presentation.Heading

@Composable
internal fun CatalogNavigation(initial: String?, detail: @Composable (String) -> Unit) {
    val nav = rememberNavController()
    val start = remember(initial) { initial?.let { "diet/" + Uri.encode(it) } ?: "list" }
    NavHost(navController = nav, startDestination = start) {
        composable("list") {
            Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
                Heading("Wybierz dietę")
                CatalogList(select = { nav.navigate("diet/" + Uri.encode(it)) { launchSingleTop = true } })
            }
        }
        composable("diet/{dietId}", arguments = listOf(navArgument("dietId") { type = NavType.StringType })) { entry ->
            val id = checkNotNull(entry.arguments?.getString("dietId"))
            Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
                TextButton(onClick = {
                    if (!nav.popBackStack("list", false)) {
                        nav.navigate("list") { popUpTo("diet/{dietId}") { inclusive = true } }
                    }
                }) { Text("Wszystkie diety") }
                detail(id)
            }
        }
    }
}
