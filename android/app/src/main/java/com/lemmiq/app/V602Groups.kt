package com.lemmiq.app

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.widget.Toast
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.google.gson.Gson
import com.google.gson.JsonObject
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.net.URLEncoder

private val G602Purple = Color(0xFF6C4DFF)
private val G602Soft = Color(0xFFF1EDFF)
private val G602Muted = Color(0xFF6F7286)
private val G602Ink = Color(0xFF191A24)

data class GroupPinned602Dto(
    val message_id: Int = 0,
    val text: String = "",
    val sender_name: String = "",
    val pinned_by_name: String = "",
)

data class GroupJoinReq602Dto(
    val id: Int = 0,
    val user_id: Int = 0,
    val username: String = "",
    val display_name: String = "",
    val created_at: String = "",
)

data class GroupReaction602Dto(
    val emoji: String = "",
    val count: Int = 0,
    val mine: Boolean = false,
)

data class GroupReply602Dto(
    val reply_to_id: Int = 0,
    val sender_name: String = "",
    val text: String = "",
)

data class GroupPollOption602Dto(
    val index: Int = 0,
    val text: String = "",
    val votes: Int = 0,
    val percent: Double = 0.0,
    val mine: Boolean = false,
)

data class GroupPoll602Dto(
    val id: Int = 0,
    val group_id: Int = 0,
    val message_id: Int? = null,
    val question: String = "",
    val allows_multiple: Boolean = false,
    val closed: Boolean = false,
    val total_votes: Int = 0,
    val creator_name: String = "",
    val can_close: Boolean = false,
    val options: List<GroupPollOption602Dto> = emptyList(),
)

data class GroupMeta602Dto(
    val group_id: Int = 0,
    val name: String = "",
    val description: String = "",
    val role: String = "MEMBER",
    val member_count: Int = 0,
    val invite_code: String = "",
    val invite_url: String = "",
    val invite_enabled: Boolean = true,
    val approval_required: Boolean = false,
    val admins_only_send: Boolean = false,
    val can_send: Boolean = true,
    val pinned: GroupPinned602Dto? = null,
    val pending_requests: List<GroupJoinReq602Dto> = emptyList(),
    val pending_request_count: Int = 0,
    val reactions: Map<String, List<GroupReaction602Dto>> = emptyMap(),
    val replies: Map<String, GroupReply602Dto> = emptyMap(),
    val polls: Map<String, GroupPoll602Dto> = emptyMap(),
)

data class GroupInvitePreview602Dto(
    val group_id: Int = 0,
    val name: String = "",
    val description: String = "",
    val member_count: Int = 0,
    val invite_code: String = "",
    val approval_required: Boolean = false,
    val admins_only_send: Boolean = false,
    val already_member: Boolean = false,
    val pending_request: Boolean = false,
)

data class GroupInviteJoinResult602Dto(
    val status: String = "",
    val group_id: Int = 0,
    val group_name: String = "",
)

data class GroupSearchMsg602Dto(
    val id: Int = 0,
    val sender_name: String = "",
    val text: String = "",
    val created_at: String = "",
)

object V602GroupApi {
    private val gson = Gson()
    private val jsonType = "application/json; charset=utf-8".toMediaType()
    private val base get() = BuildConfig.API_BASE_URL.trimEnd('/')

    private fun extractCode(raw: String): String {
        val s = raw.trim()
        val m = Regex("(?:join-group=|join_group=|/join-group/)([A-Za-z0-9_-]{4,40})").find(s)
        return m?.groupValues?.get(1) ?: s.replace(Regex("[^A-Za-z0-9_-]"), "").take(40)
    }

