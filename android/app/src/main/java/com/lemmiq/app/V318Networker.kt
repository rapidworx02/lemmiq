/* LEMMIQ V3.1.8 — Native Android My Network Business (Ranks, Referrals, Financial Requests & Leaderboard) */
package com.lemmiq.app

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.widget.Toast
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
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
import java.util.UUID

private val v318Client = LemmiqHttp.client
private val v318Purple = Color(0xFF6C4DFF)
private val v318Ink = Color(0xFF17142B)
private val v318Muted = Color(0xFF6B6392)

private fun v318Usd(v: Double): String = "$" + String.format(Locale.US, "%,.2f", if (v.isFinite()) v else 0.0)
private fun v318Q(v: Double): String = String.format(Locale.US, "%,.2f", if (v.isFinite()) v else 0.0)

private suspend fun v318Call(
    ctx: Context,
    path: String,
    body: JSONObject? = null,
    method: String = "GET",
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
    v318Client.newCall(req).execute().use { res ->
        val raw = res.body.string()
        val obj = runCatching { JSONObject(raw) }.getOrElse { JSONObject() }
        if (!res.isSuccessful) {
            throw IllegalStateException(obj.optString("detail", "Request failed (${res.code})"))
        }
        obj
    }
}

private fun v318Copy(ctx: Context, label: String, text: String) {
    val cm = ctx.getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
    cm?.setPrimaryClip(ClipData.newPlainText(label, text))
    Toast.makeText(ctx, "$label copied", Toast.LENGTH_SHORT).show()
}

private fun JSONArray?.toObjList318(): List<JSONObject> {
    if (this == null) return emptyList()
    val out = ArrayList<JSONObject>(length())
    for (i in 0 until length()) {
        optJSONObject(i)?.let { out.add(it) }
    }
    return out
}

