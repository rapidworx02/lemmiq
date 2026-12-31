/* V21311_RELEASE */
/* LEMMIQ 2.13.10 — dedicated Q Predict Q wallet, USDT buy, demo preserved. */
package com.lemmiq.app

import android.content.Context
import android.content.ClipData
import android.content.ClipboardManager
import android.widget.Toast
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.Alignment
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import java.util.Locale
import java.util.UUID

private val pQClient = LemmiqHttp.client
private fun pqNumber(n:Double)=String.format(Locale.US,"%,.2f",n)
private suspend fun pqCall(ctx:Context,path:String,body:JSONObject?=null,method:String="GET"):JSONObject=withContext(Dispatchers.IO){
    val r=Request.Builder().url(BuildConfig.API_BASE_URL.trimEnd('/')+path).apply{
        SessionStore(ctx).token?.let {header("Authorization","Bearer $it")}
        if(method=="POST" || body!=null) post((body?:JSONObject()).toString().toRequestBody("application/json; charset=utf-8".toMediaType()))
    }.build()
    pQClient.newCall(r).execute().use{res->
        val raw=res.body?.string().orEmpty()
        val obj=runCatching{JSONObject(raw)}.getOrElse{JSONObject()}
        if(!res.isSuccessful) throw IllegalStateException(obj.optString("detail","API HTTP ${res.code}"))
        obj
    }
}

