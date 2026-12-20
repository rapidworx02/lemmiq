package com.lemmiq.app

import android.Manifest
import android.app.AlertDialog
import android.app.KeyguardManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.CancellationSignal
import android.view.WindowManager
import android.webkit.*
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat

private val sensitive5=Regex("""(?i)\b(?:password|otp|pin|seed phrase|recovery phrase|passport|medicare|bsb|verification code|account number|private key|passphrase)\b|[\w.+-]+@[\w.-]+\.[a-z]{2,}|(?:\+?\d[ .()-]?){9,19}|\b\d{1,5}\s+[a-z ]{2,40}\s+(?:street|st|road|rd|drive|dr|place|pl|avenue|ave|lane|ln)\b|https?://(?:xn--|[^/\s]+@|bit\.ly/|tinyurl\.com/)""")

fun shieldSend(context: Context, text: String, proceed: () -> Unit) {
    if (!sensitive5.containsMatchIn(text)) { proceed(); return }
    AlertDialog.Builder(context).setTitle("Review before sending")
        .setMessage("Q Shield noticed a sensitive detail or link. Never send a password, code or recovery phrase. You can use a protected share for a private detail.")
        .setNegativeButton("Review",null)
        .setPositiveButton("Send anyway") { _,_ -> proceed() }.show()
}

