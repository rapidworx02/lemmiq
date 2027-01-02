package com.lemmiq.app

import android.content.Context
import com.google.gson.Gson
import com.google.gson.reflect.TypeToken
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.*
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.net.URLEncoder
import java.util.concurrent.TimeUnit

class SessionStore(context:Context){
    private val p=context.getSharedPreferences("lemmiq",Context.MODE_PRIVATE)
    var token:String?; get()=p.getString("token",null); set(v){p.edit().putString("token",v).apply()}
    var userId:Int; get()=p.getInt("uid",-1); set(v){p.edit().putInt("uid",v).apply()}
    var username:String?; get()=p.getString("username",null); set(v){p.edit().putString("username",v).apply()}
    var displayName:String?; get()=p.getString("display",null); set(v){p.edit().putString("display",v).apply()}
    fun clear(){p.edit().clear().apply()}
}

class Api(private val store:SessionStore){
    private val client=LemmiqHttp.client
    private val mediaClient=client.newBuilder()
        .connectTimeout(25,TimeUnit.SECONDS)
        .readTimeout(120,TimeUnit.SECONDS)
        .callTimeout(180,TimeUnit.SECONDS)
        .build()
    private val trustClient=client.newBuilder()
        .connectTimeout(25,TimeUnit.SECONDS)
        .readTimeout(90,TimeUnit.SECONDS)
        .callTimeout(105,TimeUnit.SECONDS)
        .build()
    private val gson=Gson()
    private val json="application/json; charset=utf-8".toMediaType()
    private val base=BuildConfig.API_BASE_URL.trimEnd('/')
    val serverUrl:String get()=base

    private fun b(url:String):Request.Builder{
        val x=Request.Builder().url(url)
        store.token?.let{x.header("Authorization","Bearer $it")}
        return x
    }
    private suspend fun req(r:Request,forTrust:Boolean=false):String=withContext(Dispatchers.IO){
        (if(forTrust)trustClient else client).newCall(r).execute().use{
            val body=it.body?.string().orEmpty()
            if(!it.isSuccessful) throw IOException(
                runCatching{gson.fromJson(body,Map::class.java)["detail"]?.toString()}.getOrNull()
                    ?: "HTTP ${it.code}"
            )
            body
        }
    }
    suspend fun register(u:String,n:String,p:String,referralCode:String=""):AuthResponse{
        val payload=mutableMapOf<String,Any>(
            "username" to u,
            "display_name" to n,
            "password" to p
        )
        if(referralCode.isNotBlank())payload["referral_code"]=referralCode.trim().uppercase()
        val rb=gson.toJson(payload).toRequestBody(json)
        return gson.fromJson(req(Request.Builder().url("$base/register").post(rb).build()),AuthResponse::class.java)
    }
    suspend fun login(u:String,p:String):AuthResponse{
        val rb=gson.toJson(mapOf("username" to u,"password" to p)).toRequestBody(json)
        return gson.fromJson(req(Request.Builder().url("$base/login").post(rb).build()),AuthResponse::class.java)
    }
    suspend fun officialSupportV2123():UserDto =
        gson.fromJson(req(b("$base/v2123/support").get().build()),UserDto::class.java)

    suspend fun me():UserDto = gson.fromJson(req(b("$base/me").get().build()),UserDto::class.java)
    suspend fun chats():List<ChatDto>{
        val t=req(b("$base/v21315/chats").get().build())
        return gson.fromJson(t,object:TypeToken<List<ChatDto>>(){}.type)
    }
    suspend fun search(q:String):List<UserDto>{
        val t=req(b("$base/users/search?q=${URLEncoder.encode(q,"UTF-8")}").get().build())
        return gson.fromJson(t,object:TypeToken<List<UserDto>>(){}.type)
    }
    suspend fun direct(uid:Int):ChatDto{
        val rb=gson.toJson(mapOf("user_id" to uid)).toRequestBody(json)
        return gson.fromJson(req(b("$base/chats/direct").post(rb).build()),ChatDto::class.java)
    }
    suspend fun messages(cid:Int,limit:Int=30,before:Int?=null):List<MessageDto>{
        val page=limit.coerceIn(1,100)
        val url="$base/v21315/chats/$cid/messages?limit=$page"+(before?.let{"&before=$it"}?:"")
        val t=req(b(url).get().build())
        return gson.fromJson(t,object:TypeToken<List<MessageDto>>(){}.type)
    }
    suspend fun send(cid:Int,text:String):MessageDto{
        val rb=gson.toJson(mapOf("text" to text)).toRequestBody(json)
        return gson.fromJson(req(b("$base/chats/$cid/messages").post(rb).build()),MessageDto::class.java)
    }
    suspend fun read(cid:Int){
        req(b("$base/chats/$cid/read").post("{}".toRequestBody(json)).build())
    }
    suspend fun settings(cid:Int,cat:String,mode:String,tone:String):ChatDto{
        val rb=gson.toJson(mapOf("category" to cat,"ai_mode" to mode,"tone" to tone)).toRequestBody(json)
        return gson.fromJson(req(b("$base/chats/$cid/settings").put(rb).build()),ChatDto::class.java)
    }
    suspend fun suggest(cid:Int):SuggestResponse{
        return gson.fromJson(req(b("$base/chats/$cid/suggest").post("{}".toRequestBody(json)).build()),SuggestResponse::class.java)
    }
    suspend fun moments():List<MomentDto>{
        val t=req(b("$base/moments").get().build())
        return gson.fromJson(t,object:TypeToken<List<MomentDto>>(){}.type)
    }
    suspend fun postMoment(text:String):MomentDto{
        val rb=gson.toJson(mapOf("text" to text)).toRequestBody(json)
        return gson.fromJson(req(b("$base/moments").post(rb).build()),MomentDto::class.java)
    }
    suspend fun trustCheck(text:String):TrustResult{
        val rb=gson.toJson(mapOf("text" to text)).toRequestBody(json)
        return gson.fromJson(req(b("$base/trust/check").post(rb).build(),forTrust=true),TrustResult::class.java)
    }

    suspend fun agentBrief():AgentBrief {
        return gson.fromJson(req(b("$base/agent/brief").get().build()),AgentBrief::class.java)
    }

    suspend fun agentProfile(days:Int=30):StyleProfile {
        return gson.fromJson(
            req(b("$base/agent/profile?days=$days").get().build()),
            StyleProfile::class.java
        )
    }