    private suspend fun callRaw(ctx: Context, method: String, path: String, bodyObj: Any? = null): String = withContext(Dispatchers.IO) {
        val tok = SessionStore(ctx).token ?: throw IllegalStateException("Please sign in first")
        val rb = Request.Builder().url("$base$path").header("Authorization", "Bearer $tok")
        when (method) {
            "GET" -> rb.get()
            "POST" -> rb.post((if (bodyObj != null) gson.toJson(bodyObj) else "{}").toRequestBody(jsonType))
            "PUT" -> rb.put((if (bodyObj != null) gson.toJson(bodyObj) else "{}").toRequestBody(jsonType))
            else -> rb.get()
        }
        LemmiqHttp.client.newCall(rb.build()).execute().use { resp ->
            val txt = resp.body.string()
            if (!resp.isSuccessful) {
                val msg = runCatching { gson.fromJson(txt, JsonObject::class.java)?.get("detail")?.asString }.getOrNull()
                throw IllegalStateException(msg?.takeIf { it.isNotBlank() } ?: "Request failed (${resp.code})")
            }
            txt
        }
    }

    suspend fun fetchMeta(ctx: Context, gid: Int): GroupMeta602Dto =
        gson.fromJson(callRaw(ctx, "GET", "/v602/groups/$gid/meta"), GroupMeta602Dto::class.java)

    suspend fun updateMeta(
        ctx: Context,
        gid: Int,
        name: String,
        description: String,
        inviteEnabled: Boolean,
        approvalRequired: Boolean,
        adminsOnlySend: Boolean,
    ): GroupMeta602Dto = gson.fromJson(
        callRaw(
            ctx, "PUT", "/v602/groups/$gid/meta",
            mapOf(
                "name" to name.trim(),
                "description" to description.trim(),
                "invite_enabled" to inviteEnabled,
                "approval_required" to approvalRequired,
                "admins_only_send" to adminsOnlySend,
            )
        ),
        GroupMeta602Dto::class.java
    )

    suspend fun resetInvite(ctx: Context, gid: Int): GroupMeta602Dto =
        gson.fromJson(callRaw(ctx, "POST", "/v602/groups/$gid/invite/reset"), GroupMeta602Dto::class.java)

    suspend fun previewInvite(ctx: Context, rawCode: String): GroupInvitePreview602Dto {
        val code = extractCode(rawCode)
        require(code.isNotBlank()) { "Enter a valid invite link or code" }
        val enc = URLEncoder.encode(code, "UTF-8")
        return gson.fromJson(callRaw(ctx, "GET", "/v602/groups/invite/$enc"), GroupInvitePreview602Dto::class.java)
    }

    suspend fun joinInvite(ctx: Context, rawCode: String): GroupInviteJoinResult602Dto {
        val code = extractCode(rawCode)
        val enc = URLEncoder.encode(code, "UTF-8")
        return gson.fromJson(callRaw(ctx, "POST", "/v602/groups/invite/$enc/join"), GroupInviteJoinResult602Dto::class.java)
    }

    suspend fun decideRequest(ctx: Context, gid: Int, reqId: Int, action: String): GroupMeta602Dto =
        gson.fromJson(
            callRaw(ctx, "POST", "/v602/groups/$gid/requests/$reqId/decide", mapOf("action" to action)),
            GroupMeta602Dto::class.java
        )

    suspend fun pinMessage(ctx: Context, gid: Int, messageId: Int?): GroupMeta602Dto =
        gson.fromJson(
            callRaw(ctx, "POST", "/v602/groups/$gid/pin", mapOf("message_id" to messageId)),
            GroupMeta602Dto::class.java
        )

    suspend fun reactMessage(ctx: Context, gid: Int, messageId: Int, emoji: String) {
        callRaw(ctx, "POST", "/v602/groups/$gid/messages/$messageId/react", mapOf("emoji" to emoji))
    }

    suspend fun sendReply(ctx: Context, gid: Int, text: String, replyToId: Int?) {
        callRaw(ctx, "POST", "/v602/groups/$gid/messages/reply", mapOf("text" to text, "reply_to_id" to replyToId))
    }

    suspend fun createPoll(ctx: Context, gid: Int, question: String, options: List<String>, allowsMultiple: Boolean) {
        callRaw(
            ctx, "POST", "/v602/groups/$gid/polls",
            mapOf("question" to question, "options" to options, "allows_multiple" to allowsMultiple)
        )
    }

