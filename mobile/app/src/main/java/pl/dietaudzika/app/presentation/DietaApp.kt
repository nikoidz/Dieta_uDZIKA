package pl.dietaudzika.app.presentation

import androidx.activity.compose.BackHandler
import androidx.activity.compose.LocalActivity
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.tween
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.automirrored.outlined.ReceiptLong
import androidx.compose.material.icons.outlined.*
import androidx.compose.material3.*
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.*
import androidx.core.view.WindowCompat
import java.time.LocalDate
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import pl.dietaudzika.app.R
import pl.dietaudzika.app.core.money
import pl.dietaudzika.app.core.polish
import pl.dietaudzika.app.core.warsawToday
import pl.dietaudzika.app.data.AccountSession
import pl.dietaudzika.app.demo.DeliveryStatus
import pl.dietaudzika.app.demo.DemoCatalog
import pl.dietaudzika.app.demo.DemoOrder
import pl.dietaudzika.app.demo.DemoOrderStore
import pl.dietaudzika.app.demo.Diet
import pl.dietaudzika.app.demo.Draft
import pl.dietaudzika.app.demo.DraftStore
import pl.dietaudzika.app.navigation.*

private val forest = Color(0xFF294B36)
private val cream = Color(0xFFF7F4EC)
private val ink = Color(0xFF202A23)
internal val dayTheme = lightColorScheme(primary = forest, onPrimary = Color.White, onPrimaryContainer = ink, background = cream, surface = cream,
    surfaceVariant = Color(0xFFE5E9DD), onSurfaceVariant = Color(0xFF465247), onBackground = ink, onSurface = ink,
    secondary = Color(0xFF805721), outline = Color(0xFF7A8076), primaryContainer = Color(0xFFDDE8D8))
internal val nightTheme = darkColorScheme(primary = Color(0xFFB1D3AE), onPrimary = Color(0xFF101C24), onPrimaryContainer = Color(0xFFEEEDE4), background = Color(0xFF101C24),
    surface = Color(0xFF101C24), surfaceVariant = Color(0xFF203238), onSurface = Color(0xFFEEEDE4),
    secondary = Color(0xFFDFB16B), primaryContainer = Color(0xFF304C49))

private data class Tab(val page: Page, val label: String, val icon: ImageVector)
private val tabs = listOf(Tab(Page.START, "Start", Icons.Outlined.Home),
    Tab(Page.DIETS, "Diety", Icons.Outlined.RestaurantMenu), Tab(Page.PLANNER, "Kalendarz", Icons.Outlined.DateRange),
    Tab(Page.WALLET, "Punkty", Icons.Outlined.Savings), Tab(Page.PROFILE, "Profil", Icons.Outlined.Person))

@Composable
internal fun DietaApp(session: AccountSession, renewal: String? = null, clearRenewal: () -> Unit = {}) {
    val login by session.sessionId.collectAsState()
    var previousSigned by rememberSaveable { mutableStateOf(false) }
    key(login) {
        SessionContent(session, login != null, previousSigned, { previousSigned = it }, renewal, clearRenewal)
    }
}