    suspend fun askAgent(question:String,days:Int=30,external:List<ExternalSnippet> = emptyList()):AgentAnswer {
        val rb=gson.toJson(mapOf("question" to question,"days" to days,"external_context" to external)).toRequestBody(json)
        return gson.fromJson(
            req(b("$base/agent/ask").post(rb).build()),
            AgentAnswer::class.java
        )
    }

    suspend fun summarizeChat(cid:Int):ChatSummary {
        return gson.fromJson(
            req(b("$base/agent/chats/$cid/summary").get().build()),
            ChatSummary::class.java
        )
    }

    suspend fun searchMemory(q:String):List<MemorySearchItem> {
        val encoded=URLEncoder.encode(q,"UTF-8")
        val t=req(b("$base/agent/search?q=$encoded").get().build())
        return gson.fromJson(t,object:TypeToken<List<MemorySearchItem>>(){}.type)
    }

    suspend fun qDailyBrief():QDailyBriefDto =
        gson.fromJson(req(b("$base/v26/q/brief").get().build()),QDailyBriefDto::class.java)

    suspend fun qDo(question:String):QDoResponseDto {
        val rb=gson.toJson(mapOf("question" to question)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v26/q/do").post(rb).build()),QDoResponseDto::class.java)
    }

    suspend fun qCoordination():QCoordinationListDto =
        gson.fromJson(req(b("$base/v26/q/coordination").get().build()),QCoordinationListDto::class.java)

    suspend fun createQCoordination(targetIds:List<Int>,kind:String,prompt:String,options:List<String>):QCoordinationCreateDto {
        val rb=gson.toJson(mapOf(
            "target_user_ids" to targetIds,"kind" to kind,"prompt" to prompt,"options" to options
        )).toRequestBody(json)
        return gson.fromJson(req(b("$base/v26/q/coordination").post(rb).build()),QCoordinationCreateDto::class.java)
    }

    suspend fun respondQCoordination(id:Int,choice:String,note:String):QCoordinationDto {
        val rb=gson.toJson(mapOf("choice" to choice,"note" to note)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v26/q/coordination/$id/respond").post(rb).build()),QCoordinationDto::class.java)
    }


    // ---------- LEMMIQ V2.7 ----------
    suspend fun qHome():QHomeDto =
        gson.fromJson(req(b("$base/v27/q/home").get().build()),QHomeDto::class.java)

    suspend fun visionList(q:String=""):List<VisionMemoryDto>{
        val url="$base/v27/vision"+if(q.isBlank())"" else "?q=${URLEncoder.encode(q,"UTF-8")}"
        val t=req(b(url).get().build())
        return gson.fromJson(t,object:TypeToken<List<VisionMemoryDto>>(){}.type)
    }

    suspend fun visionScan(name:String,mime:String,bytes:ByteArray,question:String):VisionMemoryDto{
        val body=MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("question",question)
            .addFormDataPart("save","true")
            .addFormDataPart("file",name,bytes.toRequestBody(mime.toMediaType()))
            .build()
        val text=withContext(Dispatchers.IO){
            mediaClient.newCall(b("$base/v27/vision").post(body).build()).execute().use{res->
                val response=res.body?.string().orEmpty()
                if(!res.isSuccessful)throw IOException("Q Vision HTTP ${res.code}: ${response.take(240)}")
                response
            }
        }
        return gson.fromJson(text,VisionMemoryDto::class.java)
    }

    suspend fun visionAsk(id:Int,question:String):VisionMemoryDto{
        val rb=gson.toJson(mapOf("question" to question)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v27/vision/$id/ask").post(rb).build()),VisionMemoryDto::class.java)
    }

    suspend fun deleteVision(id:Int){req(b("$base/v27/vision/$id").delete().build())}

    suspend fun visionMediaBytes(id:Int):ByteArray=withContext(Dispatchers.IO){
        mediaClient.newCall(b("$base/v27/vision/$id/media").get().build()).execute().use{res->
            if(!res.isSuccessful)throw IOException("Vision media HTTP ${res.code}")
            res.body?.bytes()?:throw IOException("Empty Vision media")
        }
    }

    suspend fun qCoordinationV27():QCoordinationListDto =
        gson.fromJson(req(b("$base/v27/q/coordination").get().build()),QCoordinationListDto::class.java)

    suspend fun createQCoordinationV27(targetIds:List<Int>,kind:String,prompt:String,options:List<String>):QCoordinationCreateDto {
        val rb=gson.toJson(mapOf("target_user_ids" to targetIds,"kind" to kind,"prompt" to prompt,"options" to options)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v27/q/coordination").post(rb).build()),QCoordinationCreateDto::class.java)
    }

    suspend fun respondQCoordinationV27(id:Int,choice:String,note:String):QCoordinationDto {
        val rb=gson.toJson(mapOf("choice" to choice,"note" to note)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v27/q/coordination/$id/respond").post(rb).build()),QCoordinationDto::class.java)
    }

    suspend fun cancelQCoordination(requestKey:String){
        req(b("$base/v27/q/coordination/${URLEncoder.encode(requestKey,"UTF-8")}").delete().build())
    }

    suspend fun actionPrefs310():ActionPrefs310 = gson.fromJson(req(b("$base/v310/q/actions/preferences").get().build()),ActionPrefs310::class.java)
    suspend fun saveActionPrefs310(p:ActionPrefs310):ActionPrefs310 = gson.fromJson(req(b("$base/v310/q/actions/preferences").put(gson.toJson(p).toRequestBody(json)).build()),ActionPrefs310::class.java)
    suspend fun actionDecision310(id:Int,action:String,text:String){req(b("$base/v310/q/actions/$id/decision").post(gson.toJson(mapOf("action" to action,"text" to text)).toRequestBody(json)).build())}
    suspend fun actionThread310():ActionFeed310 = gson.fromJson(req(b("$base/v2106/q/thread").get().build()),ActionFeed310::class.java)
    suspend fun qThreadV2106():QThreadDto =
        gson.fromJson(req(b("$base/v2106/q/thread").get().build()),QThreadDto::class.java)
    suspend fun markQThreadReadV2106(){
        req(b("$base/v2106/q/thread/read").post("{}".toRequestBody(json)).build())
    }

    suspend fun pushInsight(e:PhoneEvent){
        val payload=mapOf(
            "client_event_id" to e.client_event_id, "category" to e.category,
            "source" to e.source, "title" to e.title, "detail" to e.detail,
            "amount_cents" to e.amount_cents, "direction" to e.direction,
            "occurred_at" to e.occurred_at)
        req(b("$base/insights/events").post(gson.toJson(payload).toRequestBody(json)).build())
    }
    suspend fun insightBrief():InsightBrief {
        return gson.fromJson(req(b("$base/insights/brief").get().build()),InsightBrief::class.java)
    }
    suspend fun updateInsight(e:PhoneEvent):PhoneEvent {
        val payload=mapOf(
            "category" to e.category,"source" to e.source,"title" to e.title,"detail" to e.detail,
            "amount_cents" to e.amount_cents,"direction" to e.direction,"occurred_at" to e.occurred_at
        )
        val id=URLEncoder.encode(e.client_event_id,"UTF-8")
        return gson.fromJson(
            req(b("$base/insights/client-events/$id").put(gson.toJson(payload).toRequestBody(json)).build()),
            PhoneEvent::class.java
        )
    }
    suspend fun deleteInsight(clientEventId:String){
        val id=URLEncoder.encode(clientEventId,"UTF-8")
        req(b("$base/insights/client-events/$id").delete().build())
    }
    suspend fun clearInsights(scope:String="ALL"){
        req(b("$base/insights/events?scope=${URLEncoder.encode(scope,"UTF-8")}").delete().build())
    }

    suspend fun upload(cid:Int,name:String,mime:String,bytes:ByteArray):MessageDto {
        val body=MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("file",name,bytes.toRequestBody(mime.toMediaType()))
            .build()
        return gson.fromJson(withContext(Dispatchers.IO){
            mediaClient.newCall(b("$base/chats/$cid/attachments").post(body).build()).execute().use{res->
                val response=res.body?.string().orEmpty()
                if(!res.isSuccessful)throw IOException("Upload HTTP ${res.code}: ${response.take(220)}")
                response
            }
        },MessageDto::class.java)
    }

    suspend fun uploadStream(cid:Int,name:String,fileBody:RequestBody):MessageDto {
        val body=MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("file",name,fileBody)
            .build()
        return gson.fromJson(withContext(Dispatchers.IO){
            mediaClient.newCall(b("$base/chats/$cid/attachments").post(body).build()).execute().use{res->
                val response=res.body?.string().orEmpty()
                if(!res.isSuccessful)throw IOException("Upload HTTP ${res.code}: ${response.take(220)}")
                response
            }
        },MessageDto::class.java)
    }

    suspend fun shareContact(cid:Int,name:String,phone:String):MessageDto {
        val jsonBody=gson.toJson(mapOf("display_name" to name,"phone" to phone)).toRequestBody(json)
        return gson.fromJson(req(b("$base/chats/$cid/contacts").post(jsonBody).build()),MessageDto::class.java)
    }

    suspend fun mediaBytes(id:Int):ByteArray=withContext(Dispatchers.IO){
        mediaClient.newCall(b("$base/media/$id").get().build()).execute().use { response->
            if(!response.isSuccessful)throw IOException("Media HTTP ${response.code}")
            response.body?.bytes()?:throw IOException("Empty attachment")
        }
    }

    suspend fun registerPush(token:String){
        val reqBody=gson.toJson(mapOf("token" to token)).toRequestBody(json)
        req(b("$base/push/register").post(reqBody).build())
    }
    suspend fun pushStatus():PushStatusDto {
        return gson.fromJson(req(b("$base/push/status").get().build()),PushStatusDto::class.java)
    }

    suspend fun unregisterPush(token:String,bearer:String?=null){
        val reqBody=gson.toJson(mapOf("token" to token)).toRequestBody(json)
        val builder=Request.Builder().url("$base/push/unregister")
        (bearer?:store.token)?.let{builder.header("Authorization","Bearer $it")}
        req(builder.delete(reqBody).build())
    }

    suspend fun externalSuggest(contact:String,source:String,context:List<ExternalSnippet>):SuggestResponse {
        val reqBody=gson.toJson(mapOf("source" to source,"contact" to contact,"messages" to context,"tone" to "Natural")).toRequestBody(json)
        return gson.fromJson(req(b("$base/external/suggest").post(reqBody).build()),SuggestResponse::class.java)
    }



    suspend fun businessProfile():BusinessProfileDto {
        return gson.fromJson(req(b("$base/business/profile").get().build()),BusinessProfileDto::class.java)
    }

    suspend fun saveBusinessProfile(p:BusinessProfileDto):BusinessProfileDto {
        val body=gson.toJson(p).toRequestBody(json)
        return gson.fromJson(req(b("$base/business/profile").put(body).build()),BusinessProfileDto::class.java)
    }

    suspend fun businessKnowledge():List<BusinessKnowledgeDto> {
        val t=req(b("$base/business/knowledge").get().build())
        return gson.fromJson(t,object:TypeToken<List<BusinessKnowledgeDto>>(){}.type)
    }

    suspend fun addBusinessKnowledge(category:String,title:String,content:String,source:String="Manual"):BusinessKnowledgeDto {
        val body=gson.toJson(mapOf("category" to category,"title" to title,"content" to content,"source" to source,
            "approved" to true,"active" to true)).toRequestBody(json)
        return gson.fromJson(req(b("$base/business/knowledge").post(body).build()),BusinessKnowledgeDto::class.java)
    }

    suspend fun updateBusinessKnowledge308(k:BusinessKnowledgeDto):BusinessKnowledgeDto {
        val body=gson.toJson(k).toRequestBody(json)
        return gson.fromJson(req(b("$base/business/knowledge/${k.id}").put(body).build()),BusinessKnowledgeDto::class.java)
    }
    suspend fun businessCustomers308():List<BusinessCustomer308>{
        val t=req(b("$base/business/customers").get().build())
        return gson.fromJson(t,object:TypeToken<List<BusinessCustomer308>>(){}.type)
    }
    suspend fun deleteBusinessKnowledge(id:Int){
        req(b("$base/business/knowledge/$id").delete().build())
    }

    suspend fun uploadBusinessKnowledge(name:String,mime:String,bytes:ByteArray):BusinessKnowledgeDto {
        val body=MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("file",name,bytes.toRequestBody(mime.toMediaType())).build()
        val text=withContext(Dispatchers.IO){
            mediaClient.newCall(b("$base/business/knowledge/upload").post(body).build()).execute().use{res->
                val response=res.body?.string().orEmpty()
                if(!res.isSuccessful)throw IOException("Knowledge upload HTTP ${res.code}: ${response.take(220)}")
                response
            }
        }
        return gson.fromJson(text,BusinessKnowledgeDto::class.java)
    }

    suspend fun businessDiagnostics309(cid:Int):BusinessDiagnostics309 {
        return gson.fromJson(req(b("$base/business/chats/$cid/diagnostics").get().build()),BusinessDiagnostics309::class.java)
    }
    suspend fun businessChat(cid:Int):BusinessChatBundle {
        return gson.fromJson(req(b("$base/business/chats/$cid").get().build()),BusinessChatBundle::class.java)
    }

    suspend fun saveBusinessChat(cid:Int,enabled:Boolean,mode:String,label:String):BusinessChatSettingDto {
        val rb=gson.toJson(mapOf("enabled" to enabled,"mode" to mode,"customer_label" to label)).toRequestBody(json)
        return gson.fromJson(req(b("$base/business/chats/$cid").put(rb).build()),BusinessChatSettingDto::class.java)
    }

    suspend fun saveBusinessMemory(cid:Int,notes:String,tags:String):BusinessMemoryDto {
        val rb=gson.toJson(mapOf("notes" to notes,"tags" to tags)).toRequestBody(json)
        return gson.fromJson(req(b("$base/business/chats/$cid/memory").put(rb).build()),BusinessMemoryDto::class.java)
    }

    suspend fun businessSuggest(cid:Int):BusinessSuggestionDto {
        return gson.fromJson(req(b("$base/business/chats/$cid/suggest").post("{}".toRequestBody(json)).build()),BusinessSuggestionDto::class.java)
    }

    suspend fun businessLearn(cid:Int):BusinessLearnResponse {
        return gson.fromJson(req(b("$base/business/chats/$cid/learn").post("{}".toRequestBody(json)).build()),BusinessLearnResponse::class.java)
    }

    suspend fun approveBusinessLearning(x:BusinessLearnCandidate):BusinessKnowledgeDto {
        val rb=gson.toJson(x).toRequestBody(json)
        return gson.fromJson(req(b("$base/business/learn/approve").post(rb).build()),BusinessKnowledgeDto::class.java)
    }


    // ---------- LEMMIQ V2.4 ----------
    suspend fun groups():List<GroupDto>{
        val t=req(b("$base/v24/groups").get().build())
        return gson.fromJson(t,object:TypeToken<List<GroupDto>>(){}.type)
    }
    suspend fun group(gid:Int):GroupDto =
        gson.fromJson(req(b("$base/v24/groups/$gid").get().build()),GroupDto::class.java)
    suspend fun createGroup(name:String,memberIds:List<Int>):GroupDto{
        val rb=gson.toJson(mapOf("name" to name,"member_ids" to memberIds)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v24/groups").post(rb).build()),GroupDto::class.java)
    }
    suspend fun groupMessages(gid:Int,limit:Int=30,before:Int?=null):List<GroupMessageDto>{
        val url="$base/v24/groups/$gid/messages?limit=${limit.coerceIn(20,100)}"+(before?.let{"&before=$it"}?:"")
        val t=req(b(url).get().build())
        return gson.fromJson(t,object:TypeToken<List<GroupMessageDto>>(){}.type)
    }
    suspend fun readGroup(gid:Int){req(b("$base/v24/groups/$gid/read").post("{}".toRequestBody(json)).build())}
    suspend fun sendGroup(gid:Int,text:String):GroupMessageDto{
        val rb=gson.toJson(mapOf("text" to text)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v24/groups/$gid/messages").post(rb).build()),GroupMessageDto::class.java)
    }
    suspend fun groupSuggest(gid:Int):SuggestResponse =
        gson.fromJson(req(b("$base/v24/groups/$gid/suggest").post("{}".toRequestBody(json)).build()),SuggestResponse::class.java)
    suspend fun groupSummary(gid:Int):GroupSummaryDto =
        gson.fromJson(req(b("$base/v24/groups/$gid/summary").post("{}".toRequestBody(json)).build()),GroupSummaryDto::class.java)
    suspend fun groupAsk(gid:Int,question:String):GroupAskDto{
        val rb=gson.toJson(mapOf("question" to question)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v24/groups/$gid/ask").post(rb).build()),GroupAskDto::class.java)
    }
    suspend fun uploadGroupPhoto(gid:Int,name:String,mime:String,bytes:ByteArray):GroupDto{
        val body=MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("file",name,bytes.toRequestBody(mime.toMediaType())).build()
        val text=withContext(Dispatchers.IO){
            mediaClient.newCall(b("$base/v24/groups/$gid/photo").post(body).build()).execute().use{res->
                val response=res.body?.string().orEmpty()
                if(!res.isSuccessful)throw IOException("Group photo HTTP ${res.code}: ${response.take(220)}")
                response
            }
        }
        return gson.fromJson(text,GroupDto::class.java)
    }
    suspend fun saveGroupSettings(gid:Int,mode:String,tone:String):GroupDto{
        val rb=gson.toJson(mapOf("ai_mode" to mode,"tone" to tone)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v24/groups/$gid/settings").put(rb).build()),GroupDto::class.java)
    }
    suspend fun addGroupMember(gid:Int,uid:Int):GroupDto{
        val rb=gson.toJson(mapOf("user_id" to uid)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v24/groups/$gid/members").post(rb).build()),GroupDto::class.java)
    }
    suspend fun setGroupRole(gid:Int,uid:Int,role:String):GroupDto{
        val rb=gson.toJson(mapOf("role" to role)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v24/groups/$gid/members/$uid").put(rb).build()),GroupDto::class.java)
    }
    suspend fun removeGroupMember(gid:Int,uid:Int){req(b("$base/v24/groups/$gid/members/$uid").delete().build())}
    suspend fun uploadGroup(gid:Int,name:String,mime:String,bytes:ByteArray):GroupMessageDto{
        val body=MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("file",name,bytes.toRequestBody(mime.toMediaType())).build()
        val text=withContext(Dispatchers.IO){
            mediaClient.newCall(b("$base/v24/groups/$gid/attachments").post(body).build()).execute().use{res->
                val response=res.body?.string().orEmpty()
                if(!res.isSuccessful)throw IOException("Group upload HTTP ${res.code}: ${response.take(220)}")
                response
            }
        }
        return gson.fromJson(text,GroupMessageDto::class.java)
    }
    suspend fun uploadGroupStream(gid:Int,name:String,fileBody:RequestBody):GroupMessageDto{
        val body=MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("file",name,fileBody).build()
        val text=withContext(Dispatchers.IO){
            mediaClient.newCall(b("$base/v24/groups/$gid/attachments").post(body).build()).execute().use{res->
                val response=res.body?.string().orEmpty()
                if(!res.isSuccessful)throw IOException("Group upload HTTP ${res.code}: ${response.take(220)}")
                response
            }
        }
        return gson.fromJson(text,GroupMessageDto::class.java)
    }
    suspend fun groupMediaBytes(id:Int):ByteArray=withContext(Dispatchers.IO){
        mediaClient.newCall(b("$base/v24/group-media/$id").get().build()).execute().use{res->
            if(!res.isSuccessful)throw IOException("Group media HTTP ${res.code}")
            res.body?.bytes()?:throw IOException("Empty group media")
        }
    }

    suspend fun sendVoice(cid:Int,bytes:ByteArray,durationMs:Int):MessageDto{
        val body=MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("duration_ms",durationMs.toString())
            .addFormDataPart("file","voice-note.m4a",bytes.toRequestBody("audio/mp4".toMediaType())).build()
        val text=withContext(Dispatchers.IO){
            mediaClient.newCall(b("$base/v24/chats/$cid/voice").post(body).build()).execute().use{res->
                val response=res.body?.string().orEmpty()
                if(!res.isSuccessful)throw IOException("Voice HTTP ${res.code}: ${response.take(220)}")
                response
            }
        }
        return gson.fromJson(text,MessageDto::class.java)
    }
    suspend fun sendGroupVoice(gid:Int,bytes:ByteArray,durationMs:Int):GroupMessageDto{
        val body=MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("duration_ms",durationMs.toString())
            .addFormDataPart("file","voice-note.m4a",bytes.toRequestBody("audio/mp4".toMediaType())).build()
        val text=withContext(Dispatchers.IO){
            mediaClient.newCall(b("$base/v24/groups/$gid/voice").post(body).build()).execute().use{res->
                val response=res.body?.string().orEmpty()
                if(!res.isSuccessful)throw IOException("Group voice HTTP ${res.code}: ${response.take(220)}")
                response
            }
        }
        return gson.fromJson(text,GroupMessageDto::class.java)
    }
    suspend fun voiceAi(mid:Int):VoiceAiDto =
        gson.fromJson(req(b("$base/v24/voice/$mid/ai").post("{}".toRequestBody(json)).build()),VoiceAiDto::class.java)

    suspend fun callStatus():CallStatusDto =
        gson.fromJson(req(b("$base/v24/calls/status").get().build()),CallStatusDto::class.java)
    suspend fun callDetail(id:String):CallDto =
        gson.fromJson(req(b("$base/v24/calls/$id").get().build()),CallDto::class.java)
    suspend fun startCall(cid:Int,callType:String="VOICE"):CallJoinDto{
        val rb=gson.toJson(mapOf("chat_id" to cid,"call_type" to callType.uppercase())).toRequestBody(json)
        return gson.fromJson(req(b("$base/v24/calls/start").post(rb).build()),CallJoinDto::class.java)
    }
    suspend fun joinCall(id:String):CallJoinDto =
        gson.fromJson(req(b("$base/v24/calls/$id/join").post("{}".toRequestBody(json)).build()),CallJoinDto::class.java)
    suspend fun declineCall(id:String){req(b("$base/v24/calls/$id/decline").post("{}".toRequestBody(json)).build())}
    suspend fun endCall(id:String){req(b("$base/v24/calls/$id/end").post("{}".toRequestBody(json)).build())}
    suspend fun chatCalls(cid:Int):List<CallDto>{
        val t=req(b("$base/v24/chats/$cid/calls").get().build())
        return gson.fromJson(t,object:TypeToken<List<CallDto>>(){}.type)
    }
    suspend fun callHistory():List<CallDto>{
        val t=req(b("$base/v24/calls").get().build())
        return gson.fromJson(t,object:TypeToken<List<CallDto>>(){}.type)
    }

    suspend fun statuses():List<StatusDto>{
        val t=req(b("$base/v24/status").get().build())
        return gson.fromJson(t,object:TypeToken<List<StatusDto>>(){}.type)
    }
    suspend fun postStatusText(text:String):StatusDto{
        val rb=gson.toJson(mapOf("text" to text)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v24/status/text").post(rb).build()),StatusDto::class.java)
    }
    suspend fun postStatusMedia(name:String,mime:String,bytes:ByteArray,caption:String=""):StatusDto{
        val body=MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("caption",caption)
            .addFormDataPart("file",name,bytes.toRequestBody(mime.toMediaType())).build()
        val text=withContext(Dispatchers.IO){
            mediaClient.newCall(b("$base/v24/status/media").post(body).build()).execute().use{res->
                val response=res.body?.string().orEmpty()
                if(!res.isSuccessful)throw IOException("Status upload HTTP ${res.code}: ${response.take(220)}")
                response
            }
        }
        return gson.fromJson(text,StatusDto::class.java)
    }
    suspend fun viewStatus(id:Int):StatusDto =
        gson.fromJson(req(b("$base/v24/status/$id/view").post("{}".toRequestBody(json)).build()),StatusDto::class.java)
    suspend fun deleteStatus(id:Int){req(b("$base/v24/status/$id").delete().build())}
    suspend fun statusMediaBytes(id:Int):ByteArray=withContext(Dispatchers.IO){
        mediaClient.newCall(b("$base/v24/status/$id/media").get().build()).execute().use{res->
            if(!res.isSuccessful)throw IOException("Status media HTTP ${res.code}")
            res.body?.bytes()?:throw IOException("Empty status media")
        }
    }


    suspend fun trustCheckV24(text:String,refresh:Boolean=false):TrustHistoryDto{
        val rb=gson.toJson(mapOf("text" to text)).toRequestBody(json)
        return gson.fromJson(req(b("$base/trust/check${if(refresh)"?refresh=true" else ""}").post(rb).build(),forTrust=true),TrustHistoryDto::class.java)
    }
    suspend fun trustHistory(q:String=""):List<TrustHistoryDto>{
        val url="$base/trust/history"+if(q.isBlank())"" else "?q=${URLEncoder.encode(q,"UTF-8")}"
        val t=req(b(url).get().build())
        return gson.fromJson(t,object:TypeToken<List<TrustHistoryDto>>(){}.type)
    }
    suspend fun deleteTrustHistory(id:Int){req(b("$base/trust/history/$id").delete().build())}
    suspend fun clearTrustHistory(){req(b("$base/trust/history").delete().build())}

    suspend fun socialBrief():SocialBriefDto =
        gson.fromJson(req(b("$base/v24/social-iq/brief").get().build()),SocialBriefDto::class.java)
    suspend fun scanSocial():SocialScanDto =
        gson.fromJson(req(b("$base/v24/social-iq/scan").post("{}".toRequestBody(json)).build()),SocialScanDto::class.java)
    suspend fun deleteSocialMemory(id:Int){req(b("$base/v24/social-iq/memories/$id").delete().build())}

    suspend fun uploadProfilePhoto(name:String,mime:String,bytes:ByteArray):UserDto{
        val body=MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("file",name,bytes.toRequestBody(mime.toMediaType())).build()
        val text=withContext(Dispatchers.IO){
            mediaClient.newCall(b("$base/v24/profile/avatar").post(body).build()).execute().use{res->
                val response=res.body?.string().orEmpty()
                if(!res.isSuccessful)throw IOException("Profile photo HTTP ${res.code}: ${response.take(220)}")
                response
            }
        }
        return gson.fromJson(text,UserDto::class.java)
    }
    suspend fun removeProfilePhoto():UserDto =
        gson.fromJson(req(b("$base/v24/profile/avatar").delete().build()),UserDto::class.java)
    // V21351: self-only avatar availability diagnostic.
    internal suspend fun avatarStatusV21351():AvatarStatusV21351 =
        gson.fromJson(req(b("$base/v24/profile/avatar/status").get().build()),AvatarStatusV21351::class.java)

    suspend fun editMessage(mid:Int,text:String):MessageDto{
        val rb=gson.toJson(mapOf("text" to text)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v24/messages/$mid").put(rb).build()),MessageDto::class.java)
    }
    suspend fun deleteMessage(mid:Int,scope:String){req(b("$base/v24/messages/$mid?scope=$scope").delete().build())}
    suspend fun deleteGroupMessage(gid:Int,mid:Int,scope:String){req(b("$base/v24/groups/$gid/messages/$mid?scope=$scope").delete().build())}
    suspend fun reactMessage(mid:Int,emoji:String):MessageDto{
        val rb=gson.toJson(mapOf("emoji" to emoji)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v24/messages/$mid/reaction").post(rb).build()),MessageDto::class.java)
    }
    suspend fun replyMessage(cid:Int,text:String,replyTo:Int):MessageDto{
        val rb=gson.toJson(mapOf("text" to text,"reply_to_message_id" to replyTo)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v24/chats/$cid/reply").post(rb).build()),MessageDto::class.java)
    }
    suspend fun forwardMediaV21318(mid:Int,chatIds:List<Int>,groupIds:List<Int>,sourceKind:String):Int{
        val rb=gson.toJson(mapOf("chat_ids" to chatIds,"group_ids" to groupIds,"source_kind" to sourceKind)).toRequestBody(json)
        val data=gson.fromJson(req(b("$base/v24/messages/$mid/forward-media").post(rb).build()),com.google.gson.JsonObject::class.java)
        return data.get("count")?.asInt?.takeIf{it>0}?:throw IOException("No messages forwarded. Update server first.")
    }
    suspend fun forwardMessage(mid:Int,chatIds:List<Int>){
        val rb=gson.toJson(mapOf("chat_ids" to chatIds)).toRequestBody(json)
        req(b("$base/v24/messages/$mid/forward").post(rb).build())
    }
    suspend fun searchChat(cid:Int,q:String):List<MessageDto>{
        val t=req(b("$base/v24/chats/$cid/search?q=${URLEncoder.encode(q,"UTF-8")}").get().build())
        return gson.fromJson(t,object:TypeToken<List<MessageDto>>(){}.type)
    }
    suspend fun chatPreferences(cid:Int):ChatPrefDto =
        gson.fromJson(req(b("$base/v24/chats/$cid/preferences").get().build()),ChatPrefDto::class.java)
    suspend fun updateChatPreferences(cid:Int,payload:Map<String,Any?>):ChatPrefDto{
        val rb=gson.toJson(payload).toRequestBody(json)
        return gson.fromJson(req(b("$base/v24/chats/$cid/preferences").put(rb).build()),ChatPrefDto::class.java)
    }
    suspend fun privacy():PrivacyDto =
        gson.fromJson(req(b("$base/v24/privacy").get().build()),PrivacyDto::class.java)
    suspend fun savePrivacy(p:PrivacyDto):PrivacyDto =
        gson.fromJson(req(b("$base/v24/privacy").put(gson.toJson(p).toRequestBody(json)).build()),PrivacyDto::class.java)
    suspend fun blockUser(uid:Int){req(b("$base/v24/users/$uid/block").post("{}".toRequestBody(json)).build())}
    suspend fun unblockUser(uid:Int){req(b("$base/v24/users/$uid/block").delete().build())}
    suspend fun reportUser(uid:Int,details:String){
        val rb=gson.toJson(mapOf("reason" to "OTHER","details" to details)).toRequestBody(json)
        req(b("$base/v24/users/$uid/report").post(rb).build())
    }


    // ---------- LEMMIQ V2.8 Q Economy ----------
    suspend fun qWallet():QWalletDto =
        gson.fromJson(req(b("$base/v28/wallet").get().build()),QWalletDto::class.java)

    suspend fun qLedger():List<QLedgerDto>{
        val t=req(b("$base/v28/wallet/ledger").get().build())
        return gson.fromJson(t,object:TypeToken<List<QLedgerDto>>(){}.type)
    }

    suspend fun qClaimDaily():QWalletDto =
        gson.fromJson(req(b("$base/v28/wallet/claim-daily").post("{}".toRequestBody(json)).build()),QWalletDto::class.java)

    suspend fun qTransfer(username:String,amount:Double,note:String="LEMMIQ Q transfer"){
        val rb=gson.toJson(mapOf("username" to username,"amount_q" to amount,"note" to note)).toRequestBody(json)
        req(b("$base/v28/wallet/transfer").post(rb).build())
    }

    suspend fun qReferrals():QReferralSummaryDto =
        gson.fromJson(req(b("$base/v28/referrals").get().build()),QReferralSummaryDto::class.java)

    suspend fun qClaimReferral(code:String){
        val rb=gson.toJson(mapOf("code" to code)).toRequestBody(json)
        req(b("$base/v28/referrals/claim").post(rb).build())
    }

    suspend fun qPaymentOrders():List<QPaymentOrderDto>{
        val t=req(b("$base/v28/payments/orders").get().build())
        return gson.fromJson(t,object:TypeToken<List<QPaymentOrderDto>>(){}.type)
    }

    suspend fun qCreatePaymentOrder(packageCode:String,network:String):QPaymentOrderDto{
        val rb=gson.toJson(mapOf("package_code" to packageCode,"network" to network)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v28/payments/orders").post(rb).build()),QPaymentOrderDto::class.java)
    }

    suspend fun qSubmitPayment(orderId:Int,txHash:String,note:String=""):QPaymentOrderDto{
        val rb=gson.toJson(mapOf("tx_hash" to txHash,"note" to note)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v28/payments/orders/$orderId/submit").post(rb).build()),QPaymentOrderDto::class.java)
    }

    // ---------- LEMMIQ V2.10.9 / V2.10.7.4 Q Economy integration ----------
    suspend fun qEarningCycles():QEarningCyclesDto =
        gson.fromJson(req(b("$base/v21074/earning-cycles").get().build()),QEarningCyclesDto::class.java)

    suspend fun qWeeklyActive():QWeeklyActiveDto =
        gson.fromJson(req(b("$base/v21074/weekly-active").get().build()),QWeeklyActiveDto::class.java)

    suspend fun qClaimWeeklyActive():QWeeklyActiveDto{
        req(b("$base/v21074/weekly-active/claim").post("{}".toRequestBody(json)).build())
        return qWeeklyActive()
    }

    suspend fun qRebuyOptions():QRebuyOptionsDto =
        gson.fromJson(req(b("$base/v21074/packages/rebuy/options").get().build()),QRebuyOptionsDto::class.java)

    suspend fun qRebuyOrders():List<QRebuyOrderDto>{
        val t=req(b("$base/v21074/packages/rebuy/orders").get().build())
        return gson.fromJson(t,object:TypeToken<List<QRebuyOrderDto>>(){}.type)
    }

    suspend fun qCreateRebuyOrder(packageCode:String,network:String,qAmount:Double):QRebuyOrderDto{
        val rb=gson.toJson(mapOf("target_package_code" to packageCode,"network" to network,"q_amount" to qAmount)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v21074/packages/rebuy/orders").post(rb).build()),QRebuyOrderDto::class.java)
    }

    suspend fun qCancelRebuyOrder(id:Int){
        req(b("$base/v21074/packages/rebuy/orders/$id/cancel").post("{}".toRequestBody(json)).build())
    }

    suspend fun qWithdrawalConfig():QWithdrawalConfigDto =
        gson.fromJson(req(b("$base/v21074/withdrawals/config").get().build()),QWithdrawalConfigDto::class.java)

    suspend fun qWithdrawals():List<QWithdrawalDto>{
        val t=req(b("$base/v21074/withdrawals").get().build())
        return gson.fromJson(t,object:TypeToken<List<QWithdrawalDto>>(){}.type)
    }

    suspend fun qCreateWithdrawal(amountQ:Double,network:String,address:String):QWithdrawalDto{
        val rb=gson.toJson(mapOf("amount_q" to amountQ,"network" to network,"destination_address" to address)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v21074/withdrawals").post(rb).build()),QWithdrawalDto::class.java)
    }

    suspend fun qCancelWithdrawal(id:Int):QWithdrawalDto =
        gson.fromJson(req(b("$base/v21074/withdrawals/$id/cancel").post("{}".toRequestBody(json)).build()),QWithdrawalDto::class.java)

    suspend fun qMarketListings(q:String=""):List<QMarketListingDto>{
        val url="$base/v28/market/listings"+if(q.isBlank())"" else "?q=${URLEncoder.encode(q,"UTF-8")}"
        val t=req(b(url).get().build())
        return gson.fromJson(t,object:TypeToken<List<QMarketListingDto>>(){}.type)
    }

    suspend fun qMyListings():List<QMarketListingDto>{
        val t=req(b("$base/v28/market/my-listings").get().build())
        return gson.fromJson(t,object:TypeToken<List<QMarketListingDto>>(){}.type)
    }

    suspend fun qUpdateListing(x:QMarketListingDto,title:String,description:String,priceQ:Double,inventory:Int,active:Boolean):QMarketListingDto{
        val rb=gson.toJson(mapOf(
            "title" to title,"description" to description,"category" to x.category,"condition" to x.condition,
            "price_q" to priceQ,"inventory" to inventory,"active" to active
        )).toRequestBody(json)
        return gson.fromJson(req(b("$base/v28/market/listings/${x.id}").put(rb).build()),QMarketListingDto::class.java)
    }

    suspend fun qCreateListing(title:String,description:String,priceQ:Double,inventory:Int=1):QMarketListingDto{
        val rb=gson.toJson(mapOf(
            "title" to title,"description" to description,"category" to "OTHER","condition" to "SERVICE",
            "price_q" to priceQ,"inventory" to inventory
        )).toRequestBody(json)
        return gson.fromJson(req(b("$base/v28/market/listings").post(rb).build()),QMarketListingDto::class.java)
    }

    suspend fun qUploadListingMedia(listingId:Int,name:String,mime:String,bytes:ByteArray):QMarketMediaDto=withContext(Dispatchers.IO){
        val body=bytes.toRequestBody(mime.toMediaType())
        val multipart=MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("file",name,body).build()
        val request=b("$base/v28/market/listings/$listingId/media").post(multipart).build()
        mediaClient.newCall(request).execute().use{
            val text=it.body?.string().orEmpty()
            if(!it.isSuccessful) throw IOException(
                runCatching{gson.fromJson(text,Map::class.java)["detail"]?.toString()}.getOrNull()
                    ?: "HTTP ${it.code}"
            )
            gson.fromJson(text,QMarketMediaDto::class.java)
        }
    }

    suspend fun qDeleteListingMedia(listingId:Int,mediaId:Int){
        req(b("$base/v28/market/listings/$listingId/media/$mediaId").delete().build())
    }

    suspend fun qSetListingCover(listingId:Int,mediaId:Int):QMarketListingDto =
        gson.fromJson(req(b("$base/v28/market/listings/$listingId/media/$mediaId/cover").post("{}".toRequestBody(json)).build()),QMarketListingDto::class.java)

    suspend fun qBuyListing(id:Int):QMarketOrderDto{
        val rb=gson.toJson(mapOf("quantity" to 1)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v28/market/listings/$id/buy").post(rb).build()),QMarketOrderDto::class.java)
    }

    suspend fun qMarketOrders():List<QMarketOrderDto>{
        val t=req(b("$base/v28/market/orders").get().build())
        return gson.fromJson(t,object:TypeToken<List<QMarketOrderDto>>(){}.type)
    }

    suspend fun qMarketAction(id:Int,action:String):QMarketOrderDto =
        gson.fromJson(req(b("$base/v28/market/orders/$id/$action").post("{}".toRequestBody(json)).build()),QMarketOrderDto::class.java)

    suspend fun qMarketDispute(id:Int,note:String):QMarketOrderDto{
        val rb=gson.toJson(mapOf("note" to note)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v28/market/orders/$id/dispute").post(rb).build()),QMarketOrderDto::class.java)
    }

    // ---------- LEMMIQ V2.9 Q Predict ----------
    suspend fun predictHome(category:String="TRENDING"):PredictHomeDto =
        gson.fromJson(req(b("$base/v29/predict/home?category=${URLEncoder.encode(category,"UTF-8")}").get().build()),PredictHomeDto::class.java)

    suspend fun predictMarket(id:Int):PredictMarketDto =
        gson.fromJson(req(b("$base/v29/predict/markets/$id").get().build()),PredictMarketDto::class.java)

    suspend fun predictStake(id:Int,outcome:String,amountQ:Double):PredictStakeResponseDto{
        val rb=gson.toJson(mapOf("outcome" to outcome,"amount_q" to amountQ)).toRequestBody(json)
        return gson.fromJson(req(b("$base/v29/predict/markets/$id/stake").post(rb).build()),PredictStakeResponseDto::class.java)
    }

    suspend fun qFeatureCatalog():List<QFeatureTierRuleDto>{
        val t=req(b("$base/v2105/q-features/catalog").get().build())
        return gson.fromJson(t,object:TypeToken<List<QFeatureTierRuleDto>>(){}.type)
    }

    suspend fun predictWatch(id:Int){req(b("$base/v29/predict/markets/$id/watch").post("{}".toRequestBody(json)).build())}

    suspend fun predictComment(id:Int,text:String){
        val rb=gson.toJson(mapOf("text" to text)).toRequestBody(json)
        req(b("$base/v29/predict/markets/$id/comments").post(rb).build())
    }

    suspend fun predictMine():List<PredictMyDto>{
        val t=req(b("$base/v29/predict/my").get().build())
        return gson.fromJson(t,object:TypeToken<List<PredictMyDto>>(){}.type)
    }

    suspend fun predictLeaderboard():List<PredictLeaderDto>{
        val t=req(b("$base/v29/predict/leaderboard").get().build())
        return gson.fromJson(t,object:TypeToken<List<PredictLeaderDto>>(){}.type)
    }

    // V21316: request a one-time 30-second ticket over authenticated HTTPS.
    suspend fun wsTicketV21316():String {
        val reply=req(b("$base/v21316/ws-ticket").post("{}".toRequestBody(json)).build())
        return gson.fromJson(reply,com.google.gson.JsonObject::class.java)
            .get("ticket").asString
    }
    fun socket(listener:WebSocketListener,ticket:String):WebSocket{
        val u="$base/ws".replace("http://","ws://").replace("https://","wss://")
        return client.newWebSocket(Request.Builder().url(u)
            .header("Sec-WebSocket-Protocol",V21316Reliability.websocketProtocols(ticket))
            .build(),listener)
    }
    suspend fun groupThumbnailV21318(id:Int):ByteArray=withContext(Dispatchers.IO){
        mediaClient.newCall(b("$base/v24/group-media/$id/thumb").get().build()).execute().use{r->
            if(!r.isSuccessful)throw IOException("Thumbnail HTTP ${r.code}")
            val body=r.body?:throw IOException("Empty thumbnail")
            if(body.contentLength()>512_000)throw IOException("Thumbnail too large")
            body.bytes().also{if(it.size>512_000)throw IOException("Thumbnail too large")}
        }
    }
    suspend fun mediaThumbnailBytesV21316(id:Int):ByteArray=withContext(Dispatchers.IO){
        mediaClient.newCall(b("$base/v21316/media/thumb/$id").get().build()).execute().use{r->
            if(!r.isSuccessful)throw IOException("Thumbnail HTTP ${r.code}")
            val body=r.body?:throw IOException("Empty thumbnail")
            if(body.contentLength()>512_000)throw IOException("Thumbnail too large")
            val bytes=body.bytes()
            if(bytes.size>512_000)throw IOException("Thumbnail too large")
            bytes
        }
    }
}
// V21318_MEDIA_INSTALLED

 data class BusinessCustomer308(val chat_id:Int=0,val display_name:String="",val username:String="",val mode:String="OFF",val enabled:Boolean=false,val customer_label:String="")

data class BusinessDecision309(val message_id:Int=0,val status:String="",val reason:String="",val confidence:Int=0,val updated_at:String="")
data class BusinessDiagnostics309(val items:List<BusinessDecision309> = emptyList())

data class ActionPrefs310(val economy:Boolean=true,val results:Boolean=true,val creators:Boolean=false,val markets:Boolean=false,val acknowledgement:Boolean=true)
data class ActionItem310(val id:String="",val kind:String="",val category:String="",val title:String="",val body:String="",val status:String="",val action_id:Int?=null,val chat_id:Int?=null,val draft:String?=null,val reason:String?=null,val acknowledged:Boolean=false,val created_at:String="",val market_id:Int?=null,val wallet_mode:String?=null)
data class ActionFeed310(val items:List<ActionItem310> = emptyList())