    suspend fun votePoll(ctx: Context, gid: Int, pollId: Int, optionIndex: Int): GroupPoll602Dto =
        gson.fromJson(
            callRaw(ctx, "POST", "/v602/groups/$gid/polls/$pollId/vote", mapOf("option_index" to optionIndex)),
            GroupPoll602Dto::class.java
        )

    suspend fun closePoll(ctx: Context, gid: Int, pollId: Int): GroupPoll602Dto =
        gson.fromJson(
            callRaw(ctx, "POST", "/v602/groups/$gid/polls/$pollId/close"),
            GroupPoll602Dto::class.java
        )

    suspend fun searchMessages(ctx: Context, gid: Int, query: String): List<GroupSearchMsg602Dto> {
        val enc = URLEncoder.encode(query.trim(), "UTF-8")
        val raw = callRaw(ctx, "GET", "/v602/groups/$gid/search?q=$enc")
        return gson.fromJson(raw, Array<GroupSearchMsg602Dto>::class.java)?.toList() ?: emptyList()
    }

    suspend fun leaveGroup(ctx: Context, gid: Int) {
        callRaw(ctx, "POST", "/v602/groups/$gid/leave")
    }
}

@Composable
fun V602JoinGroupDialog(vm: LemmiqViewModel, initialCode: String = "", onDismiss: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var input by remember { mutableStateOf(initialCode) }
    var busy by remember { mutableStateOf(false) }
    var err by remember { mutableStateOf<String?>(null) }
    var preview by remember { mutableStateOf<GroupInvitePreview602Dto?>(null) }

    fun loadPreview(raw: String) {
        scope.launch {
            busy = true; err = null
            runCatching { V602GroupApi.previewInvite(ctx, raw) }
                .onSuccess { preview = it }
                .onFailure { err = it.message ?: "Invalid invite link" }
            busy = false
        }
    }

    LaunchedEffect(initialCode) {
        if (initialCode.isNotBlank()) loadPreview(initialCode)
    }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("🔗 Join Group by Link") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Paste a LEMMIQ group invite link or code.", fontSize = 12.sp, color = G602Muted)
                OutlinedTextField(
                    value = input,
                    onValueChange = { input = it; preview = null; err = null },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                    placeholder = { Text("https://app.lemmiq.com/web/#join-group=...") }
                )
                if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
                err?.let { Text(it, color = Color(0xFFC62828), fontSize = 12.sp) }
                preview?.let { p ->
                    Surface(shape = RoundedCornerShape(14.dp), color = G602Soft, modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Text(p.name, fontWeight = FontWeight.Bold, fontSize = 16.sp)
                            Text(
                                "${p.member_count} member(s)" +
                                    (if (p.admins_only_send) " · 📣 Announcements" else "") +
                                    (if (p.approval_required) " · 🔒 Admin approval" else ""),
                                fontSize = 11.sp, color = G602Muted
                            )
                            if (p.description.isNotBlank()) Text(p.description, fontSize = 12.sp)
                            if (p.pending_request) Text("⏳ Your join request is pending admin approval.", fontSize = 11.sp, color = G602Purple)
                        }
                    }
                }
            }
        },
        confirmButton = {
            val p = preview
            if (p == null) {
                Button(onClick = { loadPreview(input) }, enabled = input.isNotBlank() && !busy) { Text("Preview") }
            } else if (p.pending_request) {
                TextButton(onClick = onDismiss) { Text("OK") }
            } else {
                Button(onClick = {
                    scope.launch {
                        busy = true; err = null
                        if (p.already_member) {
                            vm.refreshGroups()
                            vm.groups.find { it.id == p.group_id }?.let { vm.openGroup(it) }
                            onDismiss()
                        } else {
                            runCatching { V602GroupApi.joinInvite(ctx, p.invite_code) }
                                .onSuccess { res ->
                                    if (res.status == "PENDING_APPROVAL") {
                                        Toast.makeText(ctx, "Join request sent for admin approval", Toast.LENGTH_LONG).show()
                                    } else {
                                        Toast.makeText(ctx, "Joined ${res.group_name}!", Toast.LENGTH_SHORT).show()
                                        vm.refreshGroups()
                                    }
                                    onDismiss()
                                }
                                .onFailure { err = it.message ?: "Unable to join group" }
                        }
                        busy = false
                    }
                }, enabled = !busy) {
                    Text(if (p.already_member) "Open Group" else if (p.approval_required) "Request to Join" else "Join Group")
                }
            }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Close") } }
    )
}