@Composable
fun V318NetworkerScreen() {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()

    var period by remember { mutableStateOf("all") }
    var tab by remember { mutableStateOf("overview") } // overview, requests, leaderboard
    var data by remember { mutableStateOf<JSONObject?>(null) }
    var loading by remember { mutableStateOf(true) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    var reloadKey by remember { mutableIntStateOf(0) }

    // Transfer request fields
    var trRecip by remember { mutableStateOf("") }
    var trAmount by remember { mutableStateOf("") }
    var trPurpose by remember { mutableStateOf("") }
    var trNote by remember { mutableStateOf("") }

    // Withdrawal request fields
    var wdAmount by remember { mutableStateOf("") }
    var wdMethod by remember { mutableStateOf("USDT_TRC20") }
    var wdDest by remember { mutableStateOf("") }
    var wdNote by remember { mutableStateOf("") }

    LaunchedEffect(period, reloadKey) {
        loading = true
        error = ""
        try {
            data = v318Call(ctx, "/v318/networker/me?period=$period")
        } catch (e: kotlinx.coroutines.CancellationException) {
            throw e
        } catch (e: Exception) {
            error = e.message ?: "Unable to load My Network Business"
        } finally {
            loading = false
        }
    }

    val d = data
    LazyColumn(
        modifier = Modifier.fillMaxSize().background(Color(0xFFF7F7FB)),
        contentPadding = PaddingValues(14.dp, 12.dp, 14.dp, 28.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        if (loading && d == null) {
            item { LinearProgressIndicator(Modifier.fillMaxWidth()) }
            return@LazyColumn
        }
        if (error.isNotBlank()) {
            item {
                Card(colors = CardDefaults.cardColors(containerColor = Color(0xFFFEF2F2))) {
                    Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text(error, color = Color(0xFF991B1B), fontSize = 12.sp)
                        TextButton({ reloadKey++ }) { Text("↻ Retry") }
                    }
                }
            }
        }
        if (d == null) return@LazyColumn

        if (!d.optBoolean("is_networker", false)) {
            item {
                Card(shape = RoundedCornerShape(20.dp)) {
                    Column(Modifier.fillMaxWidth().padding(18.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("My Network Business", fontSize = 20.sp, fontWeight = FontWeight.Black, color = v318Ink)
                        Text(
                            "Your account does not currently have an active Networker designation (status: ${d.optString("status", "NONE")}). Standard referral rewards remain active.",
                            fontSize = 12.5.sp,
                            color = v318Muted,
                        )
                        val code = d.optString("referral_code", "")
                        if (code.isNotBlank()) {
                            Text("Referral code: $code", fontWeight = FontWeight.Bold, color = v318Purple)
                            OutlinedButton(onClick = { v318Copy(ctx, "Referral code", code) }) {
                                Text("📋 Copy Referral Code")
                            }
                        }
                        TextButton({ reloadKey++ }) { Text("↻ Refresh") }
                    }
                }
            }
            return@LazyColumn
        }

        val prof = d.optJSONObject("profile") ?: JSONObject()
        val rk = prof.optJSONObject("current_rank") ?: JSONObject()
        val hi = prof.optJSONObject("highest_rank") ?: rk
        val hon = prof.optJSONObject("honorary_rank")
        val nxt = prof.optJSONObject("next_rank")
        val bal = d.optJSONObject("balances") ?: JSONObject()
        val an = d.optJSONObject("analytics") ?: JSONObject()
        val acq = an.optJSONObject("acquisition") ?: JSONObject()
        val pkg = an.optJSONObject("package_performance") ?: JSONObject()
        val comm = an.optJSONObject("commission") ?: JSONObject()

        val pct = (prof.optDouble("next_rank_progress_percent", 0.0) / 100.0).toFloat().coerceIn(0f, 1f)
        val isDiamondPlus = rk.optDouble("min_usd", 0.0) >= 50000.0

        // Hero Rank Card
        item {
            Card(shape = RoundedCornerShape(22.dp)) {
                Column(
                    Modifier
                        .fillMaxWidth()
                        .background(Brush.linearGradient(listOf(Color(0xFF271B5E), Color(0xFF4F35C8), Color(0xFF7C3AED))))
                        .padding(18.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        Surface(
                            color = Color.White.copy(alpha = 0.18f),
                            shape = RoundedCornerShape(999.dp),
                            border = BorderStroke(1.dp, Color.White.copy(alpha = 0.3f)),
                        ) {
                            Text(
                                "${rk.optString("badge_icon", "🌱")} ${rk.optString("name", "Starter")} Networker",
                                modifier = Modifier.padding(horizontal = 11.dp, vertical = 4.dp),
                                color = Color.White,
                                fontSize = 11.5.sp,
                                fontWeight = FontWeight.ExtraBold,
                            )
                        }
                        Spacer(Modifier.weight(1f))
                        TextButton(onClick = { reloadKey++ }) { Text("↻ Refresh", color = Color.White) }
                    }
                    if (hon != null) {
                        Text(
                            "🏅 Honorary: ${hon.optString("name")} (separately recognised)",
                            color = Color(0xFFFDE68A),
                            fontSize = 11.sp,
                            fontWeight = FontWeight.Bold,
                        )
                    }
                    Text(
                        "Lifetime Eligible Net Sales: ${v318Usd(prof.optDouble("lifetime_eligible_sales_usd", 0.0))}",
                        color = Color.White,
                        fontSize = 18.sp,
                        fontWeight = FontWeight.Black,
                    )
                    Text(
                        if (nxt != null) {
                            "Next rank: ${nxt.optString("name")} (${v318Usd(nxt.optDouble("min_usd"))}) · ${prof.optDouble("next_rank_progress_percent", 0.0)}% · Remaining ${v318Usd(prof.optDouble("next_rank_remaining_usd"))}"
                        } else {
                            "Top achievement tier reached!"
                        },
                        color = Color.White.copy(alpha = 0.9f),
                        fontSize = 12.sp,
                    )
                    LinearProgressIndicator(
                        progress = { pct },
                        modifier = Modifier.fillMaxWidth().height(8.dp),
                        color = Color(0xFF34D399),
                        trackColor = Color.White.copy(alpha = 0.22f),
                    )
                    Text(
                        "Benefit: ${rk.optString("benefit_summary", "Networker dashboard")} · Highest: ${hi.optString("name", "Starter")} · Status: ${prof.optString("status")}",
                        color = Color.White.copy(alpha = 0.85f),
                        fontSize = 11.sp,
                    )
                }
            }
        }

        if (busy) item { LinearProgressIndicator(Modifier.fillMaxWidth()) }

        // Tabs + Period filter
        item {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    listOf("overview" to "Overview", "requests" to "Requests", "leaderboard" to "Leaderboard").forEach { (k, lbl) ->
                        FilterChip(
                            selected = tab == k,
                            onClick = { tab = k },
                            label = { Text(lbl, fontSize = 11.5.sp) },
                            modifier = Modifier.weight(1f),
                        )
                    }
                }
                LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    items(listOf("all" to "All time", "today" to "Today", "week" to "Week", "month" to "Month", "last_month" to "Last month")) { (k, lbl) ->
                        FilterChip(selected = period == k, onClick = { period = k }, label = { Text(lbl, fontSize = 11.sp) })
                    }
                }
            }
        }

        if (tab == "overview") {
            item {
                val refLink = d.optString("referral_link", "")
                Card(shape = RoundedCornerShape(16.dp)) {
                    Row(Modifier.fillMaxWidth().padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text("Your Referral Link", fontWeight = FontWeight.Bold, fontSize = 13.sp)
                            Text(refLink, fontSize = 11.sp, color = v318Muted)
                        }
                        Button(onClick = { v318Copy(ctx, "Referral link", refLink) }) { Text("Copy") }
                    }
                }
            }
            item {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Card(Modifier.weight(1f), shape = RoundedCornerShape(16.dp)) {
                        Column(Modifier.padding(12.dp)) {
                            Text("DIRECT REFERRALS", fontSize = 10.sp, fontWeight = FontWeight.Bold, color = v318Muted)
                            Text("${acq.optInt("direct_registrations", 0)}", fontSize = 20.sp, fontWeight = FontWeight.Black)
                            Text("Conv: ${acq.optDouble("conversion_rate_percent", 0.0)}% · Ver: ${acq.optInt("verified_referrals", 0)}", fontSize = 10.5.sp, color = v318Muted)
                        }
                    }
                    Card(Modifier.weight(1f), shape = RoundedCornerShape(16.dp)) {
                        Column(Modifier.padding(12.dp)) {
                            Text("NET ELIGIBLE SALES", fontSize = 10.sp, fontWeight = FontWeight.Bold, color = v318Muted)
                            Text(v318Usd(pkg.optDouble("net_eligible_sales_usd", 0.0)), fontSize = 18.sp, fontWeight = FontWeight.Black)
                            Text("${pkg.optInt("purchases", 0)} paid · ${pkg.optInt("unpaid_orders", 0)} unpaid", fontSize = 10.5.sp, color = v318Muted)
                        }
                    }
                }
            }
            item {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Card(Modifier.weight(1f), shape = RoundedCornerShape(16.dp)) {
                        Column(Modifier.padding(12.dp)) {
                            Text("PAYING CUSTOMERS", fontSize = 10.sp, fontWeight = FontWeight.Bold, color = v318Muted)
                            Text("${acq.optInt("paying_customers", 0)}", fontSize = 20.sp, fontWeight = FontWeight.Black)
                            Text("Active packages: ${acq.optInt("active_customers", 0)}", fontSize = 10.5.sp, color = v318Muted)
                        }
                    }
                    Card(Modifier.weight(1f), shape = RoundedCornerShape(16.dp)) {
                        Column(Modifier.padding(12.dp)) {
                            Text("COMMISSIONS", fontSize = 10.sp, fontWeight = FontWeight.Bold, color = v318Muted)
                            Text("${v318Q(comm.optDouble("earned_q", 0.0))} Q", fontSize = 18.sp, fontWeight = FontWeight.Black)
                            Text("Paid ${v318Q(comm.optDouble("paid_q", 0.0))} · Pend ${v318Q(comm.optDouble("pending_q", 0.0))}", fontSize = 10.5.sp, color = v318Muted)
                        }
                    }
                }
            }

            val refs = an.optJSONArray("referrals").toObjList318()
            item {
                Text("Direct Referrals (${refs.size})", fontWeight = FontWeight.Bold, fontSize = 15.sp, modifier = Modifier.padding(top = 4.dp))
                Text("Privacy boundary: only direct business metrics are shown (no customer chats, credentials or wallet balances).", fontSize = 11.sp, color = v318Muted)
            }
            if (refs.isEmpty()) {
                item { Text("No direct referrals recorded for this period yet.", fontSize = 12.sp, color = v318Muted) }
            } else {
                items(refs) { r ->
                    Card(shape = RoundedCornerShape(14.dp)) {
                        Row(Modifier.fillMaxWidth().padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text("@${r.optString("username")} ${if (r.optBoolean("verified")) "✓" else ""}", fontWeight = FontWeight.Bold, fontSize = 13.5.sp)
                                Text("${r.optInt("purchase_count", 0)} purchase(s) · Comm ${v318Q(r.optDouble("commission_q", 0.0))} Q", fontSize = 11.sp, color = v318Muted)
                            }
                            Text(v318Usd(r.optDouble("net_sales_usd", 0.0)), fontWeight = FontWeight.Bold, color = v318Purple)
                        }
                    }
                }
            }
        } else if (tab == "requests") {
            item {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Card(Modifier.weight(1f), shape = RoundedCornerShape(16.dp)) {
                        Column(Modifier.padding(12.dp)) {
                            Text("AVAILABLE Q ECONOMY", fontSize = 10.sp, fontWeight = FontWeight.Bold, color = v318Muted)
                            Text("${v318Q(bal.optDouble("available_q", 0.0))} Q", fontSize = 18.sp, fontWeight = FontWeight.Black)
                            Text("Separate from Q Predict", fontSize = 10.sp, color = v318Muted)
                        }
                    }
                    Card(Modifier.weight(1f), shape = RoundedCornerShape(16.dp)) {
                        Column(Modifier.padding(12.dp)) {
                            Text("RESERVED Q (PENDING)", fontSize = 10.sp, fontWeight = FontWeight.Bold, color = v318Muted)
                            Text("${v318Q(bal.optDouble("total_reserved_q", 0.0))} Q", fontSize = 18.sp, fontWeight = FontWeight.Black)
                            Text("Limit: ${v318Q(prof.optDouble("daily_transfer_limit_q", 0.0))} Q/day", fontSize = 10.sp, color = v318Muted)
                        }
                    }
                }
            }

            // Q Transfer Request Form
            item {
                Card(shape = RoundedCornerShape(16.dp)) {
                    Column(Modifier.fillMaxWidth().padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("Request Q Transfer (Master Admin Approval)", fontWeight = FontWeight.Bold, fontSize = 15.sp)
                        Text("Requested Q is reserved atomically until Master Admin approves or rejects.", fontSize = 11.sp, color = v318Muted)
                        if (prof.optString("status") != "ACTIVE" || !prof.optBoolean("can_request_transfer", false)) {
                            Text("Transfer requests are currently disabled for your account.", color = MaterialTheme.colorScheme.error, fontSize = 12.sp)
                        } else {
                            OutlinedTextField(trRecip, { trRecip = it }, Modifier.fillMaxWidth(), label = { Text("Recipient @username") }, singleLine = true)
                            OutlinedTextField(trAmount, { trAmount = it }, Modifier.fillMaxWidth(), label = { Text("Amount (Q)") }, singleLine = true)
                            OutlinedTextField(trPurpose, { trPurpose = it }, Modifier.fillMaxWidth(), label = { Text("Purpose") }, singleLine = true)
                            OutlinedTextField(trNote, { trNote = it }, Modifier.fillMaxWidth(), label = { Text("Optional note") }, singleLine = true)
                            Button(
                                onClick = {
                                    if (busy) return@Button
                                    busy = true
                                    scope.launch {
                                        try {
                                            val payload = JSONObject().apply {
                                                put("recipient_username", trRecip.trim())
                                                put("amount_q", trAmount.trim())
                                                put("purpose", trPurpose.trim())
                                                put("note", trNote.trim())
                                                put("idempotency_key", "ntr_${UUID.randomUUID().toString().replace("-", "").take(20)}")
                                            }
                                            v318Call(ctx, "/v318/networker/transfers", payload, "POST")
                                            trRecip = ""; trAmount = ""; trPurpose = ""; trNote = ""
                                            Toast.makeText(ctx, "Transfer request submitted — Q reserved", Toast.LENGTH_SHORT).show()
                                            reloadKey++
                                        } catch (e: Exception) {
                                            Toast.makeText(ctx, e.message ?: "Request failed", Toast.LENGTH_LONG).show()
                                        } finally {
                                            busy = false
                                        }
                                    }
                                },
                                enabled = !busy && trRecip.isNotBlank() && trAmount.isNotBlank() && trPurpose.length >= 3,
                                modifier = Modifier.fillMaxWidth(),
                            ) { Text("Submit Transfer Request") }
                        }
                    }
                }
            }

            // Withdrawal Request Form
            item {
                Card(shape = RoundedCornerShape(16.dp)) {
                    Column(Modifier.fillMaxWidth().padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("Request Withdrawal", fontWeight = FontWeight.Bold, fontSize = 15.sp)
                        if (!bal.optBoolean("withdrawals_globally_enabled", false)) {
                            Text("Withdrawals remain disabled pending operator & compliance activation.", fontSize = 12.sp, color = v318Muted)
                        } else if (prof.optString("status") != "ACTIVE" || !prof.optBoolean("can_request_withdrawal", false)) {
                            Text("Withdrawal requests are disabled for your account.", color = MaterialTheme.colorScheme.error, fontSize = 12.sp)
                        } else {
                            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                listOf("USDT_TRC20" to "TRC20", "USDT_BEP20" to "BEP20", "BANK_MANUAL" to "Bank").forEach { (k, l) ->
                                    FilterChip(wdMethod == k, { wdMethod = k }, label = { Text(l, fontSize = 11.sp) })
                                }
                            }
                            OutlinedTextField(wdAmount, { wdAmount = it }, Modifier.fillMaxWidth(), label = { Text("Amount (Q)") }, singleLine = true)
                            OutlinedTextField(wdDest, { wdDest = it }, Modifier.fillMaxWidth(), label = { Text("Destination wallet / details") }, singleLine = true)
                            OutlinedTextField(wdNote, { wdNote = it }, Modifier.fillMaxWidth(), label = { Text("Optional note") }, singleLine = true)
                            Button(
                                onClick = {
                                    if (busy) return@Button
                                    busy = true
                                    scope.launch {
                                        try {
                                            val payload = JSONObject().apply {
                                                put("amount_q", wdAmount.trim())
                                                put("payout_method", wdMethod)
                                                put("destination", wdDest.trim())
                                                put("note", wdNote.trim())
                                                put("idempotency_key", "nwr_${UUID.randomUUID().toString().replace("-", "").take(20)}")
                                            }
                                            v318Call(ctx, "/v318/networker/withdrawals", payload, "POST")
                                            wdAmount = ""; wdDest = ""; wdNote = ""
                                            Toast.makeText(ctx, "Withdrawal request submitted — Q reserved", Toast.LENGTH_SHORT).show()
                                            reloadKey++
                                        } catch (e: Exception) {
                                            Toast.makeText(ctx, e.message ?: "Request failed", Toast.LENGTH_LONG).show()
                                        } finally {
                                            busy = false
                                        }
                                    }
                                },
                                enabled = !busy && wdAmount.isNotBlank() && wdDest.length >= 6,
                                modifier = Modifier.fillMaxWidth(),
                            ) { Text("Submit Withdrawal Request") }
                        }
                    }
                }
            }

            val trs = d.optJSONArray("transfers").toObjList318()
            item { Text("My Transfer Requests (${trs.size})", fontWeight = FontWeight.Bold, fontSize = 14.sp) }
            items(trs) { t ->
                val st = t.optString("status")
                Card(shape = RoundedCornerShape(14.dp)) {
                    Row(Modifier.fillMaxWidth().padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text("${t.optString("request_code")} · ${v318Q(t.optDouble("amount_q"))} Q → @${t.optString("recipient_username")}", fontWeight = FontWeight.Bold, fontSize = 12.5.sp)
                            Text("${t.optString("purpose")} · $st", fontSize = 11.sp, color = v318Muted)
                            val ar = t.optString("admin_reason", "")
                            if (ar.isNotBlank()) Text("Admin: $ar", fontSize = 10.5.sp, color = v318Muted)
                        }
                        if (st == "REQUESTED" || st == "INFO_REQUIRED") {
                            TextButton(onClick = {
                                scope.launch {
                                    try {
                                        v318Call(ctx, "/v318/networker/transfers/${t.optInt("id")}/cancel", JSONObject(), "POST")
                                        Toast.makeText(ctx, "Transfer cancelled & Q returned", Toast.LENGTH_SHORT).show()
                                        reloadKey++
                                    } catch (e: Exception) {
                                        Toast.makeText(ctx, e.message ?: "Cancel failed", Toast.LENGTH_SHORT).show()
                                    }
                                }
                            }) { Text("Cancel") }
                        }
                    }
                }
            }

            val wds = d.optJSONArray("withdrawals").toObjList318()
            item { Text("My Withdrawal Requests (${wds.size})", fontWeight = FontWeight.Bold, fontSize = 14.sp) }
            items(wds) { w ->
                Card(shape = RoundedCornerShape(14.dp)) {
                    Column(Modifier.fillMaxWidth().padding(12.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        Text("${w.optString("request_code")} · ${v318Q(w.optDouble("amount_q"))} Q (${w.optString("status")})", fontWeight = FontWeight.Bold, fontSize = 12.5.sp)
                        Text("${w.optString("payout_method")} · ${w.optString("destination_masked")} · Est ${v318Usd(w.optDouble("payout_usd"))}", fontSize = 11.sp, color = v318Muted)
                        val ref = w.optString("external_tx_ref", "")
                        if (ref.isNotBlank()) Text("TX: $ref", fontSize = 10.5.sp, color = v318Purple)
                    }
                }
            }
        } else {
            val lb = d.optJSONObject("leaderboard") ?: JSONObject()
            val lbItems = lb.optJSONArray("items").toObjList318()
            val myEntry = lb.optJSONObject("my_entry")
            item {
                Card(shape = RoundedCornerShape(16.dp)) {
                    Column(Modifier.fillMaxWidth().padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text("Community Leaderboard ($period)", fontWeight = FontWeight.Bold, fontSize = 15.sp)
                        Text(
                            if (myEntry != null) "Your position: #${myEntry.optInt("position")} · ${v318Usd(myEntry.optDouble("period_net_sales_usd"))}" else "Anonymised leaderboard (Australia/Sydney periods).",
                            fontSize = 12.sp,
                            color = v318Muted,
                        )
                        if (isDiamondPlus) {
                            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                                Text("Featured Profile (opt-in)", modifier = Modifier.weight(1f), fontSize = 12.5.sp, fontWeight = FontWeight.SemiBold)
                                Switch(
                                    checked = prof.optBoolean("featured_profile_opt_in", false),
                                    onCheckedChange = { checked ->
                                        scope.launch {
                                            runCatching {
                                                v318Call(ctx, "/v318/networker/featured-opt-in", JSONObject().put("featured_profile_opt_in", checked), "POST")
                                            }.onSuccess { reloadKey++ }
                                        }
                                    },
                                )
                            }
                        } else {
                            Text("Featured Profile opt-in unlocks at Diamond ($50,000).", fontSize = 11.sp, color = v318Muted)
                        }
                    }
                }
            }
            items(lbItems) { item ->
                val irk = item.optJSONObject("rank") ?: JSONObject()
                val isMe = item.optBoolean("is_me", false)
                Card(
                    shape = RoundedCornerShape(14.dp),
                    colors = CardDefaults.cardColors(containerColor = if (isMe) Color(0xFFF3F0FF) else Color.White),
                ) {
                    Row(Modifier.fillMaxWidth().padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text("#${item.optInt("position")} · ${item.optString("label")}", fontWeight = FontWeight.Bold, fontSize = 13.sp)
                            Text("${irk.optString("badge_icon", "")} ${irk.optString("name", "Starter")} · ${item.optInt("paying_customers")} customers", fontSize = 11.sp, color = v318Muted)
                        }
                        Text(v318Usd(item.optDouble("period_net_sales_usd")), fontWeight = FontWeight.Bold, color = v318Purple)
                    }
                }
            }
            val hist = d.optJSONArray("rank_history").toObjList318()
            item { Text("Rank & Achievement History (${hist.size})", fontWeight = FontWeight.Bold, fontSize = 14.sp, modifier = Modifier.padding(top = 6.dp)) }
            items(hist) { e ->
                Card(shape = RoundedCornerShape(14.dp)) {
                    Column(Modifier.fillMaxWidth().padding(12.dp)) {
                        Text("${e.optString("event_type")}: ${e.optString("previous_rank_code")} → ${e.optString("new_rank_code")}", fontWeight = FontWeight.Bold, fontSize = 12.5.sp)
                        Text("Qualifying sales: ${v318Usd(e.optDouble("qualifying_sales_usd"))} · ${e.optString("reason")}", fontSize = 11.sp, color = v318Muted)
                    }
                }
            }
        }
    }
}
