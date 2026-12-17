package com.lemmiq.app

import android.content.Context
import android.widget.Toast
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.time.OffsetDateTime
import java.util.Locale
import java.util.UUID

private val tradingClient313 = LemmiqHttp.client

private suspend fun tradingCall313(
    ctx: Context,
    path: String,
    body: JSONObject? = null,
    method: String = "GET"
): JSONObject = withContext(Dispatchers.IO) {
    val req = Request.Builder()
        .url(BuildConfig.API_BASE_URL.trimEnd('/') + "/v313/trading" + path)
        .apply {
            SessionStore(ctx).token?.let { header("Authorization", "Bearer $it") }
            if (method == "POST" || body != null) {
                post((body ?: JSONObject()).toString().toRequestBody("application/json; charset=utf-8".toMediaType()))
            }
        }
        .build()
    tradingClient313.newCall(req).execute().use { res ->
        val raw = res.body.string()
        val obj = runCatching { JSONObject(raw) }.getOrElse { JSONObject() }
        if (!res.isSuccessful) {
            throw IllegalStateException(obj.optString("detail", "Trading API HTTP ${res.code}"))
        }
        obj
    }
}

private fun tpFmt(n: Double, decimals: Int = 2): String =
    if (!n.isFinite()) "—" else String.format(Locale.US, "%,.${decimals}f", n)

private fun tpCountdown(endsIso: String, nowMs: Long): String {
    val endMs = runCatching { OffsetDateTime.parse(endsIso).toInstant().toEpochMilli() }.getOrNull()
        ?: return "—"
    val sec = ((endMs - nowMs) / 1000L).coerceAtLeast(0L)
    if (sec <= 0L) return "Window transitioning · tap Refresh"
    val d = sec / 86400L
    val h = (sec % 86400L) / 3600L
    val m = (sec % 3600L) / 60L
    val s = sec % 60L
    return when {
        d > 0L -> "${d}d ${h}h ${m}m"
        h > 0L -> "${h}h ${m}m ${s}s"
        else -> "${m}m ${s}s"
    }
}