@Composable
fun V602PinnedBanner(pinned: GroupPinned602Dto, isAdmin: Boolean, onUnpin: () -> Unit) {
    Surface(color = Color(0xFFEEE9FF), modifier = Modifier.fillMaxWidth()) {
        Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Text("📌", fontSize = 14.sp)
            Spacer(Modifier.width(8.dp))
            Column(Modifier.weight(1f)) {
                Text("PINNED · ${pinned.sender_name}", fontSize = 10.sp, fontWeight = FontWeight.Bold, color = G602Purple)
                Text(pinned.text, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            if (isAdmin) {
                Text("✕", fontSize = 14.sp, modifier = Modifier.clickable { onUnpin() }.padding(6.dp), color = G602Muted)
            }
        }
    }
}

@Composable
fun V602PollCard(poll: GroupPoll602Dto, onVote: (Int) -> Unit, onClose: () -> Unit) {
    Surface(
        shape = RoundedCornerShape(14.dp),
        color = Color(0xFFF6F4FF),
        modifier = Modifier.fillMaxWidth().padding(top = 6.dp).border(1.dp, Color(0xFFD6CCFF), RoundedCornerShape(14.dp))
    ) {
        Column(Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
            Text("📊 ${poll.question}", fontWeight = FontWeight.Bold, fontSize = 13.sp, color = G602Ink)
            Text(
                (if (poll.closed) "Poll closed" else if (poll.allows_multiple) "Select one or more" else "Select one") +
                    " · ${poll.total_votes} vote(s)",
                fontSize = 10.sp, color = G602Muted
            )
            poll.options.forEach { opt ->
                val pct = opt.percent.coerceIn(0.0, 100.0).toFloat() / 100f
                Box(
                    Modifier.fillMaxWidth()
                        .clip(RoundedCornerShape(10.dp))
                        .background(Color.White)
                        .border(1.dp, if (opt.mine) G602Purple else Color(0xFFE0DCF5), RoundedCornerShape(10.dp))
                        .clickable(enabled = !poll.closed) { onVote(opt.index) }
                ) {
                    if (pct > 0f) {
                        Box(Modifier.fillMaxWidth(pct).matchParentSize().background(Color(0x286C4CFF)))
                    }
                    Row(Modifier.fillMaxWidth().padding(horizontal = 10.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            (if (opt.mine) "✓ " else "") + opt.text,
                            modifier = Modifier.weight(1f),
                            fontSize = 12.sp,
                            fontWeight = if (opt.mine) FontWeight.Bold else FontWeight.Normal,
                            color = G602Ink
                        )
                        Text("${opt.votes} (${opt.percent.toInt()}%)", fontSize = 11.sp, fontWeight = FontWeight.SemiBold, color = G602Purple)
                    }
                }
            }
            if (!poll.closed && poll.can_close) {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
                    TextButton(onClick = onClose, contentPadding = PaddingValues(horizontal = 8.dp, vertical = 2.dp)) {
                        Text("Close poll", fontSize = 11.sp, color = Color(0xFFB71C1C))
                    }
                }
            }
        }
    }
}

