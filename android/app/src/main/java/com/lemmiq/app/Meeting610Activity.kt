package com.lemmiq.app

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.view.WindowManager
import android.webkit.*
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat

/** Uses the pinned meeting page; the bearer is sent only to the trusted origin, never in a URL. */
class Meeting610Activity: ComponentActivity(){
    companion object{
        fun open(ctx:Context,group:Int?=null,meeting:String?=null){
            ctx.startActivity(Intent(ctx,Meeting610Activity::class.java).apply{
                if(group!=null)putExtra("group",group)
                if(meeting!=null)putExtra("meeting",meeting)
            })
        }
    }
    private val base=BuildConfig.API_BASE_URL.trimEnd('/')
    private val origin=Uri.parse(base)
    private var web:WebView?=null
    private var sent=false
    private var pending:PermissionRequest?=null
    private var fileChoose:ValueCallback<Array<Uri>>?=null
    private val filePicker=registerForActivityResult(ActivityResultContracts.GetContent()){ uri->
        fileChoose?.onReceiveValue(uri?.takeIf{it.scheme=="content"}?.let{arrayOf(it)})
        fileChoose=null
    }
    private val permissions=registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()){
        val p=pending;pending=null
        if(p!=null){
            val allowed=p.resources.filter{r-> when(r){
                PermissionRequest.RESOURCE_AUDIO_CAPTURE->checkSelfPermission(Manifest.permission.RECORD_AUDIO)==PackageManager.PERMISSION_GRANTED
                PermissionRequest.RESOURCE_VIDEO_CAPTURE->checkSelfPermission(Manifest.permission.CAMERA)==PackageManager.PERMISSION_GRANTED
                else->false
            }}.toTypedArray()
            if(allowed.isEmpty())p.deny() else p.grant(allowed)
        }
    }
    private fun local(u:Uri)=u.scheme=="https"&&u.host==origin.host&&u.port==origin.port&&u.userInfo==null
    @android.annotation.SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState:Bundle?){
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON or WindowManager.LayoutParams.FLAG_SECURE)
        if(!local(origin)||SessionStore(this).token.isNullOrBlank()){finish();return}
        val group=intent.getIntExtra("group",-1)
        val meeting=intent.getStringExtra("meeting")?.takeIf{it.matches(Regex("[A-Za-z0-9_-]{20,64}"))}
        val page=base+"/web/meet/index.html?native=1"+(if(group>0)"&group=$group" else "")+(meeting?.let{"#$it"}?:"")
        val w=WebView(this);web=w
        w.setBackgroundColor(Color.rgb(11,13,24))
        w.settings.apply{
            javaScriptEnabled=true;domStorageEnabled=false
            allowFileAccess=false;allowContentAccess=false
            mixedContentMode=WebSettings.MIXED_CONTENT_NEVER_ALLOW
            javaScriptCanOpenWindowsAutomatically=false
            cacheMode=WebSettings.LOAD_NO_CACHE
            mediaPlaybackRequiresUserGesture=false
        }
        CookieManager.getInstance().setAcceptThirdPartyCookies(w,false)
        w.webChromeClient=object:WebChromeClient(){
            override fun onShowFileChooser(view:WebView,callback:ValueCallback<Array<Uri>>,params:FileChooserParams):Boolean{
                if(!sent)return false
                fileChoose?.onReceiveValue(null)
                fileChoose=callback
                filePicker.launch("image/*")
                return true
            }
            override fun onPermissionRequest(request:PermissionRequest){
                runOnUiThread{
                    if(!local(request.origin)||!sent||pending!=null){request.deny();return@runOnUiThread}
                    val wanted=request.resources.mapNotNull{when(it){
                        PermissionRequest.RESOURCE_AUDIO_CAPTURE->Manifest.permission.RECORD_AUDIO
                        PermissionRequest.RESOURCE_VIDEO_CAPTURE->Manifest.permission.CAMERA
                        else->null
                    }}.distinct()
                    if(wanted.isEmpty()){request.deny();return@runOnUiThread}
                    pending=request;permissions.launch(wanted.toTypedArray())
                }
            }
            override fun onPermissionRequestCanceled(request:PermissionRequest){if(pending==request)pending=null}
        }
        w.webViewClient=object:WebViewClient(){
            override fun shouldOverrideUrlLoading(view:WebView,req:WebResourceRequest):Boolean{
                if(req.isForMainFrame&&req.hasGesture()&&req.url.host=="meeting-exit.invalid"){finish();return true}
                return !local(req.url)||req.url.path!="/web/meet/index.html"
            }
            override fun shouldInterceptRequest(view:WebView,req:WebResourceRequest):WebResourceResponse?{
                val uri=req.url;val p=uri.path.orEmpty()
                fun deny()=WebResourceResponse("text/plain","UTF-8",403,"Forbidden",emptyMap(),null)
                if(!local(uri)||".." in p||'\\' in p)return deny()
                if(!req.isForMainFrame&&p.startsWith("/v610/"))return null
                val mime=when(p){
                    "/web/meet/index.html"->"text/html"
                    "/web/meet/meet.js","/web/shield/vendor/livekit-client.umd.js"->"text/javascript"
                    "/web/meet/meet.css"->"text/css"
                    "/web/brand-icon.png"->"image/png"
                    else->return deny()
                }
                val stream=try{assets.open(p.drop(1))}catch(e:Exception){return deny()}
                return WebResourceResponse(mime,"UTF-8",200,"OK",mapOf(
                    "Cache-Control" to "no-store","Referrer-Policy" to "no-referrer",
                    "Content-Security-Policy" to "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self' https: wss:; media-src 'self' blob:; img-src 'self' data: blob:; worker-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
                ),stream)
            }
            override fun onPageFinished(view:WebView,url:String){
                if(sent||!local(Uri.parse(url))||Uri.parse(url).path!="/web/meet/index.html")return
                val token=SessionStore(this@Meeting610Activity).token?:return finish()
                sent=true;view.postWebMessage(WebMessage("LEMMIQ610:"+token),origin)
            }
        }
        ViewCompat.setOnApplyWindowInsetsListener(w){v,insets->
            val pad=insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.ime())
            v.setPadding(pad.left,pad.top,pad.right,pad.bottom);insets
        }
        setContentView(w);w.loadUrl(page)
    }
    override fun onDestroy(){pending?.deny();pending=null;fileChoose?.onReceiveValue(null);fileChoose=null;web?.destroy();web=null;super.onDestroy()}
}
