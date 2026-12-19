package com.lemmiq.app

import android.app.Activity
import android.app.AlertDialog
import android.net.Uri
import android.view.WindowManager
import androidx.browser.customtabs.CustomTabsClient
import androidx.browser.customtabs.CustomTabsIntent
import java.net.URI
import java.util.Locale

/** Never load a third-party page in the vault WebView. Use only a verified ephemeral-capable provider. */
internal object PrivateBrowser {
    private const val PROVIDER = "com.android.chrome"

    // The WebView supplies the canonical HTTPS address shown in the review pane.
    // Reject credentials, private schemes, non-standard ports and ambiguous authorities.
    fun validated(raw: String): URI? = runCatching {
        require(raw.length in 10..4096 && raw.all { it.code in 33..126 && it != '\\' })
        val dest = URI(raw)
        val host = requireNotNull(dest.host).lowercase(Locale.ROOT)
        require(dest.scheme == "https" && dest.rawUserInfo == null && dest.port == -1)
        require(dest.rawAuthority == host && host.length <= 253 && host.contains('.'))
        require(host.split('.').all { it.isNotEmpty() && it.length <= 63 && !it.startsWith("xn--") })
        require(host.last().isLetter() && !host.endsWith(".local") && !host.endsWith(".localhost"))
        dest
    }.getOrNull()

    fun open(activity: Activity, raw: String) {
        val destination = validated(raw)
        fun alert(title: String, details: String) {
            if (!activity.isFinishing && !activity.isDestroyed)
                AlertDialog.Builder(activity).setTitle(title).setMessage(details)
                    .setPositiveButton("Close", null).show()
        }
        if (destination == null) {
            alert("Check this address", "Use a complete HTTPS address with a standard domain name.")
            return
        }
        val supported = runCatching {
            CustomTabsClient.isEphemeralBrowsingSupported(activity, PROVIDER)
        }.getOrDefault(false)
        if (!supported) {
            alert("Private tab unavailable", "A version of Chrome supporting ephemeral tabs is required. No website was opened.")
            return
        }
        val dialog = AlertDialog.Builder(activity)
            .setTitle(destination.host)
            .setMessage("Open in a temporary Chrome tab? LEMMIQ will not fill or collect passwords. The site can keep anything you submit. Close the tab when finished.")
            .setNegativeButton("Cancel", null)
            .setPositiveButton("Open privately") { _, _ ->
                runCatching {
                    val tab = CustomTabsIntent.Builder().setEphemeralBrowsingEnabled(true)
                        .setShowTitle(true).setUrlBarHidingEnabled(false).build()
                    tab.intent.setPackage(PROVIDER)
                    tab.launchUrl(activity, Uri.parse(destination.toASCIIString()))
                }.onFailure {
                    alert("Unable to open a private tab", "Check your browser and try again.")
                }
            }.create()
        dialog.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        dialog.show()
    }
}