/** Fixed, bundled client. No JS-to-native object, arbitrary URLs or bearer in a URL. */
class ShieldActivity : ComponentActivity() {
    companion object {
        fun open(ctx: Context, cid: Int = 0, section: String = "") {
            ctx.startActivity(Intent(ctx, ShieldActivity::class.java).putExtra("chat",cid).putExtra("section",section))
        }
    }
    private val base=BuildConfig.API_BASE_URL.trimEnd('/')
    private val origin=Uri.parse(base)
    private var web: WebView?=null
    private var pending: PermissionRequest?=null
    private var choose: ValueCallback<Array<Uri>>?=null
    private var delivered=false
    private val cancel=CancellationSignal()
    private val picker=registerForActivityResult(ActivityResultContracts.GetContent()){ uri ->
        choose?.onReceiveValue(uri?.takeIf{it.scheme=="content"}?.let { arrayOf(it) })
        choose=null
    }
    private val auth=registerForActivityResult(ActivityResultContracts.StartActivityForResult()){
        if(it.resultCode==RESULT_OK) showShield() else finish()
    }
    private val media=registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()){ result ->
        val req=pending
        pending=null
        if(req!=null && result.isNotEmpty() && result.values.all { it } && sameOrigin(req.origin))
            req.grant(req.resources)
        else req?.deny()
    }
    private fun sameOrigin(u: Uri): Boolean = u.scheme=="https" && u.host==origin.host && u.port==origin.port && u.userInfo==null
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        window.decorView.setBackgroundColor(Color.rgb(11,11,25))
        if(!sameOrigin(origin)||SessionStore(this).token.isNullOrBlank()){ finish();return }
        val keyguard=getSystemService(KeyguardManager::class.java)
        if(!keyguard.isDeviceSecure) {
            Toast.makeText(this,"Set a secure screen lock to use Q Shield.",Toast.LENGTH_LONG).show()
            finish();return
        }
        if(Build.VERSION.SDK_INT>=30){
            val prompt=android.hardware.biometrics.BiometricPrompt.Builder(this)
                .setTitle("Unlock Q Shield")
                .setAllowedAuthenticators(android.hardware.biometrics.BiometricManager.Authenticators.BIOMETRIC_STRONG or android.hardware.biometrics.BiometricManager.Authenticators.DEVICE_CREDENTIAL)
                .build()
            prompt.authenticate(cancel,mainExecutor,object: android.hardware.biometrics.BiometricPrompt.AuthenticationCallback(){
                override fun onAuthenticationSucceeded(result:android.hardware.biometrics.BiometricPrompt.AuthenticationResult){showShield()}
                override fun onAuthenticationError(errorCode:Int,errString:CharSequence){finish()}
            })
        }else{
            @Suppress("DEPRECATION")
            val i=keyguard.createConfirmDeviceCredentialIntent("Unlock Q Shield","Confirm your device lock")
            if(i==null)finish() else auth.launch(i)
        }
    }
    @android.annotation.SuppressLint("SetJavaScriptEnabled")
    private fun showShield(){
        if(isFinishing||isDestroyed||web!=null)return
        val w=WebView(this)
        web=w
        w.setBackgroundColor(Color.rgb(11,11,25))
        w.settings.apply {
            javaScriptEnabled=true
            domStorageEnabled=true
            allowFileAccess=false
            allowContentAccess=false
            mixedContentMode=WebSettings.MIXED_CONTENT_NEVER_ALLOW
            javaScriptCanOpenWindowsAutomatically=false
            cacheMode=WebSettings.LOAD_NO_CACHE
        }
        CookieManager.getInstance().setAcceptThirdPartyCookies(w,false)
        val sectionHash=if(intent.getStringExtra("section")=="vault")"#vault" else ""
        val pageNoHash=base+"/web/shield/index.html?native=1&chat="+intent.getIntExtra("chat",0)
        val page=pageNoHash+sectionHash
        w.webViewClient=object: WebViewClient(){
            override fun shouldOverrideUrlLoading(view:WebView, request:WebResourceRequest):Boolean{
                val target = request.url
                if (target.scheme == "lemmiq-private") {
                    if (request.isForMainFrame && request.hasGesture() && delivered && view.url?.substringBefore('#') == pageNoHash &&
                        target.encodedAuthority == "open" && target.path.isNullOrEmpty()) {
                        PrivateBrowser.open(this@ShieldActivity, target.getQueryParameter("url").orEmpty())
                    }
                    return true
                }
                if(request.isForMainFrame)finish()
                return true
            }
            override fun shouldInterceptRequest(view:WebView,request:WebResourceRequest):WebResourceResponse?{
                val u=request.url
                val path=u.path?:""
                fun denied()=WebResourceResponse("text/plain","utf-8",403,"Forbidden",emptyMap(),null)
                if(request.isForMainFrame&&u.toString().substringBefore('#')!=pageNoHash)return denied()
                if(!sameOrigin(u))return if(u.scheme=="https"&&u.host=="app.addy.io"&&path.startsWith("/api/v1/")||u.scheme=="blob") null else denied()
                if(path.startsWith("/v5/shield/")||path=="/me"||path=="/chats")return null
                if(".." in path||!path.startsWith("/web/")||'\\' in path)return denied()
                val type=when(path.substringAfterLast('.')) {
                    "html"->"text/html"
                    "js"->"text/javascript"
                    "css"->"text/css"
                    "png"->"image/png"
                    else->return denied()
                }
                val stream=try{assets.open(path.drop(1))}catch(e:Exception){return denied()}
                return WebResourceResponse(type,"UTF-8",200,"OK",mapOf(
                    "Cache-Control" to "no-store","Referrer-Policy" to "no-referrer",
                    "Content-Security-Policy" to "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; worker-src 'self' blob:; connect-src 'self' wss: https://app.addy.io; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
                ),stream)
            }
            override fun onPageFinished(view:WebView,url:String){
                if(delivered||url.substringBefore('#')!=pageNoHash||view.url?.substringBefore('#')!=pageNoHash)return
                val t=SessionStore(this@ShieldActivity).token?:return finish()
                delivered=true
                view.postWebMessage(WebMessage("LEMMIQ5:"+t),origin)
            }
        }
        w.webChromeClient=object: WebChromeClient(){
            override fun onShowFileChooser(view: WebView,callback:ValueCallback<Array<Uri>>,params:FileChooserParams):Boolean{
                if(view.url?.substringBefore('#')!=pageNoHash)return false
                choose?.onReceiveValue(null);choose=callback
                picker.launch("*/*");return true
            }
            override fun onPermissionRequest(request:PermissionRequest){
                if(!sameOrigin(request.origin)||w.url?.substringBefore('#')!=pageNoHash||pending!=null){request.deny();return}
                val permissions=request.resources.map {
                    when(it){
                        PermissionRequest.RESOURCE_AUDIO_CAPTURE -> Manifest.permission.RECORD_AUDIO
                        PermissionRequest.RESOURCE_VIDEO_CAPTURE -> Manifest.permission.CAMERA
                        else -> { request.deny();return }
                    }
                }
                if(permissions.all{checkSelfPermission(it)==PackageManager.PERMISSION_GRANTED})request.grant(request.resources)
                else{pending=request;media.launch(permissions.toTypedArray())}
            }
            override fun onPermissionRequestCanceled(request:PermissionRequest){ if(pending===request)pending=null }
        }
        ViewCompat.setOnApplyWindowInsetsListener(w){view,insets->
            val pad=insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.ime())
            view.setPadding(pad.left,pad.top,pad.right,pad.bottom)
            insets
        }
        setContentView(w)
        w.loadUrl(page)
    }
    override fun onStop(){
        super.onStop()
        if(delivered&&choose==null&&pending==null) finish()
    }
    override fun onDestroy(){
        cancel.cancel();pending?.deny();choose?.onReceiveValue(null)
        web?.stopLoading();web?.destroy();web=null
        super.onDestroy()
    }
}