@Composable
fun V21310PredictScreen(onBusinessContact:(Int)->Unit={}){
    val ctx=LocalContext.current
    val scope=rememberCoroutineScope()
    val initial311=remember{PredictRoute311.pending}
    var my311 by remember{mutableStateOf(initial311!=null)}
    var historyStatus311 by remember{mutableStateOf("recent")}
    var historyDays311 by remember{mutableIntStateOf(30)}
    var historyOffset311 by remember{mutableIntStateOf(0)}
    var target311 by remember{mutableStateOf(initial311?.second)}
    var history311 by remember{mutableStateOf<JSONObject?>(null)}
    var historyError311 by remember{mutableStateOf("")}
    var historyReload311 by remember{mutableIntStateOf(0)}
    LaunchedEffect(Unit){PredictRoute311.pending=null}
    var tradingPreview300 by remember{mutableStateOf(false)}
    var exchange610 by remember{mutableStateOf(false)}
    var business610 by remember{mutableStateOf(false)}
    var demoMode by remember{mutableStateOf(initial311?.first!="REAL_Q")}
    var home by remember{mutableStateOf<JSONObject?>(null)}
    var demo by remember{mutableStateOf<JSONObject?>(null)}
    var busy by remember{mutableStateOf(false)}
    var error by remember{mutableStateOf("")}
    var category by remember{mutableStateOf("ALL")}
    var sportsSub by remember{mutableStateOf("ALL")}
    var search304 by remember{mutableStateOf("")}
    var sortMode319 by remember{mutableStateOf("trending")}
    var selected by remember{mutableStateOf<JSONObject?>(null)}
    var stakeAmount by remember{mutableStateOf("10")}
    var buyOpen by remember{mutableStateOf(false)}
    var amountQ by remember{mutableStateOf("1000")}
    var network by remember{mutableStateOf("TRC20")}
    var quote by remember{mutableStateOf<JSONObject?>(null)}
    var order by remember{mutableStateOf<JSONObject?>(null)}
    var sender by remember{mutableStateOf("")}
    var hash by remember{mutableStateOf("")}
    var showHistory by remember{mutableStateOf(false)}
    var admin by remember{mutableStateOf<JSONObject?>(null)}
    var config300 by remember{mutableStateOf<JSONObject?>(null)}
    var refreshSeq300 by remember{mutableIntStateOf(0)}

    fun refresh(){
        val selectedDemo=demoMode;val seq=++refreshSeq300
        scope.launch{
            busy=true;error=""
            try{
                val result=pqCall(ctx,if(selectedDemo)"/v2138/predict/home" else "/v21310/predict/home")
                if(seq!=refreshSeq300)return@launch
                if(selectedDemo)demo=result else home=result
            }catch(e:kotlinx.coroutines.CancellationException){throw e}catch(e:Exception){if(seq==refreshSeq300)error=e.message?:"Unable to load wallet"}
            finally{if(seq==refreshSeq300)busy=false}
        }
    }
    fun sendStake(id:Int,side:String){scope.launch{
        busy=true
        try{
            val n=stakeAmount.toDoubleOrNull()?:0.0
            require(n>=1 && n<=250 && kotlin.math.abs(n*100-kotlin.math.round(n*100))<0.0001){"Stake must be 1–250"}
            val payload=JSONObject().put("market_id",id).put("outcome",side)
                .put("request_key",UUID.randomUUID().toString().replace("-","_"))
            if(demoMode)payload.put("amount",n) else payload.put("amount_q",n)
            pqCall(ctx,if(demoMode)"/v2138/predict/demo/stake" else "/v21310/predict/stake",payload,"POST")
            selected=null;refresh()
        }catch(e:Exception){error=e.message?:"Prediction failed"}
        finally{busy=false}
    }}
    LaunchedEffect(Unit){
        config300=runCatching{pqCall(ctx,"/v21310/predict/ui-config")}.getOrNull()
        if(config300?.optBoolean("master_admin")==true)admin=runCatching{pqCall(ctx,"/v21310/predict/admin")}.getOrNull()
    }
    LaunchedEffect(demoMode,tradingPreview300){
        if(tradingPreview300){++refreshSeq300;busy=false;config300=null;config300=runCatching{pqCall(ctx,"/v21310/predict/ui-config")}.getOrNull()}
        else refresh()
    }
    LaunchedEffect(demoMode,my311,historyStatus311,historyDays311,historyOffset311,target311,historyReload311,tradingPreview300){
        history311=null;historyError311=""
        if(my311&&!tradingPreview300){
            try{history311=pqCall(ctx,"/v311/predict/history?wallet=${if(demoMode)"DEMO" else "REAL_Q"}&status=$historyStatus311&days=$historyDays311&offset=$historyOffset311"+(target311?.let{"&market_id=$it"}?:""))}
            catch(e:kotlinx.coroutines.CancellationException){throw e}catch(e:Exception){historyError311=e.message?:"Unable to load predictions"}
        }
    }
    val source=if(demoMode)demo else home
    val markets=remember(source){
        val a=source?.optJSONArray("markets")
        if(a==null) emptyList() else (0 until a.length()).mapNotNull{a.optJSONObject(it)}
    }
    var poolUpdates311 by remember(demoMode,source){mutableStateOf<JSONObject?>(null)}
    LaunchedEffect(demoMode,source,my311,tradingPreview300){
        if(!my311&&!tradingPreview300&&markets.isNotEmpty()){
            while(true){kotlinx.coroutines.delay(20000);try{poolUpdates311=pqCall(ctx,"/v311/predict/pools?wallet=${if(demoMode)"DEMO" else "REAL_Q"}&ids="+markets.take(100).joinToString(","){it.optInt("id").toString()})}catch(e:kotlinx.coroutines.CancellationException){throw e}catch(_:Exception){}}
        }
    }
    val filtered=markets.filter{m->
        (search304.isBlank() || (m.optString("question")+" "+m.optString("category")+" "+m.optString("source_name")).contains(search304.trim(),ignoreCase=true)) &&
        (category=="ALL"||m.optString("category")==category) &&
        (category!="SPORTS"||sportsSub=="ALL"||demoMode||m.optString("subcategory")==sportsSub)
    }
    val ordered304=when(sortMode319){
        "trending"->filtered.sortedWith(compareByDescending<JSONObject>{it.optInt("trend_score",50)+(if(it.optDouble("yes_pool",0.0)+it.optDouble("no_pool",0.0)>0)12 else 0)}.thenBy{it.optString("close_at")})
        "newest"->filtered.sortedByDescending{it.optInt("id")}
        else->filtered.sortedBy{it.optString("close_at")}
    }
    val permitted=home?.optBoolean("payments_enabled",false)==true
    val verified311=home?.optBoolean("verified_access",false)==true
    val accessible311=demoMode||verified311

    LazyColumn(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background),
        contentPadding=PaddingValues(12.dp,12.dp,12.dp,24.dp),verticalArrangement=Arrangement.spacedBy(8.dp)){
        item{Text("Q Earning",fontSize=22.sp,fontWeight=FontWeight.Bold)}
        item{Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(8.dp)){
            FilterChip(!tradingPreview300&&!business610&&!exchange610,{tradingPreview300=false;exchange610=false;business610=false},label={Text("Q Predict")},modifier=Modifier.weight(1f))
            FilterChip(tradingPreview300,{tradingPreview300=true;business610=false;exchange610=false;selected=null;buyOpen=false;showHistory=false},label={Text("Q Trading Pools",fontSize=11.sp)},modifier=Modifier.weight(1f))
        }}
        item{Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(8.dp)){
            FilterChip(business610,{business610=true;exchange610=false;tradingPreview300=false;selected=null;buyOpen=false;showHistory=false},label={Text("Business Packages",fontSize=11.sp)},modifier=Modifier.weight(1f))
            FilterChip(exchange610,{exchange610=true;business610=false;tradingPreview300=false;demoMode=false;selected=null},label={Text("Q Exchange")},modifier=Modifier.weight(1f))
        }}
        if(business610){item{Business610(onBusinessContact)}}else if(tradingPreview300){item{V300TradingPreview(config300?.optDouble("reference_usdt_per_q",0.0)?:0.0,config300?.optDouble("available_q",Double.NaN)?:Double.NaN)}}else{
        if(!exchange610)item{Column(verticalArrangement=Arrangement.spacedBy(2.dp)){
            Text("Prediction mode",fontSize=12.sp,color=MaterialTheme.colorScheme.onSurfaceVariant)
            Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(8.dp)){
                FilterChip(demoMode,{demoMode=true;target311=null;historyOffset311=0;selected=null;buyOpen=false;showHistory=false},label={Text("Demo")},modifier=Modifier.weight(1f))
                FilterChip(!demoMode,{demoMode=false;target311=null;historyOffset311=0;selected=null;buyOpen=false;showHistory=false},label={Text("Real (Q Wallet)")},modifier=Modifier.weight(1f))
            }
        }}
        if(!accessible311){item{V317ZeroPiiVerifyCard(home,onRefresh={refresh()},onDemo={exchange610=false;demoMode=true})}}
        if(accessible311){
        item{
            Card(colors=CardDefaults.cardColors(containerColor=Color(0xFF29215F)),shape=RoundedCornerShape(21.dp)){
                Column(Modifier.fillMaxWidth().padding(13.dp),verticalArrangement=Arrangement.spacedBy(5.dp)){
                    Text(if(demoMode)"PRACTICE · NO CASH VALUE" else "DEDICATED Q EARNING WALLET",color=Color(0xFFDCD5FF),fontSize=10.sp,fontWeight=FontWeight.Bold)
                    Text(if(demoMode)"Demo predictions" else "Q Earning Wallet",color=Color.White,fontWeight=FontWeight.Black,fontSize=20.sp)
                    Text(if(source==null)"—" else if(demoMode)"${pqNumber(source.optDouble("available",0.0))} Demo USDT" else "${pqNumber(source.optDouble("available_q",0.0))} Q",
                        color=Color.White,fontWeight=FontWeight.Black,fontSize=22.sp)
                    Text(if(demoMode)"Locked: ${source?.let{pqNumber(it.optDouble("locked",0.0))}?:"—"} Demo USDT · No cash value" else "Locked in predictions: ${pqNumber(source?.optDouble("locked_q",0.0)?:0.0)} Q · Pool allocations shown separately",
                        color=Color(0xFFEAE4FF),fontSize=11.sp)
                    if(!demoMode)Text("Buy Q +5% · Sell Q −5%",color=Color(0xFFDFD8FF),fontSize=11.sp)
                }
            }
        }
        if(busy)item{LinearProgressIndicator(Modifier.fillMaxWidth())}
        if(error.isNotBlank())item{Text(error,color=Color(0xFFB42318),fontSize=12.sp)}
        if(!demoMode){
            item{
                Column(verticalArrangement=Arrangement.spacedBy(7.dp)){
                    Text("Reference: ${pqNumber(home?.optDouble("reference_usdt_per_q",0.0)?:0.0)} USDT/Q",fontSize=12.sp)
                    Row(horizontalArrangement=Arrangement.spacedBy(8.dp)){
                        if(exchange610)Button(onClick={buyOpen=true}){Text("Buy Q · USDT")}
                        OutlinedButton(onClick={showHistory=true}){Text("Activity")}
                    }
                    V21312PredictStatusCard()
                }
            }
        }
        if(!demoMode&&exchange610)item{V21311PredictExtras(onWalletChanged={refresh()})}
        if(!exchange610){
        item{Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(6.dp)){
            FilterChip(!my311,{my311=false;target311=null},label={Text("Markets")},modifier=Modifier.weight(1f))
            FilterChip(my311,{my311=true;target311=null;historyOffset311=0},label={Text("My Predictions")},modifier=Modifier.weight(1f))
        }}
        if(my311){
            item{Column(verticalArrangement=Arrangement.spacedBy(6.dp)){
                androidx.compose.foundation.lazy.LazyRow(horizontalArrangement=Arrangement.spacedBy(6.dp)){
                    items(listOf("active" to "Active","awaiting" to "Awaiting results","recent" to "Recent results")){(v,l)->FilterChip(historyStatus311==v,{historyStatus311=v;target311=null;historyOffset311=0},label={Text(l,fontSize=11.sp)})}
                }
                if(historyStatus311=="recent")Row(horizontalArrangement=Arrangement.spacedBy(4.dp)){listOf(7,30,90,0).forEach{n->FilterChip(historyDays311==n,{historyDays311=n;historyOffset311=0;target311=null},label={Text(if(n==0)"All" else "${n}d",fontSize=11.sp)})}}
                if(target311!=null)TextButton({target311=null;historyOffset311=0}){Text("All my predictions")}
                if(historyError311.isNotBlank()){Text(historyError311,color=MaterialTheme.colorScheme.error);TextButton({historyReload311++}){Text("Retry")}}
                else if(history311==null)LinearProgressIndicator(Modifier.fillMaxWidth())
                if(historyStatus311=="recent"&&target311==null)history311?.optJSONObject("summary")?.let{su->Text("${su.optInt("markets")} settled markets • Staked ${pqNumber(su.optDouble("stake"))} • Returned ${pqNumber(su.optDouble("returned"))} • Net ${pqNumber(su.optDouble("net"))} ${if(demoMode)"Demo USDT" else "Q"}",fontSize=12.sp)}
            }}
            val rows311=history311?.optJSONArray("items")
            if(rows311!=null&&rows311.length()==0)item{Text("No predictions in this section.")}
            if(rows311!=null)items(rows311.length()){index->rows311.optJSONObject(index)?.let{PredictHistoryCard311(it,demoMode)}}
            item{Row(horizontalArrangement=Arrangement.spacedBy(8.dp)){if(historyOffset311>0)TextButton({historyOffset311=(historyOffset311-20).coerceAtLeast(0)}){Text("Previous")};if(history311?.optBoolean("has_more")==true)TextButton({historyOffset311+=20}){Text("Next")};TextButton({historyReload311++}){Text("Refresh")}}}
        }else{
        // V312_INTL_CRICKET_DUAL_TIMER: independent Demo / authorised Q wallets.
        item{Card {Text(if(demoMode)
            "International cricket match-winner markets: Demo USDT. Automatic publication and verified result settlement. Domestic teams excluded."
            else "International cricket match-winner markets: verified Q users only when operator licences and staking permissions are enabled. Separate pools from Demo.",
            Modifier.padding(12.dp),fontSize=12.sp)}}
        item{Text("Markets",fontSize=20.sp,fontWeight=FontWeight.Bold)}
        item{OutlinedTextField(search304,{search304=it},modifier=Modifier.fillMaxWidth(),singleLine=true,placeholder={Text("Search India Cricket, IPL, Polymarket, Crypto…")})}
        item{Row(horizontalArrangement=Arrangement.spacedBy(6.dp)){
            FilterChip(sortMode319=="trending",{sortMode319="trending"},label={Text("🔥 Trending",fontSize=11.sp)})
            FilterChip(sortMode319=="closing",{sortMode319="closing"},label={Text("Closing soon",fontSize=11.sp)})
            FilterChip(sortMode319=="newest",{sortMode319="newest"},label={Text("Newest",fontSize=11.sp)})
        }}
        item{Text("${ordered304.size} available markets · ${if(demoMode)"Demo USDT" else "Q Predict Q"}",fontSize=11.sp,color=MaterialTheme.colorScheme.onSurfaceVariant)}
        item{
            val cats319=listOf(
                "ALL" to "All",
                "POLYMARKET" to "🔥 Polymarket",
                "INDIA_CRICKET" to "🇮🇳 India Cricket",
                "IPL" to "🏏 IPL",
                "CRYPTO" to "Crypto",
                "ECONOMY" to "Economy",
                "TECH_AI" to "Tech & AI",
                "SPORTS" to "Sports",
                "ENTERTAINMENT" to "Entertainment",
                "WEATHER" to "Weather",
                "LEMMIQ" to "LEMMIQ"
            )
            Column(verticalArrangement=Arrangement.spacedBy(6.dp)){
                androidx.compose.foundation.lazy.LazyRow(horizontalArrangement=Arrangement.spacedBy(6.dp)){
                    items(cats319){(code,lbl)->
                        FilterChip(category==code,onClick={category=code;sportsSub="ALL"},label={Text(lbl,fontSize=11.sp)})
                    }
                }
                if(category=="SPORTS"&&!demoMode){
                    androidx.compose.foundation.lazy.LazyRow(horizontalArrangement=Arrangement.spacedBy(6.dp)){
                        items(listOf("ALL","INTERNATIONAL","DOMESTIC","LEAGUES","OTHER")){c->
                            FilterChip(sportsSub==c,onClick={sportsSub=c},label={Text(c.lowercase().replaceFirstChar{it.uppercase()},fontSize=10.sp)})
                        }
                    }
                }
            }
        }
        if(filtered.isEmpty())item{Card{Text("No eligible live markets in this category.",Modifier.padding(15.dp))}}
        items(ordered304,key={it.optInt("id")}){m->
            val merged=poolUpdates311?.optJSONObject(m.optInt("id").toString())?:m
            val yp=predictYesPct319(merged)
            val np=(100.0-yp).coerceIn(0.0,100.0)
            val catLbl=when(m.optString("category")){
                "POLYMARKET"->"🔥 Polymarket"
                "INDIA_CRICKET"->"🇮🇳 India Cricket"
                "IPL"->"🏏 IPL"
                else->listOf(m.optString("category").replace("_"," & "),m.optString("subcategory")).filter{it.isNotBlank()}.joinToString(" · ")
            }
            Card(Modifier.fillMaxWidth().clickable{selected=m},shape=RoundedCornerShape(18.dp)){
                Column(Modifier.padding(15.dp),verticalArrangement=Arrangement.spacedBy(8.dp)){
                    Text(catLbl,fontSize=11.sp,fontWeight=FontWeight.Bold,color=MaterialTheme.colorScheme.primary)
                    Text(m.optString("question"),fontWeight=FontWeight.Bold,fontSize=15.sp)
                    val srcName=m.optString("source_name")
                    if(srcName.isNotBlank())Text("Source: $srcName",fontSize=10.sp,color=MaterialTheme.colorScheme.onSurfaceVariant)
                    PredictCountdown312(m.optString("close_at"))
                    PredictPool311(merged,demoMode)
                    Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(8.dp)){
                        Button(onClick={selected=m},modifier=Modifier.weight(1f),colors=ButtonDefaults.buttonColors(containerColor=Color(0xFF15803D))){Text("Yes ${yp.toInt()}%",fontSize=12.sp,fontWeight=FontWeight.Bold)}
                        Button(onClick={selected=m},modifier=Modifier.weight(1f),colors=ButtonDefaults.buttonColors(containerColor=Color(0xFFDC2626))){Text("No ${np.toInt()}%",fontSize=12.sp,fontWeight=FontWeight.Bold)}
                    }
                }
            }
        }
        item{OutlinedButton(onClick={refresh()}){Text("Refresh wallet and markets")}}
        } // market list
        } // exchange uses same wallet only
        } // accessible wallet
        if(admin!=null)item{V21314CricketAdminCard()}
        // V301: official broadcasts have moved to More → Communication Centre.
        if(admin!=null)item{
            Card{Column(Modifier.padding(14.dp),verticalArrangement=Arrangement.spacedBy(6.dp)){
                Text("Master Admin · Treasury status",fontWeight=FontWeight.Bold)
                Text("Real payments: ${if(admin?.optBoolean("payments_enabled")==true)"Verified users ON" else "OFF"}. Real staking: ${if(admin?.optBoolean("wagering_enabled")==true)"Verified users ON" else "OFF"}",fontSize=11.sp)
                Text("Configure and review dedicated TRC20/BEP20 receiving wallets in PWA → Q Admin.",fontSize=11.sp)
            }}
        }
        } // Predict mode only; trading preview has no financial controls.
    }
    selected?.let{m->
        AlertDialog(onDismissRequest={selected=null},title={Text("Q Predict")},
            text={Column(verticalArrangement=Arrangement.spacedBy(9.dp)){
                Text(m.optString("question"),fontWeight=FontWeight.Bold)
                PredictCountdown312(m.optString("close_at"))
                Text(if(demoMode)"Demo USDT only" else "Q Predict Q balance only · 10% fee on positive winnings",fontSize=12.sp)
                OutlinedTextField(stakeAmount,{stakeAmount=it},label={Text("Stake amount")},singleLine=true)
                Row(horizontalArrangement=Arrangement.spacedBy(8.dp)){
                    Button(onClick={sendStake(m.optInt("id"),"YES")},enabled=!busy&&(demoMode||home?.optBoolean("wagering_enabled")==true)){Text("YES")}
                    OutlinedButton(onClick={sendStake(m.optInt("id"),"NO")},enabled=!busy&&(demoMode||home?.optBoolean("wagering_enabled")==true)){Text("NO")}
                }
            }},confirmButton={TextButton(onClick={selected=null}){Text("Close")}})
    }
    if(buyOpen){
        AlertDialog(onDismissRequest={buyOpen=false},title={Text("Buy Q using USDT")},
            text={Column(Modifier.verticalScroll(rememberScrollState()),verticalArrangement=Arrangement.spacedBy(10.dp)){
                Text("Separate Q Predict Q only · Reference rate +5%",fontSize=12.sp)
                Row(horizontalArrangement=Arrangement.spacedBy(8.dp)){
                    FilterChip(network=="TRC20",onClick={network="TRC20";quote=null},label={Text("USDT TRON TRC20")})
                    FilterChip(network=="BEP20",onClick={network="BEP20";quote=null},label={Text("USDT BNB BEP20")})
                }
                OutlinedTextField(amountQ,{amountQ=it},label={Text("Q quantity")},singleLine=true)
                Button(onClick={scope.launch{
                    busy=true
                    try{quote=pqCall(ctx,"/v21310/predict/quote",JSONObject().put("network",network).put("q_amount",amountQ.toDouble()),"POST")}
                    catch(e:Exception){error=e.message?:"Quote failed"}finally{busy=false}
                }},enabled=!busy){Text("Calculate quote")}
                quote?.let{q->
                    Text("Pay ${pqNumber(q.optDouble("expected_usdt"))} USDT for ${pqNumber(q.optDouble("q_amount"))} Q",fontWeight=FontWeight.Bold)
                    Text("Rate locked for 15 minutes when an order is created",fontSize=11.sp)
                    if(permitted) Button(onClick={scope.launch{
                        busy=true
                        try{
                            order=pqCall(ctx,"/v21310/predict/buy/orders",JSONObject().put("network",network).put("q_amount",amountQ.toDouble()),"POST")
                        }catch(e:Exception){error=e.message?:"Cannot create order"}finally{busy=false}
                    }},enabled=!busy){Text("Create payment order")}
                }
                order?.let{o->
                    Text("Pay exactly ${pqNumber(o.optDouble("expected_usdt"))} USDT on ${o.optString("network")}",fontWeight=FontWeight.Bold)
                    Text(o.optString("receiving_address"),fontSize=12.sp)
                     V21312OrderQR(o)
                    OutlinedButton(onClick={
                        val cb=ctx.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                        cb.setPrimaryClip(ClipData.newPlainText("LEMMIQ treasury",o.optString("receiving_address")))
                        Toast.makeText(ctx,"Address copied",Toast.LENGTH_SHORT).show()
                    }){Text("Copy receiving address")}
                    OutlinedTextField(sender,{sender=it},label={Text("Your sending wallet address")},singleLine=true)
                    OutlinedButton(onClick={scope.launch{
                        try{order=pqCall(ctx,"/v21310/predict/buy/orders/${o.optInt("id")}/sender",JSONObject().put("address",sender),"POST")}catch(e:Exception){error=e.message?:"Sender error"}
                    }}){Text("Save sender address")}
                    val validHash = if (o.optString("network") == "BEP20")
                        hash.matches(Regex("^0x[0-9a-fA-F]{64}$"))
                    else hash.matches(Regex("^[0-9a-fA-F]{64}$"))
                    OutlinedTextField(hash,{hash=it.trim()},label={Text("On-chain transaction hash")},singleLine=true,
                        isError=hash.isNotBlank() && !validHash)
                    Text(if (o.optString("network") == "BEP20")
                        "BEP20: enter 0x followed by 64 hexadecimal characters."
                        else "TRC20: enter 64 hexadecimal characters. Submit is disabled until valid.",
                        color=if (hash.isNotBlank() && !validHash) MaterialTheme.colorScheme.error
                              else MaterialTheme.colorScheme.onSurfaceVariant, fontSize=11.sp)
                    Button(onClick={scope.launch{
                        try{
                            order=pqCall(ctx,"/v21310/predict/buy/orders/${o.optInt("id")}/submit",JSONObject().put("tx_hash",hash),"POST")
                            buyOpen=false;refresh()
                        }catch(e:Exception){error=e.message?:"Proof error"}
                    }},enabled=validHash && !busy){Text("Submit payment for verification")}
                }
                V21312PredictBuyStatus(paymentsEnabled=permitted)
            }},confirmButton={TextButton({buyOpen=false}){Text("Close")}})
    }
    if(showHistory){
        val entries=home?.optJSONArray("wallet_activity")
        val orders=home?.optJSONArray("orders")
        AlertDialog(onDismissRequest={showHistory=false},title={Text("Q Predict activity")},
            text={LazyColumn(Modifier.heightIn(max=430.dp),verticalArrangement=Arrangement.spacedBy(9.dp)){
                if(entries!=null)items(entries.length()){i->entries.optJSONObject(i)?.let{x->
                    Text("${x.optString("kind")} · ${x.optString("direction")} ${pqNumber(x.optDouble("amount_q"))} Q",fontSize=12.sp)
                }}
                if(orders!=null)items(orders.length()){i->orders.optJSONObject(i)?.let{x->
                    Text("${x.optString("code")} · ${x.optString("status")} · ${pqNumber(x.optDouble("expected_usdt"))} USDT",fontSize=11.sp)
                }}
            }},confirmButton={TextButton({showHistory=false}){Text("Close")}})
    }
}
// V300_INSTALLED
// V301_INSTALLED
// V302_INSTALLED
// V304_INSTALLED

