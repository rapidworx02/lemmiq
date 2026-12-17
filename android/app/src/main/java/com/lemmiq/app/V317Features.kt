/* LEMMIQ V3.1.7 — Camera Capture Helper, Trust Wallet-style Credential Backup Gate & Zero-PII Q Predict Verification */
package com.lemmiq.app

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.net.Uri
import android.widget.Toast
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.FileProvider
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.io.File

private val v317Purple = Color(0xFF6C4DFF)
private val v317Soft = Color(0xFFF5F3FF)
private val v317Ink = Color(0xFF17142B)
private val v317Muted = Color(0xFF6B6392)
private val v317Http = LemmiqHttp.client

/** Creates an app-private cache URI via FileProvider for ActivityResultContracts.TakePicture(). */
fun createCameraPhotoUri317(ctx: Context): Uri {
    val file = File(ctx.cacheDir, "lemmiq_cam_${System.currentTimeMillis()}.jpg")
    return FileProvider.getUriForFile(ctx, "${ctx.packageName}.files", file)
}

data class PendingCredentialBackup317(
    val username: String,
    val displayName: String,
    val password: String,
)

private fun copyToClipboard317(ctx: Context, label: String, text: String) {
    val cm = ctx.getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
    cm?.setPrimaryClip(ClipData.newPlainText(label, text))
    Toast.makeText(ctx, "$label copied", Toast.LENGTH_SHORT).show()
}

/**
 * Trust Wallet / MetaMask-style mandatory credential backup screen shown right after account creation.
 */
