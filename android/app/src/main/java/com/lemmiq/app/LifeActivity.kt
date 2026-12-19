package com.lemmiq.app

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.view.WindowManager
import android.webkit.*
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat

/** Bundled services UI only. Partner checkout always leaves this WebView. */
class LifeActivity : ComponentActivity() {
    companion object {
        fun open(ctx:Context) = ctx.startActivity(Intent(ctx, LifeActivity::class.java))
    }
    private val base=BuildConfig.API_BASE_URL.trimEnd('/')
    private val origin=Uri.parse(base)
    private val page=base+"/web/life/index.html?native=1"
    private var web: WebView?=null
    private var sent=false
    private fun local(u:Uri)=u.scheme=="https" && u.host==origin.host && u.port==origin.port && u.userInfo==null

    @android.annotation.SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState:Bundle?){
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        if(!local(origin)||SessionStore(this).token.isNullOrBlank()){finish();return}
        val w=WebView(this)
        web=w
        w.setBackgroundColor(Color.rgb(24,22,40))
        w.settings.apply {
            javaScriptEnabled=true
            domStorageEnabled=false
            allowFileAccess=false
            allowContentAccess=false
            mixedContentMode=WebSettings.MIXED_CONTENT_NEVER_ALLOW
            javaScriptCanOpenWindowsAutomatically=false
            cacheMode=WebSettings.LOAD_NO_CACHE
        }
        CookieManager.getInstance().setAcceptThirdPartyCookies(w,false)
        w.webViewClient=object: WebViewClient(){
            override fun shouldOverrideUrlLoading(view:WebView,req:WebResourceRequest):Boolean{
                if(!req.isForMainFrame||!req.hasGesture()||!sent||view.url!=page)return true
                val target=req.url
                if (target.host=="life-exit.invalid" || local(target)){finish();return true}
                if (target.scheme=="https" && target.userInfo==null && !target.host.isNullOrBlank()){
                    try{startActivity(Intent(Intent.ACTION_VIEW,target).addCategory(Intent.CATEGORY_BROWSABLE))}
                    catch(e:android.content.ActivityNotFoundException){Toast.makeText(this@LifeActivity,"No external browser is available.",Toast.LENGTH_LONG).show()}
                }
                return true
            }
            override fun shouldInterceptRequest(view:WebView,req:WebResourceRequest):WebResourceResponse?{
                val uri=req.url
                val p=uri.path.orEmpty()
                fun deny()=WebResourceResponse("text/plain","UTF-8",403,"Forbidden",emptyMap(),null)
                if(!local(uri)||".." in p||'\\' in p||(req.isForMainFrame && uri.toString()!=page))return deny()
                if(!req.isForMainFrame && p.startsWith("/v6/"))return null
                val mime=when(p){
                    "/web/life/index.html" -> "text/html"
                    "/web/life/life.js" -> "text/javascript"
                    "/web/life/life.css" -> "text/css"
                    "/web/life/harbour.svg" -> "image/svg+xml"
                    "/web/brand-icon.png" -> "image/png"
                    else->return deny()
                }
                val stream=try{assets.open(p.drop(1))}catch(e:Exception){return deny()}
                return WebResourceResponse(mime,"UTF-8",200,"OK",mapOf(
                    "Cache-Control" to "no-store","Referrer-Policy" to "no-referrer",
                    "Content-Security-Policy" to "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
                ),stream)
            }
            override fun onPageFinished(view:WebView,url:String){
                if(sent||url!=page||view.url!=page)return
                val token=SessionStore(this@LifeActivity).token?:return finish()
                sent=true
                view.postWebMessage(WebMessage("LEMMIQ6:"+token),origin)
            }
        }
        ViewCompat.setOnApplyWindowInsetsListener(w){v,insets->
            val pad=insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.ime())
            v.setPadding(pad.left,pad.top,pad.right,pad.bottom)
            insets
        }
        setContentView(w)
        w.loadUrl(page)
    }
    override fun onDestroy(){
        web?.stopLoading();web?.destroy();web=null
        super.onDestroy()
    }
}