@Composable
private fun SessionContent(session: AccountSession, signed: Boolean, previousSigned: Boolean,
                           rememberSigned: (Boolean) -> Unit, renewal: String?, clearRenewal: () -> Unit) {
    val context = LocalContext.current
    val store = remember { DraftStore(context) }
    val theme by remember(context) { context.themeChoices() }.collectAsState("Systemowy")
    val snackbar = remember { SnackbarHostState() }
    var demo by rememberSaveable { mutableStateOf(false) }
    val inDemo = !signed && demo
    val dark = theme == "Nocny" || (theme == "Systemowy" && isSystemInDarkTheme())
    val window = LocalActivity.current?.window
    LaunchedEffect(window, dark) {
        if (window != null) {
            val bars = WindowCompat.getInsetsController(window, window.decorView)
            bars.isAppearanceLightStatusBars = !dark
            bars.isAppearanceLightNavigationBars = !dark
        }
    }
    var saved by remember(inDemo) { mutableStateOf(if (inDemo) store.saved else null) }
    var draft by rememberSaveable(inDemo, stateSaver = Draft.saver) { mutableStateOf(if (saved == null) Draft() else Draft.read(saved)) }
    val navigator = rememberMainNavigator()
    val page = navigator.current()
    fun navigate(target: Page) = navigator.open(target)
    var admin by rememberSaveable(signed) { mutableStateOf(false) }
    var walletOwner by rememberSaveable(signed) { mutableStateOf<String?>(null) }
    val adminListState = key(signed) { rememberSaveableStateHolder() }
    var adminOrderOrigin by rememberSaveable(signed) { mutableStateOf(Page.ADMIN_ORDERS) }
    var adminCustomerId by rememberSaveable(signed) { mutableStateOf("") }
    var adminOrderId by rememberSaveable(signed) { mutableStateOf("") }
    var linkReceipt by rememberSaveable(signed) { mutableStateOf<String?>(null) }
    var promotionId by rememberSaveable { mutableStateOf<String?>(null) }
    var initialDiet by rememberSaveable { mutableStateOf<String?>(null) }
    var canEstimate by rememberSaveable { mutableStateOf(false) }
    var historyOrder by rememberSaveable { mutableStateOf("") }
    var historyDay by rememberSaveable { mutableStateOf("") }
    var batchOrderNumber by rememberSaveable { mutableStateOf("") }
    var batchOrigin by rememberSaveable { mutableStateOf(Page.HISTORY_ORDER) }
    var dayOrigin by rememberSaveable { mutableStateOf(Page.START) }
    var catalogOrigin by rememberSaveable { mutableStateOf(Page.START) }
    var registrationOrigin by rememberSaveable { mutableStateOf(Page.PROFILE) }
    val calendarState = key(walletOwner) { rememberSaveableStateHolder() }
    var initialVariant by rememberSaveable { mutableStateOf<String?>(null) }
    var initialDays by rememberSaveable { mutableIntStateOf(1) }
    LaunchedEffect(signed, renewal) {
        navigator.awaitGraph()
        if (signed != previousSigned) {
            demo = false
            admin = false
            walletOwner = null
            navigate(if (signed) Page.START else Page.PROFILE)
            promotionId = null
            initialDiet = null
            canEstimate = false
            rememberSigned(signed)
        }
        if (renewal != null) navigate(if (signed) Page.RENEWAL else Page.PROFILE)
    }
    var origin by rememberSaveable { mutableStateOf(Page.START) }
    var query by rememberSaveable { mutableStateOf("") }
    var today by remember { mutableStateOf(warsawToday()) }
    val orders = remember { lazy { DemoOrderStore(context.applicationContext) } }
    val scope = rememberCoroutineScope()
    var order by remember { mutableStateOf<DemoOrder?>(null) }
    var selectedDay by rememberSaveable { mutableStateOf<Long?>(null) }
    var loadingAttempt by remember { mutableIntStateOf(0) }
    var saving by remember { mutableStateOf(false) }
    var orderError by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(loadingAttempt, inDemo) {
        if (!inDemo) {
            order = null
            return@LaunchedEffect
        }
        orderError = null
        try {
            order = withContext(Dispatchers.IO) { orders.value.load(warsawToday()) }
        } catch (e: CancellationException) { throw e }
        catch (e: Exception) { orderError = "Nie udało się odczytać przykładowego zamówienia." }
    }
    LaunchedEffect(inDemo) {
        while (inDemo) {
            today = warsawToday()
            delay(15_000)
        }
    }
    LaunchedEffect(today, draft, inDemo) {
        if (inDemo) draft.dates = draft.dates.filter { DemoCatalog.available(it, today, draft.skipWeekends) }
    }
    fun groupDays(order: String, number: String, target: Page) {
        historyOrder = order
        batchOrderNumber = number
        batchOrigin = page
        navigate(target)
    }
    fun back() {
        if (page == Page.RENEWAL) clearRenewal()
        navigate(when (page) {
            Page.DETAIL -> origin
            Page.OPTIONS -> Page.DETAIL
            Page.DATES -> Page.OPTIONS
            Page.ADDRESS -> Page.DATES
            Page.SUMMARY -> Page.ADDRESS
            Page.DELIVERY -> Page.PLANNER
            Page.REGISTER -> registrationOrigin
            Page.HELP -> Page.PROFILE
            Page.DIETS -> if (signed) catalogOrigin else Page.START
            Page.HISTORY_DAY -> dayOrigin
            Page.ADMIN_CUSTOMER -> Page.ADMIN_CUSTOMERS
            Page.ADMIN_ORDER -> adminOrderOrigin
            Page.HISTORY_ORDER -> Page.HISTORY
            Page.CANCEL_DAYS, Page.MODIFY_DAYS -> batchOrigin
            else -> Page.START
        })
    }
    fun openDiet(diet: Diet) {
        origin = page
        draft.dietId = diet.id
        navigate(Page.DETAIL)
    }
    fun openCustomerDiet(id: String?) {
        initialDiet = id
        initialVariant = null
        initialDays = 1
        linkReceipt = null
        promotionId = null
        canEstimate = true
        catalogOrigin = Page.ACCOUNT_DIETS
        navigate(Page.DIETS)
    }
    BackHandler(enabled = page != Page.START || inDemo) {
        if (page == Page.START) demo = false else back()
    }
    val allowed = page.allowed(signed, inDemo, admin, walletOwner != null)
    val visiblePage = when {
        signed != previousSigned -> if (signed) Page.START else Page.PROFILE
        !allowed -> Page.START
        else -> page
    }
    LaunchedEffect(page, allowed, previousSigned) {
        navigator.awaitGraph()
        if (!allowed && signed == previousSigned) navigate(Page.START)
    }
    val visibleTabs = if (signed) buildList {
        add(tabs.first())
        if (admin) {
            add(Tab(Page.ADMIN_ORDERS, "Zamówienia", Icons.AutoMirrored.Outlined.ReceiptLong))
            add(Tab(Page.ADMIN_CUSTOMERS, "Klienci", Icons.Outlined.People))
        } else if (walletOwner != null) {
            add(Tab(Page.ACCOUNT_DIETS, "Diety", Icons.Outlined.RestaurantMenu))
            add(Tab(Page.ACCOUNT_CALENDAR, "Kalendarz", Icons.Outlined.DateRange))
            add(Tab(Page.ACCOUNT_WALLET, "Punkty", Icons.Outlined.Savings))
        }
        add(tabs.last())
    } else if (inDemo) tabs else emptyList()
    val isTab = visibleTabs.any { it.page == visiblePage } && (signed || visiblePage != Page.PROFILE)
    MaterialTheme(colorScheme = if (dark) nightTheme else dayTheme) {
        Scaffold(containerColor = MaterialTheme.colorScheme.background,
            snackbarHost = { SnackbarHost(snackbar) },
            topBar = {
                Column(Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surface).statusBarsPadding()) {
                    Row(Modifier.fillMaxWidth().heightIn(min = 62.dp).padding(horizontal = 14.dp), verticalAlignment = Alignment.CenterVertically) {
                        if (!isTab && visiblePage != Page.START) IconButton(onClick = { back() }) { Icon(Icons.AutoMirrored.Outlined.ArrowBack, "Wstecz") }
                        Image(painterResource(if (dark) R.drawable.dzik_noc else R.drawable.dzik), null, Modifier.size(35.dp))
                        Spacer(Modifier.width(8.dp))
                        Text("Dieta Udzika", fontFamily = FontFamily.Serif, fontSize = 21.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                        if (inDemo && page != Page.REGISTER && page != Page.PROFILE) Text("Wersja demo", color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.labelMedium)
                    }
                    HorizontalDivider(color = MaterialTheme.colorScheme.outline.copy(alpha = .24f))
                }
            },
            bottomBar = {
                if (isTab) NavigationBar(containerColor = MaterialTheme.colorScheme.surface) {
                    visibleTabs.forEach { tab ->
                        val largeText = LocalDensity.current.fontScale >= 1.3f
                        val compact = tab.label == "Kalendarz" && largeText
                        val space = Modifier.weight(if (largeText && tab.page == Page.ADMIN_ORDERS) 1.7f else 1f)
                        NavigationBarItem(selected = visiblePage == tab.page, onClick = { navigate(tab.page) },
                            modifier = if (compact) space.semantics { contentDescription = tab.label } else space,
                            icon = { Icon(tab.icon, null) }, label = { Text(if (compact) "Daty" else tab.label, fontSize = 11.sp) })
                    }
                }
            }
        ) { padding ->
            MainNavigation(navigator, visiblePage) { destination ->
                key(inDemo) {
                    RefreshablePage(destination, padding) { refresh, loaded ->
                        Column(Modifier.fillMaxSize().imePadding().verticalScroll(rememberScrollState())
                            .wrapContentWidth(Alignment.CenterHorizontally).widthIn(max = 680.dp).fillMaxWidth()
                            .padding(horizontal = 20.dp, vertical = 18.dp),
                            verticalArrangement = Arrangement.spacedBy(14.dp)) {
                            if ((signed || destination == Page.PROFILE || destination == Page.REGISTER) && !localApiReady()) return@Column
                            if (!signed && renewal != null && visiblePage == Page.PROFILE) Text("Zaloguj się na konto, na które wysłaliśmy ofertę przedłużenia.")
                            when (destination) {
                                Page.HELP -> HelpScreen(dark)
                                Page.ACCOUNT_DIETS -> {
                                    Heading("Diety")
                                    CatalogList(::openCustomerDiet, refresh, loaded)
                                }
                                Page.ACCOUNT_CALENDAR -> calendarState.SaveableStateProvider("calendar") {
                                    AccountCalendar(refresh, loaded, browse = { navigate(Page.ACCOUNT_DIETS) },
                                        history = { navigate(Page.HISTORY) }) { orderId, dayId ->
                                        historyOrder = orderId
                                        historyDay = dayId
                                        dayOrigin = Page.ACCOUNT_CALENDAR
                                        navigate(Page.HISTORY_DAY)
                                    }
                                }
                                Page.START -> if (signed) AccountHome(session, profile = { navigate(Page.PROFILE) },
                                    history = { navigate(Page.HISTORY) },
                                    production = { navigate(Page.PRODUCTION) },
                                    kitchen = { navigate(Page.KITCHEN) },
                                    adminCustomers = { adminListState.removeState("customers"); navigate(Page.ADMIN_CUSTOMERS) },
                                    payments = { adminListState.removeState("payments"); navigate(Page.ADMIN_PAYMENTS) },
                                    deliveries = { adminListState.removeState("deliveries"); navigate(Page.ADMIN_DELIVERIES) },
                                    adminOrders = { adminListState.removeState("orders"); navigate(Page.ADMIN_ORDERS) },
                                    onAccount = { account ->
                                        admin = account.admin && account.verified
                                        walletOwner = account.id.takeIf { account.verified && !account.admin }
                                    }, wallet = { navigate(Page.ACCOUNT_WALLET) },
                                    renewal = { navigate(Page.RENEWAL) },
                                    cancelDays = { order, number -> groupDays(order, number, Page.CANCEL_DAYS) },
                                    modifyDays = { order, number -> groupDays(order, number, Page.MODIFY_DAYS) },
                                    openDay = { order, day -> historyOrder = order; historyDay = day; dayOrigin = Page.START; navigate(Page.HISTORY_DAY) },
                                    catalog = { diet, offer, verified ->
                                        initialVariant = null; initialDays = 1
                                        catalogOrigin = Page.START; initialDiet = diet; linkReceipt = null; promotionId = offer; canEstimate = verified; navigate(Page.DIETS)
                                    }) else if (!inDemo) {
                                    Welcome(dark, login = { navigate(Page.PROFILE) },
                                        register = { registrationOrigin = Page.START; navigate(Page.REGISTER) },
                                        demo = { demo = true })
                                } else {
                                    TextButton(onClick = { demo = false }) { Text("Zakończ demo") }
                                    Heading("Co dziś zjesz?")
                                    Feature(dark) { openDiet(DemoCatalog.diets.first()) }
                                    OutlinedButton(onClick = { navigate(Page.PLANNER) }, modifier = Modifier.fillMaxWidth()) { Text("Moje dostawy") }
                                    if (saved != null) OutlinedButton(onClick = { draft = Draft.read(saved); navigate(Page.OPTIONS) }, modifier = Modifier.fillMaxWidth()) {
                                        Text("Wróć do zapisanej konfiguracji")
                                    }
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        Text("Poznaj diety", fontFamily = FontFamily.Serif, fontSize = 23.sp, modifier = Modifier.weight(1f))
                                        TextButton(onClick = { navigate(Page.DIETS) }) { Text("Wszystkie 8  →") }
                                    }
                                    DemoCatalog.diets.drop(1).take(3).forEach { DietCard(it) { openDiet(it) } }
                                }
                                Page.RENEWAL -> key(renewal) { RenewalScreen(session, renewal, profile = { navigate(Page.PROFILE) }) { offer, receipt ->
                                    catalogOrigin = Page.START; linkReceipt = receipt
                                    clearRenewal()
                                    initialDiet = null; initialVariant = null; initialDays = 1
                                    promotionId = offer; canEstimate = true; navigate(Page.DIETS)
                                } }
                                Page.ACCOUNT_WALLET -> AccountWallet(session, requireNotNull(walletOwner)) {
                                    initialDiet = null; initialVariant = null; initialDays = 1
                                    catalogOrigin = Page.ACCOUNT_WALLET; linkReceipt = null; promotionId = null; canEstimate = true; navigate(Page.DIETS)
                                }
                                Page.ADMIN_PAYMENTS -> adminListState.SaveableStateProvider("payments") {
                                    AdminPayments() { id -> adminOrderOrigin = Page.ADMIN_PAYMENTS; adminOrderId = id; navigate(Page.ADMIN_ORDER) }
                                }
                                Page.ADMIN_DELIVERIES -> adminListState.SaveableStateProvider("deliveries") {
                                    AdminDeliveries() { id -> adminOrderOrigin = Page.ADMIN_DELIVERIES; adminOrderId = id; navigate(Page.ADMIN_ORDER) }
                                }
                                Page.ADMIN_ORDERS -> adminListState.SaveableStateProvider("orders") {
                                    AdminOrders() { id -> adminOrderOrigin = Page.ADMIN_ORDERS; adminOrderId = id; navigate(Page.ADMIN_ORDER) }
                                }
                                Page.PRODUCTION -> ProductionReport()
                                Page.KITCHEN -> KitchenDemand()
                                Page.ADMIN_CUSTOMERS -> adminListState.SaveableStateProvider("customers") {
                                    AdminCustomers() { id ->
                                        adminListState.removeState("customer")
                                        adminCustomerId = id; navigate(Page.ADMIN_CUSTOMER)
                                    }
                                }
                                Page.ADMIN_CUSTOMER -> adminListState.SaveableStateProvider("customer") {
                                    AdminCustomerDetails(adminCustomerId) { order ->
                                        adminOrderOrigin = Page.ADMIN_CUSTOMER; adminOrderId = order; navigate(Page.ADMIN_ORDER)
                                    }
                                }
                                Page.ADMIN_ORDER -> AdminOrderDetails(adminOrderId)
                                Page.HISTORY -> OrderHistory { historyOrder = it; navigate(Page.HISTORY_ORDER) }
                                Page.HISTORY_ORDER -> HistoryOrder(session, historyOrder,
                                    cancelDays = { order, number -> groupDays(order, number, Page.CANCEL_DAYS) },
                                    modifyDays = { order, number -> groupDays(order, number, Page.MODIFY_DAYS) },
                                    day = { historyDay = it; dayOrigin = Page.HISTORY_ORDER; navigate(Page.HISTORY_DAY) },
                                    reorder = { diet, variant, days, offer ->
                                        catalogOrigin = Page.HISTORY_ORDER; initialDiet = diet; initialVariant = variant; initialDays = days
                                        linkReceipt = null; promotionId = offer; canEstimate = true; navigate(Page.DIETS)
                                    })
                                Page.HISTORY_DAY -> HistoryDay(historyOrder, historyDay)
                                Page.MODIFY_DAYS -> BatchChanges(session, historyOrder, batchOrderNumber) { back() }
                                Page.CANCEL_DAYS -> BatchCancellation(session, historyOrder, batchOrderNumber) { back() }
                                Page.DIETS -> if (signed) AccountCatalog(session, initialDiet, promotionId, canEstimate, initialVariant, initialDays, linkReceipt) { navigate(Page.START) } else {
                                    Heading("Katalog diet")
                                    OutlinedTextField(query, { query = it }, Modifier.fillMaxWidth(), singleLine = true, label = { Text("Szukaj nazwy lub rodzaju") }, leadingIcon = { Icon(Icons.Outlined.Search, null) })
                                    val matches = DemoCatalog.diets.filter { it.name.contains(query.trim(), true) || it.category.contains(query.trim(), true) }
                                    if (matches.isEmpty()) Text("Brak diet o tej nazwie lub rodzaju.")
                                    matches.forEach { DietCard(it) { openDiet(it) } }
                                }
                                Page.DETAIL -> {
                                    Image(painterResource(draft.diet.picture), draft.diet.name, Modifier.fillMaxWidth().height(200.dp).clip(RoundedCornerShape(18.dp)), contentScale = ContentScale.Crop)
                                    Eyebrow(draft.diet.category); Heading(draft.diet.name); Text(draft.diet.description)
                                    Primary("Wybierz tę dietę") { navigate(Page.OPTIONS) }
                                    SectionTitle("Przykładowy dzień")
                                    draft.diet.meals.forEachIndexed { i, meal -> InfoRow(listOf("Śniadanie","II śniadanie","Obiad","Podwieczorek","Kolacja")[i], meal) }
                                    Text("Menu demonstracyjne • od ${money(draft.diet.base)} za dzień", style = MaterialTheme.typography.bodySmall)
                                }
                                Page.OPTIONS -> Options(draft) { navigate(Page.DATES) }
                                Page.DATES -> Dates(draft, today) { navigate(Page.ADDRESS) }
                                Page.ADDRESS -> Address(draft) { navigate(Page.SUMMARY) }
                                Page.SUMMARY -> Summary(draft, today, { navigate(it) }) {
                                    store.saved = draft.toJson(); saved = store.saved; navigate(Page.SAVED)
                                }
                                Page.SAVED -> {
                                    Icon(Icons.Outlined.CheckCircle, null, Modifier.size(56.dp), tint = MaterialTheme.colorScheme.primary)
                                    Heading("Konfiguracja zapisana")
                                    Text("Znajdziesz ją na ekranie Start. To lokalny szkic. Zapis nie uruchamia płatności ani dostaw.")
                                    Primary("Przejdź na start") { navigate(Page.START) }
                                }
                                Page.PLANNER, Page.DELIVERY, Page.WALLET -> {
                                    val current = order
                                    orderError?.let {
                                        Text(it, color = MaterialTheme.colorScheme.error)
                                        TextButton(onClick = { loadingAttempt++ }) { Text("Odśwież dane") }
                                    }
                                    if (current == null && orderError == null) CircularProgressIndicator()
                                    if (current != null) {
                                        val selected = selectedDay?.let(LocalDate::ofEpochDay)?.takeIf { it in current.dates }
                                            ?: current.dates.firstOrNull { current.status(it, today) == DeliveryStatus.PLANNED }
                                            ?: current.dates.last()
                                        when (destination) {
                                            Page.PLANNER -> {
                                                DeliveryCalendar(current, today, selected, { selectedDay = it.toEpochDay() }) {
                                                    selectedDay = selected.toEpochDay()
                                                    navigate(Page.DELIVERY)
                                                }
                                                val snapshot = remember(saved) { saved?.let(Draft::read) }
                                                if (snapshot != null) {
                                                    SectionTitle("Terminy w szkicu"); Text(snapshot.diet.name)
                                                    snapshot.dates.forEach { InfoRow(dateLabel(it), "Szkic") }
                                                }
                                            }
                                            Page.DELIVERY -> DemoDeliveryDetail(current, selected, today, saving, update = { target ->
                                                if (!saving) {
                                                    saving = true
                                                    orderError = null
                                                    scope.launch {
                                                        try {
                                                            val updated = withContext(Dispatchers.IO) { orders.value.updateDay(selected, current.dietOn(selected).id, target) }
                                                            order = updated.order
                                                            today = warsawToday()
                                                            if (!updated.applied) orderError = "Ta operacja jest już niedostępna. Sprawdź aktualny status dostawy."
                                                        } catch (e: CancellationException) { throw e }
                                                        catch (e: Exception) { orderError = "Nie udało się zapisać zmiany dostawy. Spróbuj ponownie." }
                                                        finally { saving = false }
                                                    }
                                                }
                                            }, wallet = { navigate(Page.WALLET) })
                                            else -> RefundWallet(current, today) { navigate(Page.PLANNER) }
                                        }
                                    }
                                }
                                Page.REGISTER -> RegistrationScreen { navigate(Page.PROFILE) }
                                Page.PROFILE -> {
                                    Heading(if (signed) "Profil" else "Logowanie")
                                    SessionPanel(session) { registrationOrigin = Page.PROFILE; navigate(Page.REGISTER) }
                                    SectionTitle("Wygląd aplikacji")
                                    Choices(listOf("Systemowy","Dzienny","Nocny"), theme) { choice ->
                                        scope.launch {
                                            try { context.persistTheme(choice) }
                                            catch (_: java.io.IOException) { snackbar.showSnackbar("Nie udało się zapisać wyglądu.") }
                                        }
                                    }
                                    OutlinedButton(onClick = { navigate(Page.HELP) }) { Text("Pomoc i informacje") }
                                    if (inDemo) {
                                        SectionTitle("Szkic demonstracyjny")
                                        if (saved == null) Text("Brak zapisanego szkicu.") else {
                                            Text(Draft.read(saved).diet.name)
                                            OutlinedButton(onClick = { saved = null; store.saved = null; draft = Draft() }) { Text("Usuń lokalny szkic") }
                                        }
                                    }
                                }
                            }
                            Spacer(Modifier.height(8.dp))
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun RefreshablePage(page: Page, padding: PaddingValues, content: @Composable (Int, () -> Unit) -> Unit) {
    val fade = remember(page) { Animatable(0f) }
    LaunchedEffect(page) { fade.animateTo(1f, tween(160)) }
    val frame = Modifier.fillMaxSize().padding(padding).graphicsLayer { alpha = fade.value }
    if (page == Page.ACCOUNT_DIETS || page == Page.ACCOUNT_CALENDAR) {
        var request by remember { mutableIntStateOf(0) }
        var refreshing by remember { mutableStateOf(false) }
        PullToRefreshBox(isRefreshing = refreshing, onRefresh = { refreshing = true; request++ }, modifier = frame) {
            content(request) { refreshing = false }
        }
    } else Box(frame) { content(0) {} }
}

@Composable fun Heading(text: String) = Text(text, fontFamily = FontFamily.Serif, fontSize = 35.sp, lineHeight = 39.sp, fontWeight = FontWeight.Medium)
@Composable fun SectionTitle(text: String) = Text(text, fontFamily = FontFamily.Serif, fontSize = 23.sp, lineHeight = 27.sp)
@Composable fun Eyebrow(text: String) = Text(text.uppercase(polish), letterSpacing = 1.5.sp, color = MaterialTheme.colorScheme.secondary, style = MaterialTheme.typography.labelMedium)
@Composable fun Primary(label: String, enabled: Boolean = true, click: () -> Unit) {
    Button(click, Modifier.fillMaxWidth().heightIn(min = 50.dp), enabled = enabled, shape = RoundedCornerShape(14.dp)) { Text(label) }
}
@Composable fun InfoRow(label: String, value: String) {
    BoxWithConstraints(Modifier.fillMaxWidth()) {
        val valueWidth = Modifier.widthIn(min = maxWidth * 0.28f, max = maxWidth * 0.55f)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(label, modifier = Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Text(value, modifier = valueWidth, fontWeight = FontWeight.Medium)
        }
    }
    HorizontalDivider(color = MaterialTheme.colorScheme.outline.copy(alpha = .2f))
}

@Composable private fun Feature(dark: Boolean, click: () -> Unit) {
    Box(Modifier.fillMaxWidth().heightIn(min = 248.dp).clip(RoundedCornerShape(22.dp)).background(forest).clickable(onClick = click)) {
        Image(painterResource(R.drawable.feast), null, Modifier.matchParentSize(), contentScale = ContentScale.Crop)
        Box(Modifier.matchParentSize().background(Brush.horizontalGradient(listOf(Color.Black.copy(alpha = if (dark) .85f else .74f), Color.Transparent))))
        Column(Modifier.padding(22.dp).align(Alignment.BottomStart), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("KUCHNIA LEŚNA", color = Color(0xFFFFDF9F), letterSpacing = 2.sp, fontSize = 11.sp, fontWeight = FontWeight.Bold)
            Text("Leśna\nUczta", color = Color.White, fontFamily = FontFamily.Serif, fontSize = 43.sp, lineHeight = 43.sp)
            Text("od 69 zł / dzień", color = Color.White)
            Surface(shape = RoundedCornerShape(30.dp), color = cream, contentColor = ink) {
                Text("Poznaj dietę   →", Modifier.padding(horizontal = 15.dp, vertical = 9.dp), fontWeight = FontWeight.SemiBold)
            }
        }
    }
}

@Composable private fun DietCard(diet: Diet, click: () -> Unit) {
    Surface(onClick = click, shape = RoundedCornerShape(16.dp), color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = .64f)) {
        Row(Modifier.fillMaxWidth().padding(8.dp), verticalAlignment = Alignment.CenterVertically) {
            Image(painterResource(diet.picture), null, Modifier.size(76.dp).clip(RoundedCornerShape(12.dp)), contentScale = ContentScale.Crop)
            Column(Modifier.weight(1f).padding(horizontal = 12.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Text(diet.category, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Text(diet.name, fontFamily = FontFamily.Serif, fontSize = 19.sp, lineHeight = 21.sp)
                Text("od ${diet.base} zł / dzień", style = MaterialTheme.typography.bodySmall)
            }
            Icon(Icons.Outlined.ChevronRight, null, Modifier.size(20.dp))
        }
    }
}
