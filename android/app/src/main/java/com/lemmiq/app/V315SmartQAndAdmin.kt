package com.lemmiq.app

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.widget.Toast
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.Locale

private val v315HttpClient = LemmiqHttp.client

private suspend fun v315Api(
    ctx: Context,
    path: String,
    body: JSONObject? = null,
    method: String = "GET"
): JSONObject = withContext(Dispatchers.IO) {
    val req = Request.Builder()
        .url(BuildConfig.API_BASE_URL.trimEnd('/') + path)
        .apply {
            SessionStore(ctx).token?.let { header("Authorization", "Bearer $it") }
            if (method == "POST" || body != null) {
                post((body ?: JSONObject()).toString().toRequestBody("application/json; charset=utf-8".toMediaType()))
            }
        }
        .build()
    v315HttpClient.newCall(req).execute().use { res ->
        val raw = res.body.string()
        val obj = runCatching { JSONObject(raw) }.getOrElse { JSONObject() }
        if (!res.isSuccessful) {
            throw IllegalStateException(obj.optString("detail", "HTTP ${res.code}"))
        }
        obj
    }
}

private fun v315Copy(ctx: Context, label: String, text: String) {
    val cm = ctx.getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
    cm?.setPrimaryClip(ClipData.newPlainText(label, text))
    Toast.makeText(ctx, "Copied $label", Toast.LENGTH_SHORT).show()
}

private fun v315OpenWebAdmin(ctx: Context) {
    runCatching {
        ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://app.lemmiq.com/web/#q-admin")))
    }
}

private data class Q315Action(val label: String, val type: String, val target: String, val payload: String)
private data class Q315Turn(
    val role: String,
    val text: String,
    val actions: List<Q315Action> = emptyList(),
    val followups: List<String> = emptyList()
)

/* ============================================================================
 * PART 1: NATIVE INTERACTIVE SMART USER Q ASSISTANT CARD (inside Q Workspace)
 * ============================================================================ */