@Composable
fun V602CreatePollDialog(gid: Int, onCreated: () -> Unit, onDismiss: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var question by remember { mutableStateOf("") }
    val options = remember { mutableStateListOf("", "", "") }
    var multi by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var err by remember { mutableStateOf<String?>(null) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("📊 Create Group Poll") },
        text = {
            LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                item {
                    OutlinedTextField(question, { question = it.take(240) }, Modifier.fillMaxWidth(), label = { Text("Poll question") })
                }
                items(options.size) { idx ->
                    OutlinedTextField(
                        value = options[idx],
                        onValueChange = { options[idx] = it.take(120) },
                        modifier = Modifier.fillMaxWidth(),
                        singleLine = true,
                        label = { Text("Option ${idx + 1}") }
                    )
                }
                if (options.size < 6) {
                    item { TextButton(onClick = { options.add("") }) { Text("+ Add option") } }
                }
                item {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(checked = multi, onCheckedChange = { multi = it })
                        Text("Allow multiple answers", fontSize = 12.sp)
                    }
                }
                err?.let { e -> item { Text(e, color = Color(0xFFC62828), fontSize = 12.sp) } }
            }
        },
        confirmButton = {
            Button(onClick = {
                val cleanOpts = options.map { it.trim() }.filter { it.isNotEmpty() }
                if (question.trim().length < 2 || cleanOpts.size < 2) {
                    err = "Enter a question and at least 2 options"
                    return@Button
                }
                scope.launch {
                    busy = true; err = null
                    runCatching { V602GroupApi.createPoll(ctx, gid, question.trim(), cleanOpts, multi) }
                        .onSuccess { onCreated(); onDismiss() }
                        .onFailure { err = it.message ?: "Failed to create poll" }
                    busy = false
                }
            }, enabled = !busy) { Text("Publish Poll") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } }
    )
}

@Composable
fun V602GroupSearchDialog(gid: Int, groupName: String, onDismiss: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var q by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var results by remember { mutableStateOf<List<GroupSearchMsg602Dto>>(emptyList()) }
    var searched by remember { mutableStateOf(false) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("🔎 Search · $groupName") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    OutlinedTextField(q, { q = it }, Modifier.weight(1f), singleLine = true, placeholder = { Text("Keywords…") })
                    Button(onClick = {
                        scope.launch {
                            busy = true; searched = true
                            results = runCatching { V602GroupApi.searchMessages(ctx, gid, q) }.getOrDefault(emptyList())
                            busy = false
                        }
                    }, enabled = q.isNotBlank() && !busy) { Text("Go") }
                }
                if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
                LazyColumn(Modifier.heightIn(max = 280.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    if (searched && !busy && results.isEmpty()) {
                        item { Text("No matching messages.", fontSize = 12.sp, color = G602Muted) }
                    }
                    items(results, key = { it.id }) { m ->
                        Surface(shape = RoundedCornerShape(10.dp), color = G602Soft, modifier = Modifier.fillMaxWidth()) {
                            Column(Modifier.padding(9.dp)) {
                                Text(m.sender_name, fontSize = 11.sp, fontWeight = FontWeight.Bold, color = G602Purple)
                                Text(m.text, fontSize = 12.sp)
                            }
                        }
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text("Close") } }
    )
}