// V311 read-only wallet-specific market statistics and personal history.
internal object PredictRoute311 { var pending:Pair<String,Int>?=null }
private fun predictTime311(raw:String):String=runCatching {
    val normalized=raw.replace(' ','T')
    val instant=runCatching{java.time.OffsetDateTime.parse(normalized).toInstant()}.getOrElse{java.time.LocalDateTime.parse(normalized).toInstant(java.time.ZoneOffset.UTC)}
    java.time.format.DateTimeFormatter.ofPattern("dd MMM yyyy · h:mm a",Locale.getDefault()).withZone(java.time.ZoneId.systemDefault()).format(instant)
}.getOrDefault("Time unavailable")
private fun predictYesPct319(m:JSONObject):Double{
    val y=m.optDouble("yes_pool",0.0);val n=m.optDouble("no_pool",0.0)
    val total=(if(y.isFinite())y else 0.0)+(if(n.isFinite())n else 0.0)
    if(total>0.0)return ((y/total)*100.0).coerceIn(0.0,100.0)
    val yp=m.optDouble("yes_percent",Double.NaN)
    if(yp.isFinite()&&yp in 0.0..100.0&&(m.optString("odds_source")=="REFERENCE"||!m.isNull("ref_yes_prob")))return yp
    return 50.0
}
@Composable private fun PredictPool311(m:JSONObject,demo:Boolean){
    val y=m.optDouble("yes_pool",0.0);val n=m.optDouble("no_pool",0.0);val unit=if(demo)"Demo USDT" else "Q"
    val total=(if(y.isFinite())y else 0.0)+(if(n.isFinite())n else 0.0)
    val yesPct=predictYesPct319(m)
    val noPct=(100.0-yesPct).coerceIn(0.0,100.0)
    val p=(yesPct/100.0).coerceIn(0.0,1.0)
    val isRef=total<=0.0&&(m.optString("odds_source")=="REFERENCE"||!m.isNull("ref_yes_prob"))
    Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween){
        Column{
            Text("YES · ${yesPct.toInt()}%",color=Color(0xFF16A34A),fontWeight=FontWeight.Bold,fontSize=13.sp)
            Text(if(total>0)"${pqNumber(y)} $unit" else if(isRef)"Market ref" else "Opening",fontSize=10.sp,color=MaterialTheme.colorScheme.onSurfaceVariant)
        }
        Column(horizontalAlignment=Alignment.End){
            Text("NO · ${noPct.toInt()}%",color=Color(0xFFDC2626),fontWeight=FontWeight.Bold,fontSize=13.sp)
            Text(if(total>0)"${pqNumber(n)} $unit" else if(isRef)"Market ref" else "Opening",fontSize=10.sp,color=MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
    Row(Modifier.fillMaxWidth().height(8.dp)){
        if(p>0.0)Box(Modifier.weight(p.toFloat()).fillMaxHeight().background(Color(0xFF16A34A)))
        if(p<1.0)Box(Modifier.weight((1.0-p).toFloat()).fillMaxHeight().background(Color(0xFFDC2626)))
    }
    Text(
        if(total>0)"${m.optInt("participants")} traders · ${pqNumber(total)} $unit pool · Live pool share"
        else if(isRef)"Polymarket ref odds · Be first to predict"
        else "Opening 50/50 · No predictions yet",
        fontSize=10.sp,color=MaterialTheme.colorScheme.onSurfaceVariant
    )
}
@Composable private fun PredictHistoryCard311(m:JSONObject,demo:Boolean){
    val unit=if(demo)"Demo USDT" else "Q"
    val settled=!m.isNull("settled_at")&&m.optString("settled_at").isNotBlank()
    var evidence by remember(m.optInt("market_id")){mutableStateOf(false)}
    // V312 DEMO result-dispute form. Server enforces participant ownership and rate limits.
    val context312=LocalContext.current
    val scope312=rememberCoroutineScope()
    var showIssue312 by remember(m.optInt("market_id")){mutableStateOf(false)}
    var reason312 by remember(m.optInt("market_id")){mutableStateOf("")}
    var issueStatus312 by remember(m.optInt("market_id")){mutableStateOf("")}

    Card(Modifier.fillMaxWidth(),shape=RoundedCornerShape(16.dp)){Column(Modifier.padding(12.dp),verticalArrangement=Arrangement.spacedBy(6.dp)){
        Text(m.optString("category")+" · "+(if(settled)m.optString("settlement_status") else m.optString("market_status")),fontSize=11.sp,color=MaterialTheme.colorScheme.primary)
        Text(m.optString("question"),fontWeight=FontWeight.Bold)
        val rows=m.optJSONArray("positions")
        if(rows!=null)for(i in 0 until rows.length()){rows.optJSONObject(i)?.let{p->
            Text("Your ${p.optString("side")} · ${p.optString("status")} · ${pqNumber(p.optDouble("stake"))} $unit",fontSize=13.sp,fontWeight=FontWeight.Medium)
            if(settled)Text("Returned ${pqNumber(p.optDouble("returned"))} $unit · Fee ${pqNumber(p.optDouble("fee"))} · Net ${pqNumber(p.optDouble("returned")-p.optDouble("stake"))} $unit",fontSize=12.sp)
        }}
        Text((if(settled)"Settled: " else "Closes: ")+predictTime311(m.optString(if(settled)"settled_at" else "close_at")),fontSize=11.sp)
        if(!m.isNull("result"))Text("Official result: ${m.optString("result")}",fontSize=12.sp)
        if(!m.isNull("evidence")){TextButton({evidence=!evidence}){Text(if(evidence)"Hide evidence" else "View settlement evidence")};if(evidence)Text(m.optString("evidence"),fontSize=12.sp)}
        if(m.optString("template_code")=="CRICKET_V312_INTL_WIN"){
            TextButton({showIssue312=!showIssue312}){Text("Report a result issue")}
            if(showIssue312){
                OutlinedTextField(reason312,{reason312=it},label={Text("Describe the issue")},modifier=Modifier.fillMaxWidth(),minLines=2)
                Button(onClick={scope312.launch{
                    try{
                        pqCall(context312,"/v312/cricket/report",JSONObject().put("market_id",m.optInt("market_id")).put("reason",reason312.trim()),"POST")
                        issueStatus312="Sent to Q Predict support";showIssue312=false;reason312=""
                    }catch(e:Exception){issueStatus312=e.message?:"Unable to submit issue"}
                }},enabled=reason312.trim().length>=15){Text("Send report")}
            }
            if(issueStatus312.isNotBlank())Text(issueStatus312,fontSize=11.sp)
        }
    }}
}

// V312 live UTC close time. Server close_at remains authoritative for accepting stakes.
@Composable private fun PredictCountdown312(raw:String){
    var clock312 by remember(raw){mutableLongStateOf(System.currentTimeMillis())}
    LaunchedEffect(raw){while(true){kotlinx.coroutines.delay(1000);clock312=System.currentTimeMillis()}}
    val end=runCatching{
        val normalized=raw.replace(" ","T")
        runCatching{java.time.OffsetDateTime.parse(normalized).toInstant().toEpochMilli()}
            .getOrElse{java.time.LocalDateTime.parse(normalized).toInstant(java.time.ZoneOffset.UTC).toEpochMilli()}
    }.getOrNull()
    if(end==null){Text("Closing time unavailable",fontSize=12.sp);return}
    val delta=((end-clock312)/1000).coerceAtLeast(0)
    val d=delta/86400;val h=delta%86400/3600;val m=delta%3600/60;val sec=delta%60
    val label=when{
        delta<=0->"Closed · predictions ended"
        d>0->"Closes in ${d}d ${h}h ${m}m"
        h>0->"Closes in ${h}h ${m}m ${sec}s"
        else->"Closes in ${m}m ${sec}s"
    }
    Text(label,fontSize=12.sp,fontWeight=FontWeight.SemiBold,
         color=if(delta>0)MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.error)
}