@Composable
fun V315SmartQCard(
    initialPrompt: String = "",
    onPromptConsumed: () -> Unit = {},
    onOpenChat: (Int) -> Unit,
    onOpenTab: (Int) -> Unit,
    onOpenTrust: () -> Unit
) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var pulse by remember { mutableStateOf<JSONObject?>(null) }
    var mode by remember { mutableStateOf("AUTO") }
    var input by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var turns by remember { mutableStateOf<List<Q315Turn>>(emptyList()) }
    var errorMsg by remember { mutableStateOf<String?>(null) }

    fun refreshPulse() {
        scope.launch {
            runCatching { v315Api(ctx, "/v315/q/pulse") }
                .onSuccess { pulse = it; errorMsg = null }
                .onFailure { errorMsg = it.message }
        }
    }

    fun send(text: String) {
        val clean = text.trim()
        if (clean.isBlank() || busy) return
        busy = true
        errorMsg = null
        val historyArr = JSONArray().apply {
            turns.takeLast(6).forEach { t ->
                put(JSONObject().put("role", t.role).put("text", t.text))
            }
        }
        turns = turns + Q315Turn("user", clean)
        input = ""
        scope.launch {
            runCatching {
                v315Api(
                    ctx,
                    "/v315/q/assist",
                    JSONObject()
                        .put("message", clean)
                        .put("mode", mode)
                        .put("history", historyArr),
                    "POST"
                )
            }.onSuccess { res ->
                val acts = buildList {
                    val arr = res.optJSONArray("actions")
                    if (arr != null) {
                        for (i in 0 until arr.length()) {
                            val o = arr.optJSONObject(i) ?: continue
                            add(
                                Q315Action(
                                    label = o.optString("label"),
                                    type = o.optString("type"),
                                    target = o.optString("target"),
                                    payload = o.optString("payload")
                                )
                            )
                        }
                    }
                }
                val fups = buildList {
                    val arr = res.optJSONArray("followups")
                    if (arr != null) {
                        for (i in 0 until arr.length()) {
                            val s = arr.optString(i)
                            if (s.isNotBlank()) add(s)
                        }
                    }
                }
                turns = (turns + Q315Turn("assistant", res.optString("answer"), acts, fups)).takeLast(18)
            }.onFailure { err ->
                turns = turns + Q315Turn("assistant", "Could not reach Q right now: ${err.message ?: "try again"}")
            }
            busy = false
        }
    }

    LaunchedEffect(Unit) { refreshPulse() }
    LaunchedEffect(initialPrompt) {
        if (initialPrompt.isNotBlank()) {
            send(initialPrompt)
            onPromptConsumed()
        }
    }

    val p = pulse
    val unread = p?.optInt("unread_total", 0) ?: 0
    val wallet = p?.optJSONObject("wallet")
    val econQ = wallet?.optDouble("economy_q", 0.0) ?: 0.0
    val verified = wallet?.optBoolean("verified", false) ?: false
    val pools = p?.optJSONObject("pools")
    val poolCount = pools?.optInt("active_count", 0) ?: 0
    val poolPhase = pools?.optString("phase", "Schedule") ?: "Schedule"
    val entryOpen = pools?.optBoolean("entry_open", false) ?: false
    val liveMarkets = p?.optJSONObject("predict")?.optInt("live_count", 0) ?: 0
    val userName = p?.optJSONObject("user")?.optString("display_name", "there") ?: "there"

    val defaultPrompts = buildList {
        val arr = p?.optJSONArray("suggested_prompts")
        if (arr != null) {
            for (i in 0 until arr.length()) {
                val s = arr.optString(i)
                if (s.isNotBlank()) add(s)
            }
        }
        if (isEmpty()) {
            add("Catch me up on my unread chats")
            add("Show my wallets & AI Pool summary")
            add("What live Q Predict markets are open?")
        }
    }
    val pills = turns.lastOrNull { it.role == "assistant" }?.followups?.takeIf { it.isNotEmpty() } ?: defaultPrompts

    Card(
        Modifier.fillMaxWidth().padding(horizontal = 20.dp),
        shape = RoundedCornerShape(22.dp),
        colors = CardDefaults.cardColors(containerColor = Color.White)
    ) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("INTERACTIVE Q · V3.1.5", fontSize = 10.sp, fontWeight = FontWeight.Bold, color = Color(0xFF6C4DFF))
                    Text("Smart LEMMIQ Assistant", fontSize = 18.sp, fontWeight = FontWeight.Black)
                }
                TextButton(onClick = { refreshPulse() }) { Text("↻ Pulse", fontSize = 12.sp) }
                if (turns.isNotEmpty()) {
                    TextButton(onClick = { turns = emptyList() }) { Text("Clear", fontSize = 12.sp) }
                }
            }

            // Live 4-tile pulse (2x2 grid)
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Surface(
                    Modifier.weight(1f).clickable { send("Catch me up on my unread chats and suggest replies") },
                    shape = RoundedCornerShape(14.dp),
                    color = Color(0xFFF3EEFF)
                ) {
                    Column(Modifier.padding(10.dp)) {
                        Text("$unread unread", fontWeight = FontWeight.Bold, fontSize = 14.sp, color = Color(0xFF221A3A))
                        Text("Chats needing reply", fontSize = 11.sp, color = Color(0xFF675D82))
                    }
                }
                Surface(
                    Modifier.weight(1f).clickable { send("Show my Q Economy and Q Predict wallet summary") },
                    shape = RoundedCornerShape(14.dp),
                    color = Color(0xFFF3EEFF)
                ) {
                    Column(Modifier.padding(10.dp)) {
                        Text(String.format(Locale.US, "%,.2f Q", econQ), fontWeight = FontWeight.Bold, fontSize = 14.sp, color = Color(0xFF221A3A))
                        Text(if (verified) "Q Economy · Verified ✓" else "Q Economy wallet", fontSize = 11.sp, color = Color(0xFF675D82))
                    }
                }
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Surface(
                    Modifier.weight(1f).clickable { send("Tell me my AI Trading Pool status and next Sunday window") },
                    shape = RoundedCornerShape(14.dp),
                    color = Color(0xFFF3EEFF)
                ) {
                    Column(Modifier.padding(10.dp)) {
                        Text("$poolCount pool${if (poolCount == 1) "" else "s"}", fontWeight = FontWeight.Bold, fontSize = 14.sp, color = Color(0xFF221A3A))
                        Text(if (entryOpen) "Sunday entry OPEN" else poolPhase, fontSize = 11.sp, color = Color(0xFF675D82), maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                }
                Surface(
                    Modifier.weight(1f).clickable { send("What are the top live Q Predict markets right now?") },
                    shape = RoundedCornerShape(14.dp),
                    color = Color(0xFFF3EEFF)
                ) {
                    Column(Modifier.padding(10.dp)) {
                        Text("$liveMarkets live", fontWeight = FontWeight.Bold, fontSize = 14.sp, color = Color(0xFF221A3A))
                        Text("Q Predict markets", fontSize = 11.sp, color = Color(0xFF675D82))
                    }
                }
            }

            // Context mode chips
            val modes = listOf("AUTO" to "All Q", "CHATS" to "Chats", "WALLET" to "Wallets", "POOLS" to "AI Pools", "PREDICT" to "Q Predict", "TRUST" to "Scam Check")
            Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                modes.forEach { (k, lbl) ->
                    FilterChip(selected = mode == k, onClick = { mode = k }, label = { Text(lbl, fontSize = 12.sp) })
                }
            }

            // Conversational thread
            if (turns.isEmpty()) {
                Surface(shape = RoundedCornerShape(14.dp), color = Color(0xFFF7F5FC)) {
                    Text(
                        "Hi $userName! Tap any card or prompt below, or ask me about your chats, wallets, AI Trading Pools, Q Predict markets, or scam checks.",
                        Modifier.padding(12.dp),
                        fontSize = 13.sp,
                        color = Color(0xFF342D4A)
                    )
                }
            } else {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    turns.forEach { t ->
                        val isUser = t.role == "user"
                        Column(
                            Modifier.fillMaxWidth(),
                            horizontalAlignment = if (isUser) Alignment.End else Alignment.Start
                        ) {
                            Surface(
                                shape = RoundedCornerShape(14.dp),
                                color = if (isUser) Color(0xFF6C4DFF) else Color(0xFFF3EEFF),
                                modifier = Modifier.widthIn(max = 320.dp)
                            ) {
                                Column(Modifier.padding(11.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                    Text(
                                        t.text,
                                        color = if (isUser) Color.White else Color(0xFF201936),
                                        fontSize = 13.sp
                                    )
                                    if (t.actions.isNotEmpty()) {
                                        Row(
                                            Modifier.horizontalScroll(rememberScrollState()),
                                            horizontalArrangement = Arrangement.spacedBy(6.dp)
                                        ) {
                                            t.actions.forEach { act ->
                                                Button(
                                                    onClick = {
                                                        when (act.type) {
                                                            "chat" -> act.target.toIntOrNull()?.let(onOpenChat)
                                                            "trust" -> onOpenTrust()
                                                            "view" -> when (act.target) {
                                                                "q-economy" -> onOpenTab(2)
                                                                "q-predict" -> onOpenTab(3)
                                                                "chats" -> onOpenTab(0)
                                                                else -> onOpenTab(0)
                                                            }
                                                            "prompt" -> send(act.target)
                                                        }
                                                    },
                                                    contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp)
                                                ) {
                                                    Text(act.label, fontSize = 11.sp)
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }

            if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
            if (errorMsg != null) Text(errorMsg!!, color = Color(0xFFC62828), fontSize = 11.sp)

            // Follow-up pills
            Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                pills.forEach { pr ->
                    AssistChip(onClick = { send(pr) }, label = { Text(pr, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis) })
                }
            }

            // Input bar
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(
                    value = input,
                    onValueChange = { input = it },
                    modifier = Modifier.weight(1f),
                    placeholder = { Text("Ask Q or request a draft reply…", fontSize = 13.sp) },
                    singleLine = true,
                    shape = RoundedCornerShape(14.dp)
                )
                Button(onClick = { send(input) }, enabled = input.isNotBlank() && !busy) {
                    Text("Ask")
                }
            }
        }
    }
}

/* ============================================================================
 * PART 2: NATIVE Q ADMIN AI COMMAND CENTRE SCREEN (Master Admin only)
 * ============================================================================ */
@Composable
fun V315AdminCommandScreen() {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var snap by remember { mutableStateOf<JSONObject?>(null) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf<String?>(null) }
    var filter by remember { mutableStateOf("ALL") }

    var briefObj by remember { mutableStateOf<JSONObject?>(null) }
    var briefBusy by remember { mutableStateOf(false) }

    var askInput by remember { mutableStateOf("") }
    var askResult by remember { mutableStateOf<JSONObject?>(null) }
    var askBusy by remember { mutableStateOf(false) }

    var draftDialogTitle by remember { mutableStateOf<String?>(null) }
    var draftDialogText by remember { mutableStateOf("") }
    var broadcastPromptDialog by remember { mutableStateOf(false) }
    var broadcastRough by remember { mutableStateOf("") }

    fun loadCommand() {
        loading = true
        error = null
        scope.launch {
            runCatching { v315Api(ctx, "/v315/admin/command-center") }
                .onSuccess { snap = it }
                .onFailure { error = it.message ?: "Admin Command Centre unavailable" }
            loading = false
        }
    }

    fun generateBrief() {
        briefBusy = true
        scope.launch {
            runCatching {
                v315Api(ctx, "/v315/admin/copilot/brief", JSONObject().put("force", true), "POST")
            }.onSuccess { briefObj = it }
                .onFailure { Toast.makeText(ctx, it.message ?: "Brief failed", Toast.LENGTH_SHORT).show() }
            briefBusy = false
        }
    }

    fun runAsk(q: String) {
        val clean = q.trim()
        if (clean.isBlank()) return
        askBusy = true
        scope.launch {
            runCatching {
                v315Api(ctx, "/v315/admin/copilot/ask", JSONObject().put("question", clean), "POST")
            }.onSuccess { askResult = it }
                .onFailure { Toast.makeText(ctx, it.message ?: "Lookup failed", Toast.LENGTH_SHORT).show() }
            askBusy = false
        }
    }

    LaunchedEffect(Unit) { loadCommand() }

    val counts = snap?.optJSONObject("counts")
    val sched = snap?.optJSONObject("schedule")
    val allItems = buildList {
        val arr = snap?.optJSONArray("items")
        if (arr != null) {
            for (i in 0 until arr.length()) {
                arr.optJSONObject(i)?.let { add(it) }
            }
        }
    }
    val filteredItems = allItems.filter { it ->
        val prio = it.optString("priority")
        val cat = it.optString("category")
        when (filter) {
            "ALL" -> true
            "URGENT" -> prio == "URGENT"
            "PREDICT_POOLS" -> cat == "PREDICT" || cat == "POOLS"
            "CREATORS_MARKET" -> cat == "CREATORS" || cat == "MARKET"
            else -> cat == filter
        }
    }

    LazyColumn(
        Modifier.fillMaxSize().background(Color(0xFFF6F4FB)),
        contentPadding = PaddingValues(14.dp, 10.dp, 14.dp, 40.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        item {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Q Admin Command Centre", fontSize = 22.sp, fontWeight = FontWeight.Black)
                    Text(
                        "Sydney Pool phase: ${sched?.optString("phase", "—") ?: "—"}",
                        fontSize = 11.sp,
                        color = Color(0xFF6B6380)
                    )
                }
                OutlinedButton(onClick = { v315OpenWebAdmin(ctx) }) { Text("Web Admin", fontSize = 12.sp) }
                Spacer(Modifier.width(6.dp))
                TextButton(onClick = { loadCommand() }) { Text("↻") }
            }
        }

        if (loading) {
            item { LinearProgressIndicator(Modifier.fillMaxWidth()) }
        }
        if (error != null) {
            item {
                Card(colors = CardDefaults.cardColors(containerColor = Color(0xFFFFEBEE))) {
                    Text(error!!, Modifier.padding(12.dp), color = Color(0xFFB71C1C), fontSize = 13.sp)
                }
            }
        }

        // 4 KPI Tiles
        item {
            val urgent = counts?.optInt("urgent", 0) ?: 0
            val payments = counts?.optInt("payments", 0) ?: 0
            val support = counts?.optInt("support", 0) ?: 0
            val predPools = counts?.optInt("predict_pools", 0) ?: 0
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Card(
                        Modifier.weight(1f),
                        colors = CardDefaults.cardColors(containerColor = if (urgent > 0) Color(0xFFFFEBEE) else Color.White)
                    ) {
                        Column(Modifier.padding(12.dp)) {
                            Text("$urgent", fontSize = 22.sp, fontWeight = FontWeight.Black, color = if (urgent > 0) Color(0xFFC62828) else Color(0xFF1D1633))
                            Text("Urgent Actions", fontSize = 11.sp, color = Color(0xFF665E7B))
                        }
                    }
                    Card(Modifier.weight(1f), colors = CardDefaults.cardColors(containerColor = Color.White)) {
                        Column(Modifier.padding(12.dp)) {
                            Text("$payments", fontSize = 22.sp, fontWeight = FontWeight.Black)
                            Text("Payments & Withdrawals", fontSize = 11.sp, color = Color(0xFF665E7B))
                        }
                    }
                }
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Card(Modifier.weight(1f), colors = CardDefaults.cardColors(containerColor = Color.White)) {
                        Column(Modifier.padding(12.dp)) {
                            Text("$support", fontSize = 22.sp, fontWeight = FontWeight.Black)
                            Text("Tickets & Reports", fontSize = 11.sp, color = Color(0xFF665E7B))
                        }
                    }
                    Card(Modifier.weight(1f), colors = CardDefaults.cardColors(containerColor = Color.White)) {
                        Column(Modifier.padding(12.dp)) {
                            Text("$predPools", fontSize = 22.sp, fontWeight = FontWeight.Black)
                            Text("Predict & AI Pools", fontSize = 11.sp, color = Color(0xFF665E7B))
                        }
                    }
                }
            }
        }

        // Q Admin AI Copilot card
        item {
            Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(18.dp), colors = CardDefaults.cardColors(containerColor = Color.White)) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("✨ Q Admin AI Copilot", fontWeight = FontWeight.Bold, fontSize = 16.sp)
                    Text("Read-only & draft-only AI (never moves funds automatically).", fontSize = 11.sp, color = Color(0xFF6B6380))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(onClick = { generateBrief() }, enabled = !briefBusy) {
                            Text(if (briefBusy) "Generating…" else "Generate AI Brief", fontSize = 12.sp)
                        }
                        OutlinedButton(onClick = { broadcastPromptDialog = true }) {
                            Text("Draft Broadcast", fontSize = 12.sp)
                        }
                    }
                    briefObj?.let { b ->
                        Surface(shape = RoundedCornerShape(12.dp), color = Color(0xFFF3EEFF)) {
                            Column(Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Text(b.optString("summary"), fontWeight = FontWeight.Bold, fontSize = 13.sp)
                                val arr = b.optJSONArray("bullets")
                                if (arr != null) {
                                    for (i in 0 until arr.length()) {
                                        Text("• ${arr.optString(i)}", fontSize = 12.sp)
                                    }
                                }
                            }
                        }
                    }
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        OutlinedTextField(
                            value = askInput,
                            onValueChange = { askInput = it },
                            modifier = Modifier.weight(1f),
                            placeholder = { Text("Ask Q Admin (@user, USDT, pools…)", fontSize = 12.sp) },
                            singleLine = true,
                            shape = RoundedCornerShape(12.dp)
                        )
                        Button(onClick = { runAsk(askInput) }, enabled = askInput.isNotBlank() && !askBusy) {
                            Text(if (askBusy) "…" else "Ask")
                        }
                    }
                    Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf(
                            "Pending payments" to "Show all pending USDT payments and withdrawals",
                            "Pool schedule" to "Which AI Trading Pools need settlement this week?",
                            "Open tickets" to "Summarise open support tickets and user reports",
                            "Risk scan" to "Show any risk or anomaly alerts"
                        ).forEach { (lbl, q) ->
                            AssistChip(onClick = { askInput = q; runAsk(q) }, label = { Text(lbl, fontSize = 11.sp) })
                        }
                    }
                    askResult?.let { ar ->
                        Surface(shape = RoundedCornerShape(12.dp), color = Color(0xFFF3EEFF)) {
                            Column(Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Text(ar.optString("answer"), fontSize = 12.sp)
                            }
                        }
                    }
                }
            }
        }

        // Queue Filters
        item {
            val dismissedCnt = counts?.optInt("dismissed", 0) ?: 0
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text("🔔 Unified Queue (${filteredItems.size})", fontWeight = FontWeight.Bold, fontSize = 16.sp, modifier = Modifier.weight(1f))
                if (dismissedCnt > 0) {
                    TextButton(onClick = {
                        scope.launch {
                            runCatching { v315Api(ctx, "/v315/admin/command-center/clear-dismissed", JSONObject(), "POST") }
                                .onSuccess { loadCommand() }
                        }
                    }) { Text("Restore ($dismissedCnt)", fontSize = 11.sp) }
                }
            }
            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                listOf(
                    "ALL" to "All (${counts?.optInt("total", 0) ?: 0})",
                    "URGENT" to "Urgent (${counts?.optInt("urgent", 0) ?: 0})",
                    "PAYMENTS" to "Payments (${counts?.optInt("payments", 0) ?: 0})",
                    "SUPPORT" to "Support (${counts?.optInt("support", 0) ?: 0})",
                    "PREDICT_POOLS" to "Predict/Pools (${counts?.optInt("predict_pools", 0) ?: 0})",
                    "CREATORS_MARKET" to "Creators/Market (${counts?.optInt("creators_market", 0) ?: 0})",
                    "RISK" to "Risks (${counts?.optInt("risk", 0) ?: 0})"
                ).forEach { (k, lbl) ->
                    FilterChip(selected = filter == k, onClick = { filter = k }, label = { Text(lbl, fontSize = 11.sp) })
                }
            }
        }

        if (filteredItems.isEmpty() && !loading) {
            item {
                Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = Color.White)) {
                    Text("🎉 All clear in this view — no pending requests or alerts.", Modifier.padding(16.dp), fontSize = 13.sp)
                }
            }
        }

        items(filteredItems, key = { it.optString("key") }) { item ->
            val prio = item.optString("priority")
            val cat = item.optString("category")
            val key = item.optString("key")
            val canDraft = item.optBoolean("can_draft", false)
            val ticketId = item.optJSONObject("meta")?.optString("ticket_id", "") ?: ""
            Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(14.dp), colors = CardDefaults.cardColors(containerColor = Color.White)) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(
                        "$prio · $cat",
                        fontSize = 10.sp,
                        fontWeight = FontWeight.Bold,
                        color = if (prio == "URGENT") Color(0xFFC62828) else Color(0xFF6C4DFF)
                    )
                    Text(item.optString("title"), fontWeight = FontWeight.Bold, fontSize = 14.sp)
                    Text(item.optString("detail"), fontSize = 12.sp, color = Color(0xFF5D5670))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 4.dp)) {
                        Button(
                            onClick = { v315OpenWebAdmin(ctx) },
                            contentPadding = PaddingValues(horizontal = 12.dp, vertical = 4.dp)
                        ) { Text(item.optString("action_label", "Open"), fontSize = 11.sp) }
                        if (canDraft && ticketId.isNotBlank()) {
                            OutlinedButton(
                                onClick = {
                                    scope.launch {
                                        runCatching {
                                            v315Api(
                                                ctx,
                                                "/v315/admin/copilot/draft-reply",
                                                JSONObject().put("kind", "ticket").put("ticket_id", ticketId),
                                                "POST"
                                            )
                                        }.onSuccess { res ->
                                            draftDialogTitle = "✨ Support Reply Draft"
                                            draftDialogText = res.optString("draft")
                                        }.onFailure {
                                            Toast.makeText(ctx, it.message ?: "Draft failed", Toast.LENGTH_SHORT).show()
                                        }
                                    }
                                },
                                contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp)
                            ) { Text("✨ Draft reply", fontSize = 11.sp) }
                        }
                        TextButton(onClick = {
                            scope.launch {
                                runCatching {
                                    v315Api(ctx, "/v315/admin/command-center/dismiss", JSONObject().put("item_key", key), "POST")
                                }.onSuccess { loadCommand() }
                            }
                        }) { Text("✓ Dismiss", fontSize = 11.sp) }
                    }
                }
            }
        }
    }

    if (draftDialogTitle != null) {
        AlertDialog(
            onDismissRequest = { draftDialogTitle = null },
            title = { Text(draftDialogTitle!!) },
            text = {
                OutlinedTextField(
                    value = draftDialogText,
                    onValueChange = { draftDialogText = it },
                    minLines = 4,
                    maxLines = 8,
                    modifier = Modifier.fillMaxWidth()
                )
            },
            confirmButton = {
                Button(onClick = { v315Copy(ctx, "draft", draftDialogText); draftDialogTitle = null }) { Text("Copy") }
            },
            dismissButton = {
                TextButton(onClick = { draftDialogTitle = null }) { Text("Close") }
            }
        )
    }

    if (broadcastPromptDialog) {
        AlertDialog(
            onDismissRequest = { broadcastPromptDialog = false },
            title = { Text("Draft Official Broadcast") },
            text = {
                OutlinedTextField(
                    value = broadcastRough,
                    onValueChange = { broadcastRough = it },
                    placeholder = { Text("Enter rough note…") },
                    minLines = 3,
                    modifier = Modifier.fillMaxWidth()
                )
            },
            confirmButton = {
                Button(
                    enabled = broadcastRough.trim().length >= 4,
                    onClick = {
                        val note = broadcastRough.trim()
                        broadcastPromptDialog = false
                        scope.launch {
                            runCatching {
                                v315Api(ctx, "/v315/admin/copilot/draft-reply", JSONObject().put("kind", "broadcast").put("prompt", note), "POST")
                            }.onSuccess { res ->
                                draftDialogTitle = "✨ AI Broadcast Draft"
                                draftDialogText = res.optString("draft")
                            }.onFailure {
                                Toast.makeText(ctx, it.message ?: "Draft failed", Toast.LENGTH_SHORT).show()
                            }
                        }
                    }
                ) { Text("Generate") }
            },
            dismissButton = {
                TextButton(onClick = { broadcastPromptDialog = false }) { Text("Cancel") }
            }
        )
    }
}