@Composable
fun V317CredentialBackupScreen(
    backup: PendingCredentialBackup317,
    onConfirmed: () -> Unit,
) {
    val ctx = LocalContext.current
    var showPass by remember { mutableStateOf(true) }
    var acknowledged by remember { mutableStateOf(false) }

    // Prevent accidental back press from skipping credential backup.
    BackHandler(enabled = true) {}

    val handle = "@${backup.username.removePrefix("@")}"

    Box(
        Modifier
            .fillMaxSize()
            .background(Color(0xFF120E29))
            .statusBarsPadding()
            .navigationBarsPadding()
            .padding(18.dp),
        contentAlignment = Alignment.Center,
    ) {
        Card(
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(26.dp),
            colors = CardDefaults.cardColors(containerColor = Color.White),
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .verticalScroll(rememberScrollState())
                    .padding(20.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Surface(
                    color = Color(0xFFFFF4E5),
                    shape = RoundedCornerShape(999.dp),
                    border = BorderStroke(1.dp, Color(0xFFF59E0B)),
                ) {
                    Text(
                        "⚠️ SAVE YOUR CREDENTIALS",
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 5.dp),
                        fontSize = 11.sp,
                        fontWeight = FontWeight.ExtraBold,
                        color = Color(0xFFB45309),
                    )
                }

                Text(
                    "Back up your LEMMIQ login",
                    fontSize = 22.sp,
                    fontWeight = FontWeight.Black,
                    color = v317Ink,
                )

                Surface(
                    color = Color(0xFFFEF2F2),
                    shape = RoundedCornerShape(14.dp),
                    border = BorderStroke(1.dp, Color(0xFFFECACA)),
                ) {
                    Text(
                        "Important — Cannot be recovered: LEMMIQ does not store personal recovery info (no email or phone). If you lose your username or password, you may permanently lose access to your account and wallet. Save them securely now (screenshot, password manager, or written down).",
                        modifier = Modifier.padding(12.dp),
                        fontSize = 12.sp,
                        lineHeight = 17.sp,
                        color = Color(0xFF991B1B),
                    )
                }

                Surface(
                    color = v317Soft,
                    shape = RoundedCornerShape(16.dp),
                    border = BorderStroke(1.5.dp, Color(0xFFDDD6FE)),
                ) {
                    Column(
                        Modifier.fillMaxWidth().padding(12.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        Surface(
                            color = Color.White,
                            shape = RoundedCornerShape(12.dp),
                            border = BorderStroke(1.dp, Color(0xFFE5E0FF)),
                        ) {
                            Row(
                                Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 9.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Column(Modifier.weight(1f)) {
                                    Text("USERNAME", fontSize = 10.sp, fontWeight = FontWeight.Bold, color = v317Muted)
                                    Text(handle, fontSize = 15.sp, fontWeight = FontWeight.Bold, fontFamily = FontFamily.Monospace, color = v317Ink)
                                }
                                TextButton(onClick = { copyToClipboard317(ctx, "Username", handle) }) {
                                    Text("Copy", fontWeight = FontWeight.Bold)
                                }
                            }
                        }

                        Surface(
                            color = Color.White,
                            shape = RoundedCornerShape(12.dp),
                            border = BorderStroke(1.dp, Color(0xFFE5E0FF)),
                        ) {
                            Row(
                                Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 9.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Column(Modifier.weight(1f)) {
                                    Text("PASSWORD", fontSize = 10.sp, fontWeight = FontWeight.Bold, color = v317Muted)
                                    Text(
                                        if (showPass) backup.password else "•".repeat(backup.password.length.coerceAtLeast(8)),
                                        fontSize = 15.sp,
                                        fontWeight = FontWeight.Bold,
                                        fontFamily = FontFamily.Monospace,
                                        color = v317Ink,
                                    )
                                }
                                TextButton(onClick = { showPass = !showPass }) {
                                    Text(if (showPass) "Hide" else "Show", fontSize = 12.sp)
                                }
                                TextButton(onClick = { copyToClipboard317(ctx, "Password", backup.password) }) {
                                    Text("Copy", fontWeight = FontWeight.Bold, fontSize = 12.sp)
                                }
                            }
                        }
                    }
                }

                OutlinedButton(
                    onClick = {
                        val txt = buildString {
                            appendLine("LEMMIQ Account Backup")
                            appendLine("Display Name: ${backup.displayName.ifBlank { backup.username }}")
                            appendLine("Username: $handle")
                            appendLine("Password: ${backup.password}")
                            appendLine()
                            append("Keep this private. LEMMIQ cannot recover lost passwords.")
                        }
                        copyToClipboard317(ctx, "Credentials", txt)
                    },
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(14.dp),
                ) {
                    Text("📋 Copy Both Credentials", fontWeight = FontWeight.Bold)
                }

                Surface(
                    color = Color(0xFFF8F7FC),
                    shape = RoundedCornerShape(14.dp),
                    border = BorderStroke(1.dp, Color(0xFFE4E0F5)),
                    modifier = Modifier.fillMaxWidth().clickable { acknowledged = !acknowledged },
                ) {
                    Row(
                        Modifier.padding(10.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Checkbox(checked = acknowledged, onCheckedChange = { acknowledged = it })
                        Spacer(Modifier.width(6.dp))
                        Text(
                            "I have saved my Username and Password. I understand LEMMIQ cannot recover them if lost.",
                            fontSize = 12.sp,
                            lineHeight = 16.sp,
                            color = v317Ink,
                        )
                    }
                }

                Button(
                    onClick = onConfirmed,
                    enabled = acknowledged,
                    modifier = Modifier.fillMaxWidth().height(50.dp),
                    shape = RoundedCornerShape(16.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = v317Purple),
                ) {
                    Text("I've Saved Them — Continue to LEMMIQ", fontWeight = FontWeight.Bold)
                }
            }
        }
    }
}

private suspend fun submitZeroPiiVerifyRequest317(
    ctx: Context,
    adult: Boolean,
    jurisdiction: Boolean,
    risk: Boolean,
    backup: Boolean,
    inviteRef: String,
): JSONObject = withContext(Dispatchers.IO) {
    val payload = JSONObject().apply {
        put("confirm_adult", adult)
        put("confirm_jurisdiction", jurisdiction)
        put("confirm_risk", risk)
        put("confirm_backup", backup)
        put("invite_ref", inviteRef.trim())
    }
    val req = Request.Builder()
        .url(BuildConfig.API_BASE_URL.trimEnd('/') + "/v21310/predict/verification-request")
        .apply { SessionStore(ctx).token?.let { header("Authorization", "Bearer $it") } }
        .post(payload.toString().toRequestBody("application/json; charset=utf-8".toMediaType()))
        .build()
    v317Http.newCall(req).execute().use { res ->
        val raw = res.body?.string().orEmpty()
        val obj = runCatching { JSONObject(raw) }.getOrElse { JSONObject() }
        if (!res.isSuccessful) throw IllegalStateException(obj.optString("detail", "Request failed (${res.code})"))
        obj
    }
}

/**
 * Zero-PII Q Predict & AI Trading Pools Verification Request Card (100% org.json R8-proof).
 */
@Composable
fun V317ZeroPiiVerifyCard(
    home: JSONObject?,
    onRefresh: () -> Unit,
    onDemo: () -> Unit,
) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val req = home?.optJSONObject("verification_request")
    val status = req?.optString("status", "") ?: ""

    var chkAdult by remember { mutableStateOf(false) }
    var chkJuris by remember { mutableStateOf(false) }
    var chkRisk by remember { mutableStateOf(false) }
    var chkBackup by remember { mutableStateOf(false) }
    var inviteRef by remember(req?.optString("invite_ref")) {
        mutableStateOf(req?.optString("invite_ref", "") ?: "")
    }
    var busy by remember { mutableStateOf(false) }
    var err by remember { mutableStateOf("") }

    Card(shape = RoundedCornerShape(18.dp)) {
        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            if (home == null) {
                Text("Loading Q Wallet…", fontWeight = FontWeight.Bold)
                LinearProgressIndicator(Modifier.fillMaxWidth())
                TextButton(onDemo) { Text("Continue in Demo") }
                return@Column
            }

            Surface(
                color = Color(0xFFECFDF5),
                shape = RoundedCornerShape(999.dp),
                border = BorderStroke(1.dp, Color(0xFFA7F3D0)),
            ) {
                Text(
                    "🔒 Zero Personal Info Required (No Name, Email, Phone or ID)",
                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
                    fontSize = 10.5.sp,
                    fontWeight = FontWeight.Bold,
                    color = Color(0xFF047857),
                )
            }

            if (status == "PENDING") {
                Text("⏳ Verification Request Pending", fontWeight = FontWeight.Bold, fontSize = 17.sp)
                Surface(
                    color = Color(0xFFEFF6FF),
                    shape = RoundedCornerShape(12.dp),
                    border = BorderStroke(1.dp, Color(0xFFBFDBFE)),
                ) {
                    Column(Modifier.fillMaxWidth().padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text(
                            "Your zero-PII Q Predict & AI Trading Pools request is awaiting Master Admin review.",
                            fontSize = 12.5.sp,
                            color = Color(0xFF1E40AF),
                        )
                        val ref = req?.optString("invite_ref", "").orEmpty()
                        if (ref.isNotBlank()) {
                            Text("Reference: $ref", fontSize = 11.sp, color = Color(0xFF1E40AF), fontWeight = FontWeight.SemiBold)
                        }
                    }
                }
                Text(
                    "You will get an update in Q · LEMMIQ Assistant as soon as your access is approved.",
                    fontSize = 11.5.sp,
                    color = v317Muted,
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(onClick = onRefresh) { Text("↻ Check Status") }
                    OutlinedButton(onClick = onDemo) { Text("Continue in Demo") }
                }
                V21312PredictStatusCard()
                return@Column
            }

            Text("Request Q Predict & AI Trading Access", fontWeight = FontWeight.Bold, fontSize = 17.sp)
            Text(
                "Confirm the 4 declarations below to request real Q Wallet access without sharing any personal data.",
                fontSize = 12.sp,
                color = v317Muted,
            )

            if (status == "REJECTED") {
                val note = req?.optString("admin_note", "").orEmpty().ifBlank { "Please review and re-submit below." }
                Surface(
                    color = Color(0xFFFEF2F2),
                    shape = RoundedCornerShape(12.dp),
                    border = BorderStroke(1.dp, Color(0xFFFECACA)),
                ) {
                    Text(
                        "Previous request not approved: $note",
                        modifier = Modifier.padding(10.dp),
                        fontSize = 12.sp,
                        color = Color(0xFF991B1B),
                    )
                }
            }

            @Composable
            fun DeclRow(checked: Boolean, label: String, onToggle: (Boolean) -> Unit) {
                Row(
                    Modifier
                        .fillMaxWidth()
                        .clickable { onToggle(!checked) }
                        .padding(vertical = 2.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Checkbox(checked = checked, onCheckedChange = onToggle)
                    Spacer(Modifier.width(4.dp))
                    Text(label, fontSize = 12.sp, lineHeight = 16.sp)
                }
            }

            DeclRow(chkAdult, "I confirm I am 18+ years old.") { chkAdult = it }
            DeclRow(chkJuris, "I confirm Q Predict & AI Trading Pools are permitted in my jurisdiction.") { chkJuris = it }
            DeclRow(chkRisk, "I understand Q Predict uses a separate Q Wallet and carries financial risk.") { chkRisk = it }
            DeclRow(chkBackup, "I have saved my LEMMIQ username & password (no personal recovery data is stored).") { chkBackup = it }

            OutlinedTextField(
                value = inviteRef,
                onValueChange = { if (it.length <= 120) inviteRef = it },
                modifier = Modifier.fillMaxWidth(),
                label = { Text("Invite code or referrer @handle (optional)") },
                placeholder = { Text("Do NOT enter email, phone, or personal info") },
                singleLine = true,
            )

            if (err.isNotBlank()) {
                Text(err, color = MaterialTheme.colorScheme.error, fontSize = 12.sp)
            }

            Button(
                onClick = {
                    if (busy) return@Button
                    busy = true
                    err = ""
                    scope.launch {
                        try {
                            submitZeroPiiVerifyRequest317(ctx, chkAdult, chkJuris, chkRisk, chkBackup, inviteRef)
                            Toast.makeText(ctx, "Verification request submitted", Toast.LENGTH_SHORT).show()
                            onRefresh()
                        } catch (e: Exception) {
                            err = e.message ?: "Unable to submit request"
                        } finally {
                            busy = false
                        }
                    }
                },
                enabled = !busy && chkAdult && chkJuris && chkRisk && chkBackup,
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(14.dp),
            ) {
                Text(if (busy) "Submitting…" else "Submit Verification Request", fontWeight = FontWeight.Bold)
            }

            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                TextButton(onDemo) { Text("Continue in Demo") }
                TextButton(onRefresh) { Text("Refresh") }
            }
            V21312PredictStatusCard()
        }
    }
}