/** V3.1.3 live AI Trading Pools UI (Australia/Sydney schedule, Sunday entry, Saturday distribution, Option A 12-month unlocks). */
@Composable
fun V300TradingPreview(reference: Double, available: Double = Double.NaN) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()

    var tab by remember { mutableStateOf("pools") } // pools, history, mine
    var tierFilter by remember { mutableStateOf("ALL") }
    var home by remember { mutableStateOf<JSONObject?>(null) }
    var history by remember { mutableStateOf<JSONObject?>(null) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf("") }
    var reloadKey by remember { mutableIntStateOf(0) }
    var busy by remember { mutableStateOf(false) }

    var enterPool by remember { mutableStateOf<JSONObject?>(null) }
    var enterAmount by remember { mutableStateOf("") }
    var cancelAlloc by remember { mutableStateOf<JSONObject?>(null) }

    var clockMs by remember { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(Unit) {
        while (true) {
            delay(1000L)
            clockMs = System.currentTimeMillis()
        }
    }

    LaunchedEffect(reloadKey) {
        loading = true
        error = ""
        try {
            home = tradingCall313(ctx, "/home")
        } catch (e: kotlinx.coroutines.CancellationException) {
            throw e
        } catch (e: Exception) {
            error = e.message ?: "Unable to load AI Trading Pools"
        } finally {
            loading = false
        }
    }

    LaunchedEffect(tab, tierFilter, reloadKey) {
        if (tab != "history") return@LaunchedEffect
        val q = if (tierFilter == "ALL") "" else "?tier=$tierFilter"
        try {
            history = tradingCall313(ctx, "/history$q")
        } catch (e: kotlinx.coroutines.CancellationException) {
            throw e
        } catch (e: Exception) {
            error = e.message ?: "Unable to load pool history"
        }
    }

    val h = home
    val sched = h?.optJSONObject("schedule")
    val availQ = h?.optDouble("available_q", available) ?: available
    val lockedQ = h?.optDouble("locked_in_pools_q", 0.0) ?: 0.0
    val refRate = h?.optDouble("reference_usdt_per_q", reference) ?: reference
    val phase = sched?.optString("phase", "") ?: ""
    val phaseEnds = sched?.optString("phase_ends_at", "") ?: ""
    val upcomingWeek = sched?.optString("upcoming_week_key", "") ?: ""
    val activeWeek = sched?.optString("active_week_key", "") ?: ""
    val settlementWeek = sched?.optString("settlement_week_key", "") ?: ""
    val isQueueMode = h?.optString("entry_mode") == "QUEUE_FOR_SUNDAY" || sched?.optBoolean("effective_entry_open", false) != true

    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        // Shared Q Predict Wallet Header
        Card(
            Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(16.dp),
            colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer)
        ) {
            Column(Modifier.padding(13.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text("Q Predict Wallet · AI Trading Pools", fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                    TextButton(onClick = { reloadKey++ }, contentPadding = PaddingValues(horizontal = 8.dp, vertical = 0.dp)) {
                        Text("↻ Refresh", fontSize = 12.sp)
                    }
                }
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Column(Modifier.weight(1f)) {
                        Text("Available Q", fontSize = 11.sp)
                        Text(if (availQ.isFinite()) "${tpFmt(availQ, 4)} Q" else "—", fontSize = 20.sp, fontWeight = FontWeight.Bold)
                    }
                    Column(Modifier.weight(1f)) {
                        Text("Locked in Pools", fontSize = 11.sp)
                        Text("${tpFmt(lockedQ, 4)} Q", fontSize = 20.sp, fontWeight = FontWeight.Bold)
                    }
                }
                if (refRate.isFinite() && refRate > 0.0) {
                    Text("Reference: ${tpFmt(refRate, 6)} USDT/Q · Shared Q Predict wallet", fontSize = 11.sp)
                }
            }
        }

        // Sydney Weekly Schedule Banner
        if (sched != null) {
            val (pill, desc) = when (phase) {
                "ENTRY_OPEN" -> "SUNDAY · DIRECT ENTRY OPEN (SYDNEY)" to "Direct entries open for Mon–Fri week $upcomingWeek. Queued entries are now ACTIVE."
                "SETTLEMENT_WINDOW" -> "SATURDAY · PROFIT DISTRIBUTION (SYDNEY)" to "Distributing week $settlementWeek. Join the Sunday queue anytime for week $upcomingWeek."
                else -> "MON–FRI · TRADING LIVE · QUEUE OPEN FOR SUNDAY" to "Week $activeWeek is actively trading. Join any pool queue today — your entry activates automatically Sunday for week $upcomingWeek."
            }
            Card(
                Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(15.dp),
                colors = CardDefaults.cardColors(
                    containerColor = MaterialTheme.colorScheme.secondaryContainer
                )
            ) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(pill, fontSize = 11.sp, fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.primary)
                    Text(desc, fontSize = 13.sp)
                    Text("${sched.optString("next_label")}: ${tpCountdown(phaseEnds, clockMs)}", fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                    Text(sched.optString("schedule_summary"), fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }

        if (error.isNotBlank()) {
            Text(error, color = MaterialTheme.colorScheme.error, fontSize = 12.sp)
        }
        if (loading && h == null) {
            LinearProgressIndicator(Modifier.fillMaxWidth())
        }

        // Sub-tabs
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf("pools" to "Pools", "history" to "Pool History", "mine" to "My Allocations").forEach { (k, label) ->
                if (tab == k) {
                    Button(onClick = { tab = k }, modifier = Modifier.weight(1f), contentPadding = PaddingValues(horizontal = 6.dp, vertical = 6.dp)) {
                        Text(label, fontSize = 12.sp, maxLines = 1)
                    }
                } else {
                    OutlinedButton(onClick = { tab = k }, modifier = Modifier.weight(1f), contentPadding = PaddingValues(horizontal = 6.dp, vertical = 6.dp)) {
                        Text(label, fontSize = 12.sp, maxLines = 1)
                    }
                }
            }
        }

        if (h != null) {
            when (tab) {
                "pools" -> {
                    val pools = h.optJSONArray("pools") ?: JSONArray()
                    val enabled = h.optBoolean("enabled", false)
                    val verified = h.optBoolean("verified_access", false)
                    val canEnterNow = h.optBoolean("can_enter_now", false)

                    for (i in 0 until pools.length()) {
                        val p = pools.optJSONObject(i) ?: continue
                        val status = p.optString("status", "OPEN")
                        val fillPct = p.optDouble("fill_percent", 0.0).coerceIn(0.0, 100.0)
                        val remUsdt = p.optDouble("remaining_usdt", 0.0)
                        val queuedQ = p.optDouble("queued_q", 0.0)
                        val queuedCnt = p.optInt("queued_participants", 0)
                        val full = status != "OPEN" || remUsdt <= 0.0
                        val lockReason = when {
                            !enabled -> "Pools are currently in preview mode (disabled by admin)"
                            !verified -> "Approved verified account required to allocate"
                            status != "OPEN" -> "Pool status: $status"
                            remUsdt <= 0.0 -> "Pool capacity filled · wait for next sequential pool"
                            else -> ""
                        }

                        Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(15.dp)) {
                            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                                    Text(p.optString("name"), fontSize = 17.sp, fontWeight = FontWeight.Bold)
                                    Text("$status · ${tpFmt(fillPct, 1)}%", fontSize = 11.sp, color = MaterialTheme.colorScheme.primary, fontWeight = FontWeight.SemiBold)
                                }
                                LinearProgressIndicator(
                                    progress = { (fillPct / 100.0).toFloat() },
                                    modifier = Modifier.fillMaxWidth()
                                )
                                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Column(Modifier.weight(1f)) {
                                        Text("Minimum allocation", fontSize = 11.sp)
                                        Text("${tpFmt(p.optDouble("min_usdt"), 2)} USDT", fontWeight = FontWeight.Bold, fontSize = 13.sp)
                                        if (!p.isNull("min_q_approx")) Text("≈ ${tpFmt(p.optDouble("min_q_approx"), 2)} Q", fontSize = 11.sp)
                                    }
                                    Column(Modifier.weight(1f)) {
                                        Text("Pool capacity", fontSize = 11.sp)
                                        Text("${tpFmt(p.optDouble("filled_usdt"), 2)} / ${tpFmt(p.optDouble("capacity_usdt"), 2)} USDT", fontWeight = FontWeight.Bold, fontSize = 13.sp)
                                        if (!p.isNull("remaining_q_approx")) Text("Left ≈ ${tpFmt(p.optDouble("remaining_q_approx"), 2)} Q", fontSize = 11.sp)
                                    }
                                }
                                Text(
                                    "Member ${tpFmt(p.optDouble("member_share_percent"), 0)}% · Admin fee ${tpFmt(p.optDouble("fee_percent"), 0)}% (HWM protected) · ${p.optInt("total_months", 12)} monthly unlocks",
                                    fontSize = 11.sp
                                )
                                val queuedSuffix = if (queuedQ > 0.0) " · ${tpFmt(queuedQ, 2)} Q queued ($queuedCnt)" else ""
                                Text(
                                    "Active: ${tpFmt(p.optDouble("active_q"), 2)} Q · ${p.optInt("participants", 0)} active$queuedSuffix",
                                    fontSize = 11.sp,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )
                                if (canEnterNow && !full) {
                                    Button(
                                        onClick = {
                                            enterPool = p
                                            val sug = if (!p.isNull("min_q_approx")) kotlin.math.ceil(p.optDouble("min_q_approx")).toLong().toString() else ""
                                            enterAmount = sug
                                        },
                                        modifier = Modifier.fillMaxWidth()
                                    ) {
                                        Text(if (isQueueMode) "Join Queue · Activates Sun ($upcomingWeek)" else "Enter Pool · Starts Mon ($upcomingWeek)")
                                    }
                                    if (isQueueMode) {
                                        Text(
                                            "Reserves your Q now & activates automatically Sunday · Cancel free before Sun 11:59 PM Sydney.",
                                            fontSize = 10.sp,
                                            color = MaterialTheme.colorScheme.onSurfaceVariant
                                        )
                                    }
                                } else {
                                    Text(lockReason, fontSize = 12.sp, color = MaterialTheme.colorScheme.primary, fontWeight = FontWeight.Medium)
                                }
                            }
                        }
                    }

                    Text(
                        h.optString("disclosure"),
                        fontSize = 11.sp,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }

                "history" -> {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf("ALL", "SHIELD", "PULSE", "SURGE").forEach { t ->
                            FilterChip(
                                selected = tierFilter == t,
                                onClick = { tierFilter = t },
                                label = { Text(t, fontSize = 11.sp) }
                            )
                        }
                    }
                    val hist = history
                    if (hist == null) {
                        Text("Loading pool history…", fontSize = 13.sp)
                    } else {
                        val s = hist.optJSONObject("summary")
                        if (s != null) {
                            Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(14.dp)) {
                                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                    Text("Settled weeks: ${s.optInt("weeks_settled", 0)}", fontWeight = FontWeight.Bold, fontSize = 14.sp)
                                    Text(
                                        "Avg ${tpFmt(s.optDouble("avg_gross_percent"), 2)}% · Best ${tpFmt(s.optDouble("best_week_percent"), 2)}% · Worst ${tpFmt(s.optDouble("worst_week_percent"), 2)}%",
                                        fontSize = 12.sp
                                    )
                                }
                            }
                        }
                        val items = hist.optJSONArray("items") ?: JSONArray()
                        if (items.length() == 0) {
                            Text("No settled weekly pool history yet. Completed Saturday distributions appear here automatically.", fontSize = 13.sp)
                        } else {
                            for (i in 0 until items.length()) {
                                val item = items.optJSONObject(i) ?: continue
                                val gross = item.optDouble("gross_percent", 0.0)
                                val net = item.optDouble("net_member_percent", 0.0)
                                Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(14.dp)) {
                                    Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                                            Text("${item.optString("pool_name")} · ${item.optString("week_key")}", fontWeight = FontWeight.Bold, fontSize = 14.sp)
                                            Text(
                                                "${if (gross >= 0) "+" else ""}${tpFmt(gross, 2)}% gross",
                                                fontWeight = FontWeight.Bold,
                                                fontSize = 13.sp,
                                                color = if (gross > 0) MaterialTheme.colorScheme.primary else if (gross < 0) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurface
                                            )
                                        }
                                        Text("Mon ${item.optString("week_start_date")} – Fri ${item.optString("week_end_date")}", fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                        Text(
                                            "Net member ${if (net >= 0) "+" else ""}${tpFmt(net, 2)}% (fee ${tpFmt(item.optDouble("fee_percent"), 0)}%) · Active ${tpFmt(item.optDouble("active_capital_q"), 2)} Q (${item.optInt("participants", 0)} users)",
                                            fontSize = 12.sp
                                        )
                                        Text(
                                            "Distributed: ${tpFmt(item.optDouble("member_profit_q"), 4)} Q profit · ${tpFmt(item.optDouble("principal_unlocked_q"), 4)} Q unlocked",
                                            fontSize = 11.sp
                                        )
                                        val note = item.optString("statement_note")
                                        if (note.isNotBlank()) Text(note, fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                    }
                                }
                            }
                        }
                    }
                }

                "mine" -> {
                    Text("My Pool Allocations", fontSize = 16.sp, fontWeight = FontWeight.Bold)
                    val allocs = h.optJSONArray("my_allocations") ?: JSONArray()
                    if (allocs.length() == 0) {
                        Text("You have no pool allocations yet.", fontSize = 13.sp)
                    } else {
                        for (i in 0 until allocs.length()) {
                            val a = allocs.optJSONObject(i) ?: continue
                            val months = a.optInt("months_unlocked", 0)
                            val totalMonths = a.optInt("total_months", 12).coerceAtLeast(1)
                            Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(14.dp)) {
                                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                                    val stText = a.optString("status")
                                    val isQueuedAlloc = stText == "QUEUED"
                                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                                        Text(a.optString("pool_name"), fontWeight = FontWeight.Bold, fontSize = 14.sp)
                                        Text(
                                            if (isQueuedAlloc) "QUEUED · activates Sun (${a.optString("entry_week_key")})" else "$stText · starts ${a.optString("entry_week_key")}",
                                            fontSize = 11.sp,
                                            color = MaterialTheme.colorScheme.primary
                                        )
                                    }
                                    Text("${if (isQueuedAlloc) "Reserved" else "Active"}: ${tpFmt(a.optDouble("active_q"), 4)} Q · Initial: ${tpFmt(a.optDouble("initial_q"), 4)} Q", fontSize = 12.sp)
                                    Text(
                                        "Profit: ${tpFmt(a.optDouble("total_profit_q"), 4)} Q · Unlocked: ${tpFmt(a.optDouble("total_unlocked_q"), 4)} Q · $months/$totalMonths months (${a.optInt("weeks_completed", 0)} wks)",
                                        fontSize = 11.sp
                                    )
                                    LinearProgressIndicator(
                                        progress = { (months.toFloat() / totalMonths.toFloat()).coerceIn(0f, 1f) },
                                        modifier = Modifier.fillMaxWidth()
                                    )
                                    if (a.optBoolean("can_cancel_sunday", false)) {
                                        OutlinedButton(onClick = { cancelAlloc = a }, enabled = !busy) {
                                            Text(if (isQueuedAlloc) "Cancel Queued Entry (100% Refund)" else "Cancel Sunday Entry (100% Refund)", fontSize = 12.sp)
                                        }
                                    }
                                }
                            }
                        }
                    }

                    Text("My Saturday Distributions", fontSize = 16.sp, fontWeight = FontWeight.Bold)
                    val payouts = h.optJSONArray("my_payouts") ?: JSONArray()
                    if (payouts.length() == 0) {
                        Text("No Saturday profit distributions received yet.", fontSize = 13.sp)
                    } else {
                        for (i in 0 until payouts.length()) {
                            val p = payouts.optJSONObject(i) ?: continue
                            Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(14.dp)) {
                                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                                        Text("${p.optString("pool_name")} · ${p.optString("week_key")}", fontWeight = FontWeight.Bold, fontSize = 13.sp)
                                        Text("+${tpFmt(p.optDouble("net_profit_q"), 4)} Q", fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.primary, fontSize = 13.sp)
                                    }
                                    Text(
                                        "Opening ${tpFmt(p.optDouble("opening_active_q"), 4)} Q · Fee ${tpFmt(p.optDouble("admin_fee_q"), 4)} Q · Unlock ${tpFmt(p.optDouble("principal_unlock_q"), 4)} Q · Closing ${tpFmt(p.optDouble("closing_active_q"), 4)} Q",
                                        fontSize = 11.sp,
                                        color = MaterialTheme.colorScheme.onSurfaceVariant
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // Enter Pool Confirmation Dialog
    enterPool?.let { p ->
        AlertDialog(
            onDismissRequest = { if (!busy) enterPool = null },
            title = { Text(if (isQueueMode) "Join Queue · ${p.optString("name")}" else "Enter ${p.optString("name")}") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(
                        if (isQueueMode) "Your Q is reserved now and activates automatically this Sunday for Mon–Fri trading week $upcomingWeek. Cancel free anytime before Sun 11:59 PM Sydney. Q Assistant will send pool updates in your Chats."
                        else "Funds lock Mon–Fri (Australia/Sydney) for week $upcomingWeek. Profits distribute Saturday; principal unlocks 1/12 monthly (every 4 settled weeks).",
                        fontSize = 12.sp
                    )
                    Text("Available: ${tpFmt(availQ, 4)} Q · Min: ${tpFmt(p.optDouble("min_usdt"), 2)} USDT", fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                    OutlinedTextField(
                        value = enterAmount,
                        onValueChange = { enterAmount = it },
                        label = { Text("Amount in Q") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth()
                    )
                }
            },
            confirmButton = {
                Button(
                    enabled = !busy && (enterAmount.toDoubleOrNull() ?: 0.0) > 0.0,
                    onClick = {
                        val amt = enterAmount.trim()
                        scope.launch {
                            busy = true
                            try {
                                val payload = JSONObject()
                                    .put("amount_q", amt)
                                    .put("request_key", "tp313_" + UUID.randomUUID().toString().replace("-", "_"))
                                val res = tradingCall313(ctx, "/pools/${p.optInt("id")}/enter", payload, "POST")
                                val queuedRes = res.optBoolean("queued_for_sunday", false)
                                Toast.makeText(
                                    ctx,
                                    if (queuedRes) "Queued in ${p.optString("name")} for Sunday activation! Check Q Assistant in Chats." else "Entered ${p.optString("name")} for $upcomingWeek!",
                                    Toast.LENGTH_LONG
                                ).show()
                                enterPool = null
                                reloadKey++
                            } catch (e: Exception) {
                                Toast.makeText(ctx, e.message ?: "Entry failed", Toast.LENGTH_LONG).show()
                            } finally {
                                busy = false
                            }
                        }
                    }
                ) { Text(if (busy) "Submitting…" else "Confirm Entry") }
            },
            dismissButton = {
                TextButton(onClick = { enterPool = null }, enabled = !busy) { Text("Cancel") }
            }
        )
    }

    // Cancel Pending Sunday Entry Dialog
    cancelAlloc?.let { a ->
        AlertDialog(
            onDismissRequest = { if (!busy) cancelAlloc = null },
            title = { Text("Cancel Sunday Entry?") },
            text = { Text("Refund ${tpFmt(a.optDouble("active_q"), 4)} Q from ${a.optString("pool_name")} back to your Q Predict wallet?") },
            confirmButton = {
                Button(
                    enabled = !busy,
                    onClick = {
                        scope.launch {
                            busy = true
                            try {
                                tradingCall313(ctx, "/allocations/${a.optInt("id")}/cancel", JSONObject(), "POST")
                                Toast.makeText(ctx, "Sunday entry cancelled and refunded", Toast.LENGTH_LONG).show()
                                cancelAlloc = null
                                reloadKey++
                            } catch (e: Exception) {
                                Toast.makeText(ctx, e.message ?: "Cancel failed", Toast.LENGTH_LONG).show()
                            } finally {
                                busy = false
                            }
                        }
                    }
                ) { Text(if (busy) "Refunding…" else "Confirm Refund") }
            },
            dismissButton = {
                TextButton(onClick = { cancelAlloc = null }, enabled = !busy) { Text("Keep Entry") }
            }
        )
    }
}
// V302_INSTALLED
// V313_TRADING_POOLS_NATIVE
