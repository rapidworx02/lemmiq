package com.lemmiq.app

import android.content.Context
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.Request
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject

private suspend fun connect610(ctx:Context,path:String,body:JSONObject?=null,method:String="POST"):JSONObject=withContext(Dispatchers.IO){
    val b=Request.Builder().url(BuildConfig.API_BASE_URL.trimEnd('/')+"/v610"+path)
    SessionStore(ctx).token?.let{b.header("Authorization","Bearer $it")}
    if(body!=null)b.method(method,body.toString().toRequestBody("application/json".toMediaType()))
    LemmiqHttp.client.newCall(b.build()).execute().use{r->
        val d=JSONObject(r.body?.string().orEmpty());if(!r.isSuccessful)error(d.optString("detail","HTTP ${r.code}"));d
    }
}
@Composable
fun Business610(onContact:(Int)->Unit){
    val ctx=LocalContext.current;val scope=rememberCoroutineScope()
    var data by remember{mutableStateOf<JSONObject?>(null)};var err by remember{mutableStateOf("")}
    var applying by remember{mutableStateOf(false)};var section by remember{mutableStateOf("discover")};var busy by remember{mutableStateOf(false)}
    fun refresh(){scope.launch{try{data=connect610(ctx,"/partners");err=""}catch(e:Exception){err=e.message.orEmpty()}}}
    LaunchedEffect(Unit){refresh()}
    Column(verticalArrangement=Arrangement.spacedBy(8.dp)){
        Text("Business Packages",style=MaterialTheme.typography.titleLarge)
        Text("Independent business directory. No Q/USDT investment or withdrawal services. LEMMIQ does not guarantee third-party performance.",fontSize=12.sp)
        if(err.isNotBlank())Text(err,color=MaterialTheme.colorScheme.error)
        val rows=data?.optJSONArray("items")
        val own=data?.optJSONArray("mine")
        val owned=(0 until (own?.length()?:0)).mapNotNull{own?.optJSONObject(it)?.optInt("id")}.toSet()
        val enabled=data?.optBoolean("enabled")==true
        if(data==null&&err.isBlank())LinearProgressIndicator(Modifier.fillMaxWidth())
        if(data?.optBoolean("enabled")==false)Text("Marketplace is not open yet.")
        if(enabled)Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(4.dp)){
            listOf("discover" to "Discover","mine" to "My businesses","applications" to "Applications").forEach{(key,label)->
                FilterChip(selected=section==key,onClick={section=key;applying=false},label={Text(label,fontSize=11.sp)},modifier=Modifier.weight(1f))
            }
        }
        if(section=="discover"&&rows?.length()==0&&enabled)Text("No approved businesses yet.")
        if(section=="mine"&&enabled&&(0 until (rows?.length()?:0)).none{idx->rows?.optJSONObject(idx)?.let{it.optBoolean("following")||it.optInt("id") in owned}==true})Text("Follow an approved business to see its updates here.")
        for(i in 0 until (rows?.length()?:0)){
            val p=rows?.optJSONObject(i)?:continue
            if(!enabled||section=="applications"||(section=="mine"&&!p.optBoolean("following")&&p.optInt("id") !in owned))continue
            Card{Column(Modifier.fillMaxWidth().padding(12.dp),verticalArrangement=Arrangement.spacedBy(5.dp)){
                Text(p.optString("name"),style=MaterialTheme.typography.titleMedium)
                Text(p.optString("category")+" · "+p.optString("country"),fontSize=12.sp)
                Text(p.optString("description"))
                if(p.optString("report").isNotBlank()){Text("Business update");Text(p.optString("report"));Text(p.optString("report_date").take(10),fontSize=11.sp)}
                Row(horizontalArrangement=Arrangement.spacedBy(5.dp)){
                    OutlinedButton({scope.launch{try{connect610(ctx,"/partners/${p.optInt("id")}/follow",JSONObject().put("action",if(p.optBoolean("following"))"UNFOLLOW" else "FOLLOW"));refresh()}catch(e:Exception){err=e.message.orEmpty()}}}){Text(if(p.optBoolean("following"))"Unfollow" else "Follow")}
                    if(p.optInt("owner_id")!=SessionStore(ctx).userId)Button({onContact(p.optInt("owner_id"))}){Text("Contact")}
                }
            }}
        }
        if(section=="applications"||!enabled){
            if(own?.length()==0)Text("No business applications yet.")
            for(i in 0 until (own?.length()?:0)){val p=own?.optJSONObject(i)?:continue;Card(Modifier.fillMaxWidth()){Column(Modifier.padding(12.dp)){Text(p.optString("name"),style=MaterialTheme.typography.titleMedium);Text("Application: "+p.optString("status"));Text(p.optString("requirements"),fontSize=12.sp)}}}
        }
        if(enabled&&section=="applications")Button({applying=!applying}){Text("Become a Business Partner")}
        if(applying&&section=="applications"&&enabled){
            val labels=listOf("name" to "Company name","country" to "Country","category" to "Category","registration" to "Registration/licences","contact" to "Contact","website" to "Website/supporting documents link","requirements" to "Business model and requirements")
            val values=remember{mutableStateMapOf<String,String>()}
            labels.forEach{(k,l)->OutlinedTextField(values[k].orEmpty(),{values[k]=it},Modifier.fillMaxWidth(),label={Text(l)})}
            Button(enabled=!busy,onClick={scope.launch{busy=true;try{val b=JSONObject();labels.forEach{(k,_)->b.put(k,values[k].orEmpty())};connect610(ctx,"/partners",b);applying=false;refresh()}catch(e:Exception){err=e.message.orEmpty()}finally{busy=false}}}){Text("Submit application")}
        }
        TextButton({refresh()}){Text("Refresh")}
    }
}
@Composable
fun Group610Media(gid:Int){
    val ctx=LocalContext.current;val scope=rememberCoroutineScope()
    var data by remember(gid){mutableStateOf<JSONObject?>(null)};var links by remember(gid){mutableStateOf<JSONObject?>(null)};var err by remember{mutableStateOf("")}
    LaunchedEffect(gid){try{data=connect610(ctx,"/groups/$gid/media");links=connect610(ctx,"/groups/$gid/links")}catch(e:Exception){err=e.message.orEmpty()}}
    Column(verticalArrangement=Arrangement.spacedBy(5.dp)){
        Text("Shared media and files")
        if(err.isNotBlank())Text(err)
        val rows=data?.optJSONArray("items")
        if(rows?.length()==0)Text("No shared attachments.")
        for(i in 0 until (rows?.length()?:0)){val a=rows?.optJSONObject(i)?:continue;Text(a.optString("kind")+" · "+a.optString("name"),fontSize=12.sp)}
        Text("Open the original attachment in the group chat.",fontSize=10.sp)
        val urls=links?.optJSONArray("items")
        if((urls?.length()?:0)>0)Text("Shared links")
        for(i in 0 until (urls?.length()?:0)){val x=urls?.optJSONObject(i)?:continue;Text(x.optString("url"),fontSize=11.sp)}
    }
}
@Composable
fun Group610Prefs(gid:Int,onSaved:()->Unit={}){
    val ctx=LocalContext.current;val scope=rememberCoroutineScope()
    var muted by remember{mutableStateOf(false)};var fav by remember{mutableStateOf(false)};var media by remember{mutableStateOf(true)}
    var ready by remember{mutableStateOf(false)};var status by remember{mutableStateOf("")};var report by remember{mutableStateOf(false)};var reason by remember{mutableStateOf("")}
    LaunchedEffect(gid){try{val d=connect610(ctx,"/groups/$gid/prefs");muted=d.optBoolean("muted");fav=d.optBoolean("favourite");media=d.optBoolean("media_visible",true);ready=true}catch(e:Exception){status=e.message.orEmpty()}}
    Column{
        Row{Checkbox(muted,{muted=it},enabled=ready);Text("Mute push notifications",Modifier.padding(top=12.dp))}
        Row{Checkbox(fav,{fav=it},enabled=ready);Text("Favourite",Modifier.padding(top=12.dp))}
        Row{Checkbox(media,{media=it},enabled=ready);Text("Media visibility preference",Modifier.padding(top=12.dp))}
        TextButton(enabled=ready,onClick={scope.launch{try{connect610(ctx,"/groups/$gid/prefs",JSONObject().put("muted",muted).put("favourite",fav).put("media_visible",media),"PUT");status="Saved";onSaved()}catch(e:Exception){status=e.message.orEmpty()}}}){Text("Save preferences")}
        TextButton({report=!report}){Text("Report group")}
        if(report){OutlinedTextField(reason,{reason=it},label={Text("Reason")});Button({scope.launch{try{connect610(ctx,"/groups/$gid/report",JSONObject().put("reason",reason));report=false;status="Report submitted"}catch(e:Exception){status=e.message.orEmpty()}}}){Text("Submit")}}
        if(status.isNotBlank())Text(status,fontSize=11.sp)
    }
}