@Composable
fun V602GroupInviteOverview(
    vm: LemmiqViewModel,
    g: GroupDto,
    meta: GroupMeta602Dto?,
    loading: Boolean,
    errorText: String?,
    onRetry: () -> Unit,
    onMetaUpdated: (GroupMeta602Dto) -> Unit,
    onLeft: () -> Unit,
) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val isAdmin = g.role == "ADMIN"
    var busy by remember { mutableStateOf(false) }

    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        if (!meta?.description.isNullOrBlank()) {
            Text(meta?.description.orEmpty(), fontSize = 12.sp, color = G602Muted)
        }

        // Hero Invite Link Card
        Surface(shape = RoundedCornerShape(14.dp), color = G602Soft, modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(7.dp)) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
                    Text("🔗 Group Invite Link", fontWeight = FontWeight.Bold, fontSize = 14.sp, color = G602Purple)
                    val badge = when {
                        loading && meta == null -> "LOADING"
                        errorText != null && meta == null -> "RETRY"
                        meta?.invite_url.isNullOrBlank() -> "OFF"
                        meta?.approval_required == true -> "🔒 APPROVAL"
                        else -> "● ACTIVE"
                    }
                    Text(badge, fontSize = 10.sp, fontWeight = FontWeight.Black, color = G602Purple)
                }
                if (loading && meta == null) {
                    LinearProgressIndicator(Modifier.fillMaxWidth())
                    Text("Loading invite link…", fontSize = 11.sp, color = G602Muted)
                } else if (errorText != null && meta == null) {
                    Text(errorText, fontSize = 11.sp, color = Color(0xFFC62828))
                    OutlinedButton(onClick = onRetry) { Text("↻ Retry", fontSize = 11.sp) }
                } else {
                    val url = meta?.invite_url.orEmpty()
                    if (url.isNotBlank()) {
                        Text(
                            "Share this link so people can ${if (meta?.approval_required == true) "request to join" else "join"} on LEMMIQ.",
                            fontSize = 11.sp, color = G602Muted
                        )
                        Surface(shape = RoundedCornerShape(10.dp), color = Color.White, modifier = Modifier.fillMaxWidth()) {
                            Text(url, fontSize = 11.sp, color = G602Ink, modifier = Modifier.padding(9.dp))
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            Button(onClick = {
                                val cb = ctx.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                                cb.setPrimaryClip(ClipData.newPlainText("LEMMIQ Group Invite", url))
                                Toast.makeText(ctx, "Invite link copied", Toast.LENGTH_SHORT).show()
                            }, contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp)) { Text("Copy", fontSize = 11.sp) }
                            OutlinedButton(onClick = {
                                val send = Intent(Intent.ACTION_SEND).apply {
                                    type = "text/plain"
                                    putExtra(Intent.EXTRA_TEXT, "Join \"${meta?.name?.ifBlank { g.name } ?: g.name}\" on LEMMIQ:\n$url")
                                }
                                ctx.startActivity(Intent.createChooser(send, "Share group invite"))
                            }, contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp)) { Text("Share", fontSize = 11.sp) }
                            if (isAdmin) {
                                OutlinedButton(onClick = {
                                    scope.launch {
                                        busy = true
                                        runCatching { V602GroupApi.resetInvite(ctx, g.id) }
                                            .onSuccess { onMetaUpdated(it); Toast.makeText(ctx, "Invite link reset", Toast.LENGTH_SHORT).show() }
                                            .onFailure { Toast.makeText(ctx, it.message ?: "Reset failed", Toast.LENGTH_SHORT).show() }
                                        busy = false
                                    }
                                }, enabled = !busy, contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp)) { Text("↻ Reset", fontSize = 11.sp) }
                            }
                        }
                    } else {
                        Text(
                            if (isAdmin) "Invite link is currently off. Enable it in the Settings tab." else "Invite link is disabled by group admin.",
                            fontSize = 11.sp, color = G602Muted
                        )
                    }
                }
            }
        }

        // Pending Join Requests (Admin only)
        if (isAdmin && (meta?.pending_requests?.isNotEmpty() == true)) {
            Surface(shape = RoundedCornerShape(12.dp), color = Color(0xFFFFF8E1), modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("⏳ Pending Join Requests (${meta.pending_requests.size})", fontWeight = FontWeight.Bold, fontSize = 13.sp)
                    meta.pending_requests.forEach { req ->
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text(req.display_name, fontWeight = FontWeight.SemiBold, fontSize = 12.sp)
                                Text("@${req.username}", fontSize = 10.sp, color = G602Muted)
                            }
                            TextButton(onClick = {
                                scope.launch {
                                    runCatching { V602GroupApi.decideRequest(ctx, g.id, req.id, "APPROVE") }
                                        .onSuccess { onMetaUpdated(it); vm.openGroup(g); Toast.makeText(ctx, "Approved ${req.display_name}", Toast.LENGTH_SHORT).show() }
                                }
                            }) { Text("✓ Approve", fontSize = 11.sp) }
                            TextButton(onClick = {
                                scope.launch {
                                    runCatching { V602GroupApi.decideRequest(ctx, g.id, req.id, "DECLINE") }
                                        .onSuccess { onMetaUpdated(it) }
                                }
                            }) { Text("✕", fontSize = 11.sp, color = Color(0xFFC62828)) }
                        }
                    }
                }
            }
        }

        // Leave Group
        Button(
            onClick = {
                scope.launch {
                    busy = true
                    runCatching { V602GroupApi.leaveGroup(ctx, g.id) }
                        .onSuccess {
                            Toast.makeText(ctx, "You left ${g.name}", Toast.LENGTH_SHORT).show()
                            vm.close()
                            vm.refreshGroups()
                            onLeft()
                        }
                        .onFailure { Toast.makeText(ctx, it.message ?: "Unable to leave group", Toast.LENGTH_SHORT).show() }
                    busy = false
                }
            },
            enabled = !busy,
            colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFD13B50)),
            modifier = Modifier.fillMaxWidth()
        ) { Text("🚪 Leave Group") }
    }
}

@Composable
fun V602GroupPermissionsForm(
    vm: LemmiqViewModel,
    g: GroupDto,
    meta: GroupMeta602Dto?,
    onMetaUpdated: (GroupMeta602Dto) -> Unit,
) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val isAdmin = g.role == "ADMIN"
    var editName by remember(g.id, meta?.name) { mutableStateOf(meta?.name?.ifBlank { g.name } ?: g.name) }
    var editDesc by remember(g.id, meta?.description) { mutableStateOf(meta?.description ?: "") }
    var adminsOnly by remember(g.id, meta?.admins_only_send) { mutableStateOf(meta?.admins_only_send ?: false) }
    var approvalReq by remember(g.id, meta?.approval_required) { mutableStateOf(meta?.approval_required ?: false) }
    var inviteEnabled by remember(g.id, meta?.invite_enabled) { mutableStateOf(meta?.invite_enabled ?: true) }
    var busy by remember { mutableStateOf(false) }

    if (!isAdmin) {
        Text("Only group admins can edit group info and invite permissions.", fontSize = 12.sp, color = G602Muted)
        return
    }
    Surface(shape = RoundedCornerShape(12.dp), color = G602Soft, modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text("Group Info & Permissions", fontWeight = FontWeight.Bold, fontSize = 13.sp)
            OutlinedTextField(editName, { editName = it.take(100) }, Modifier.fillMaxWidth(), singleLine = true, label = { Text("Group name") })
            OutlinedTextField(editDesc, { editDesc = it.take(500) }, Modifier.fillMaxWidth(), minLines = 2, maxLines = 3, label = { Text("Description / rules") })
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text("📣 Only admins can send messages", Modifier.weight(1f), fontSize = 12.sp)
                Switch(checked = adminsOnly, onCheckedChange = { adminsOnly = it })
            }
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text("🔒 Approve new members joining via link", Modifier.weight(1f), fontSize = 12.sp)
                Switch(checked = approvalReq, onCheckedChange = { approvalReq = it })
            }
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text("🔗 Enable invite link", Modifier.weight(1f), fontSize = 12.sp)
                Switch(checked = inviteEnabled, onCheckedChange = { inviteEnabled = it })
            }
            Button(onClick = {
                scope.launch {
                    busy = true
                    runCatching { V602GroupApi.updateMeta(ctx, g.id, editName, editDesc, inviteEnabled, approvalReq, adminsOnly) }
                        .onSuccess {
                            onMetaUpdated(it)
                            vm.refreshGroups()
                            Toast.makeText(ctx, "Group info updated", Toast.LENGTH_SHORT).show()
                        }
                        .onFailure { Toast.makeText(ctx, it.message ?: "Save failed", Toast.LENGTH_SHORT).show() }
                    busy = false
                }
            }, enabled = !busy, modifier = Modifier.fillMaxWidth()) { Text("Save Group Info & Permissions") }
        }
    }
}
