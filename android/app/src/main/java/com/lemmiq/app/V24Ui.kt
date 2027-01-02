// V2138_COMBINED
package com.lemmiq.app

import androidx.compose.foundation.Image

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.provider.OpenableColumns
import android.graphics.BitmapFactory
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.core.content.ContextCompat
import coil.compose.AsyncImage
import coil.request.ImageRequest
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

private val V24Purple=Color(0xFF6C4DFF)
private val V24Soft=Color(0xFFF0ECFF)
private val V24Bg=Color(0xFFF3F2F8)
private val V24Muted=Color(0xFF7E8095)
private val V24Ink=Color(0xFF17182A)

private fun v24AvatarUrl(user:UserDto):String?{
    val raw=user.avatar_url?.let{if(it.startsWith("http"))it else "${BuildConfig.API_BASE_URL.trimEnd('/')}$it"}?:return null
    if("v=" in raw)return raw
    val version=user.avatar?.hashCode()?.toUInt()?.toString(16)?:return raw
    return raw + (if('?' in raw)"&" else "?") + "v=" + version
}

@Composable
fun V24Avatar(user:UserDto,size:Int=50){
    val ctx=LocalContext.current
    val url=v24AvatarUrl(user)
    var loadFailed by remember(url){mutableStateOf(false)}
    Box(Modifier.size(size.dp).clip(CircleShape).background(V24Soft),contentAlignment=Alignment.Center){
        if(url!=null && !loadFailed)AsyncImage(
            model=ImageRequest.Builder(ctx).data(url).memoryCacheKey(url).diskCacheKey(url).crossfade(true).build(),
            contentDescription=user.display_name,modifier=Modifier.fillMaxSize(),contentScale=ContentScale.Crop,
            onError={loadFailed=true}
        )
        if(url==null||loadFailed)Text(user.display_name.firstOrNull()?.uppercase()?:"?",color=V24Purple,fontWeight=FontWeight.Bold,fontSize=(size*.36).sp)
    }
}

@Composable
fun V24GroupAvatar(g:GroupDto,size:Int=50){
    val ctx=LocalContext.current
    val token=SessionStore(ctx).token.orEmpty()
    val url=g.photo_url?.takeIf{it.startsWith("/v24/groups/")}?.let{"${BuildConfig.API_BASE_URL.trimEnd('/')}$it"}
    var failed by remember(url,token){mutableStateOf(false)}
    var full by remember{mutableStateOf(false)}
    val request=url?.let{ImageRequest.Builder(ctx).data(it).addHeader("Authorization","Bearer $token")
        .diskCachePolicy(coil.request.CachePolicy.DISABLED).crossfade(true).build()}
    Box(Modifier.size(size.dp).clip(CircleShape).background(V24Purple).then(if(size==40)Modifier.clickable{if(request!=null&&!failed)full=true} else Modifier),contentAlignment=Alignment.Center){
        Text(g.name.firstOrNull()?.uppercase()?:"G",color=Color.White,fontWeight=FontWeight.Bold,fontSize=(size*.36).sp)
        if(request!=null&&!failed)AsyncImage(model=request,contentDescription=g.name,modifier=Modifier.fillMaxSize(),contentScale=androidx.compose.ui.layout.ContentScale.Crop,onError={failed=true})
    }
    if(full&&request!=null)Dialog(onDismissRequest={full=false}){Column{
        AsyncImage(model=request,contentDescription=g.name,modifier=Modifier.fillMaxWidth().heightIn(min=200.dp,max=500.dp),contentScale=androidx.compose.ui.layout.ContentScale.Fit)
        TextButton({full=false}){Text("Close")}
    }}
}

@Composable
fun V24Inbox(vm:LemmiqViewModel,onNewGroup:()->Unit,onAskQ:(String)->Unit,onQThread:()->Unit,onUpdates317:()->Unit){
    LaunchedEffect(Unit){vm.refreshChats()}
    var search by remember{mutableStateOf("")}
    var mode by remember{mutableStateOf("ALL")}
    var joinGroup602 by remember{mutableStateOf(false)}
    val unreadTotal=vm.chats.sumOf{it.unread}+vm.groups.sumOf{it.unread}+vm.qThread.unread_count
    val conversations=remember(vm.chats,vm.groups,search,mode){
        buildList<Pair<String,Any>>{
            vm.chats.forEach{add("chat" to it)}
            vm.groups.forEach{add("group" to it)}
        }.filter{(kind,data)->
            val hay=when(data){
                is ChatDto->"${data.other_user.display_name} ${data.other_user.username} ${data.last_message.orEmpty()} ${data.draft_text}"
                is GroupDto->"${data.name} ${data.last_message.orEmpty()}"
                else->""
            }.lowercase()
            val unread=when(data){is ChatDto->data.unread;is GroupDto->data.unread;else->0}
            hay.contains(search.lowercase()) && when(mode){"UNREAD"->unread>0;"GROUPS"->kind=="group";else->true}
        }.sortedByDescending{(_,data)->when(data){is ChatDto->data.updated_at.orEmpty();is GroupDto->data.updated_at.orEmpty();else->""}}
    }
    Column(Modifier.fillMaxSize()){
        Column(Modifier.padding(horizontal=14.dp,vertical=8.dp),verticalArrangement=Arrangement.spacedBy(7.dp)){
            Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(6.dp)){
                Text("Chats",fontSize=22.sp,fontWeight=FontWeight.Black,color=V640Colors.Ink)
                Text(if(vm.socketStatus=="online")"●" else "○",color=if(vm.socketStatus=="online")V640Colors.Green else V640Colors.Muted,fontSize=10.sp)
                Spacer(Modifier.weight(1f))
                FilledTonalIconButton(onClick={joinGroup602=true},modifier=Modifier.size(34.dp)){Text("🔗",fontSize=13.sp)}
                FilledTonalIconButton(onClick=onNewGroup,modifier=Modifier.size(34.dp)){Text("👥",fontSize=13.sp)}
            }
            val ctx611=LocalContext.current
            V640SlidingSegmentedTabs(
                items=listOf("Personal","Meetings","Creators","Updates"),
                selectedIndex=0,
                onSelect={idx->
                    when(idx){
                        1->Meeting610Activity.open(ctx611)
                        2->LemmiqLaunchRouterV2103.route.value=LemmiqLaunchRouteV2103("creator_inbox")
                        3->onUpdates317()
                    }
                }
            )
            OutlinedTextField(
                value=search,
                onValueChange={search=it},
                modifier=Modifier.fillMaxWidth(),
                singleLine=true,
                placeholder={Text("Search or ask Q",fontSize=13.sp)},
                shape=RoundedCornerShape(999.dp),
                trailingIcon={
                    Surface(
                        color=V640Colors.VioletSoft,
                        shape=CircleShape,
                        modifier=Modifier.padding(end=6.dp).size(30.dp).clickable{onAskQ(search.trim())}
                    ){
                        Box(contentAlignment=Alignment.Center){
                            Text("Q",fontWeight=FontWeight.Black,fontSize=12.sp,color=V640Colors.Violet)
                        }
                    }
                }
            )
            Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(6.dp),verticalAlignment=Alignment.CenterVertically){
                listOf("ALL" to "All","UNREAD" to (if(unreadTotal>0)"Unread ($unreadTotal)" else "Unread"),"GROUPS" to "Groups").forEach{(value,label)->
                    val on=mode==value
                    Surface(
                        color=if(on)V640Colors.Obsidian else V640Colors.SurfaceSoft,
                        shape=RoundedCornerShape(999.dp),
                        modifier=Modifier.clickable{mode=value}
                    ){
                        Text(
                            label,
                            color=if(on)Color.White else V640Colors.Muted,
                            fontSize=11.5.sp,
                            fontWeight=FontWeight.Bold,
                            modifier=Modifier.padding(horizontal=12.dp,vertical=6.dp)
                        )
                    }
                }
            }
        }
        val qPreview=vm.qThread.items.firstOrNull()
        val qMatches=(mode!="GROUPS") && (mode!="UNREAD" || vm.qThread.unread_count>0) &&
            (search.isBlank() || "q lemmiq assistant ${qPreview?.title.orEmpty()} ${qPreview?.body.orEmpty()}".contains(search.lowercase()))
        if(conversations.isEmpty()&&!qMatches){
            Box(Modifier.fillMaxSize(),contentAlignment=Alignment.Center){Text("No matching conversations.",color=V24Muted)}
        }else LazyColumn(Modifier.fillMaxSize()){
            if(qMatches)item(key="q_thread"){
                Row(Modifier.fillMaxWidth().clickable{onQThread()}.padding(horizontal=18.dp,vertical=11.dp),verticalAlignment=Alignment.CenterVertically){
                    Box(Modifier.size(50.dp).clip(CircleShape).background(V24Purple),contentAlignment=Alignment.Center){Text("Q",color=Color.White,fontSize=22.sp,fontWeight=FontWeight.Black)}
                    Spacer(Modifier.width(11.dp))
                    Column(Modifier.weight(1f)){
                        Text("Q · LEMMIQ Assistant",fontWeight=FontWeight.Bold)
                        Text(qPreview?.body?:"Q requests, results and coordination updates",color=V24Muted,fontSize=12.sp,maxLines=1,overflow=TextOverflow.Ellipsis)
                    }
                    Column(horizontalAlignment=Alignment.End,verticalArrangement=Arrangement.spacedBy(4.dp)){
                        qPreview?.created_at?.takeIf{it.isNotBlank()}?.let{Text(v24InboxStamp(it),fontSize=10.sp,color=if(vm.qThread.unread_count>0)V24Purple else V24Muted)}
                        if(vm.qThread.unread_count>0)Badge{Text("${vm.qThread.unread_count}")}
                    }
                }
            }
            items(conversations,key={it.first+when(val x=it.second){is ChatDto->x.id;is GroupDto->x.id;else->0}}){(kind,data)->
                if(kind=="chat"){
                    val c=data as ChatDto
                    Row(Modifier.fillMaxWidth().clickable{vm.open(c)}.padding(horizontal=18.dp,vertical=11.dp),verticalAlignment=Alignment.CenterVertically){
                        V24Avatar(c.other_user);Spacer(Modifier.width(11.dp))
                        Column(Modifier.weight(1f)){
                            Text("${if(c.pinned)"📌 " else ""}${if(c.favourite)"⭐ " else ""}${c.other_user.display_name}",fontWeight=FontWeight.Bold)
                            Text(if(c.draft_text.isNotBlank())"Draft: ${c.draft_text}" else if(c.last_message?.startsWith("[[QCREATORS_PPV:")==true)"🔒 PPV media offer" else c.last_message?:"Start chatting",color=V24Muted,fontSize=12.sp,maxLines=1,overflow=TextOverflow.Ellipsis)
                        }
                        Column(horizontalAlignment=Alignment.End,verticalArrangement=Arrangement.spacedBy(4.dp)){
                            if(!c.updated_at.isNullOrBlank())Text(v24InboxStamp(c.updated_at),fontSize=10.sp,color=if(c.unread>0)V24Purple else V24Muted)
                            Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(4.dp)){
                                if(!c.muted_until.isNullOrBlank())Text("🔕",fontSize=10.sp)
                                if(c.unread>0)Badge{Text("${c.unread}")}
                            }
                        }
                    }
                }else{
                    val g=data as GroupDto
                    Row(Modifier.fillMaxWidth().clickable{vm.openGroup(g)}.padding(horizontal=18.dp,vertical=11.dp),verticalAlignment=Alignment.CenterVertically){
                        V24GroupAvatar(g,50)
                        Spacer(Modifier.width(11.dp))
                        Column(Modifier.weight(1f)){Text((if(g.favourite)"★ " else "")+(if(g.muted)"🔕 " else "")+g.name,fontWeight=FontWeight.Bold);Text("${g.member_count} members · ${g.last_message?:"New group"}",color=V24Muted,fontSize=12.sp,maxLines=1)}
                        Column(horizontalAlignment=Alignment.End,verticalArrangement=Arrangement.spacedBy(4.dp)){
                            if(!g.updated_at.isNullOrBlank())Text(v24InboxStamp(g.updated_at),fontSize=10.sp,color=if(g.unread>0)V24Purple else V24Muted)
                            if(g.unread>0)Badge{Text("${g.unread}")}
                        }
                    }
                }
            }
        }
        if(joinGroup602)V602JoinGroupDialog(vm){joinGroup602=false}
    }
}

@Composable
fun V2106QThread(vm:LemmiqViewModel,onAsk:(String)->Unit={},onBack:()->Unit){
    var qDraft300 by remember{mutableStateOf("")}
    LaunchedEffect(Unit){vm.refreshQThread(markRead=true)}
    Scaffold(
        containerColor=V24Bg,
        topBar={Surface(Modifier.fillMaxWidth().statusBarsPadding(),shadowElevation=1.dp){
            Row(Modifier.fillMaxWidth().padding(8.dp),verticalAlignment=Alignment.CenterVertically){
                Text("‹",fontSize=34.sp,modifier=Modifier.clickable{onBack()}.padding(8.dp))
                Box(Modifier.size(44.dp).clip(CircleShape).background(V24Purple),contentAlignment=Alignment.Center){Text("Q",color=Color.White,fontWeight=FontWeight.Black,fontSize=20.sp)}
                Spacer(Modifier.width(10.dp));Column{Text("Q · LEMMIQ Assistant",fontWeight=FontWeight.Bold);Text("Requests, results and Q-to-Q updates",fontSize=10.sp,color=V24Muted)}
            }
        }}
        ,bottomBar={Row(Modifier.fillMaxWidth().navigationBarsPadding().imePadding().padding(8.dp),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(6.dp)){
            OutlinedTextField(qDraft300,{qDraft300=it.take(1600)},Modifier.weight(1f),singleLine=true,placeholder={Text("Ask Q about your chats")})
            Button({val q=qDraft300.trim();if(q.isNotBlank()){qDraft300="";onAsk(q)}},enabled=qDraft300.isNotBlank()){Text("Send")}
        }}
    ){pad->
        LazyColumn(Modifier.fillMaxSize().padding(pad),contentPadding=PaddingValues(14.dp,12.dp,14.dp,100.dp),verticalArrangement=Arrangement.spacedBy(10.dp)){
            item(key="q_assistant_actions_317"){V21317QAssistantControls(vm)}
            if(vm.qThread.items.isEmpty()) item{Text("No Q updates yet. I'll help you catch up when there's something useful.",color=V24Muted,fontSize=12.sp)}
            items(vm.qThread.items,key={it.id}){item->V2106QThreadCard(vm,item)}
        }
    }
}

@Composable
private fun V2106QThreadCard(vm:LemmiqViewModel,item:QThreadItemDto){
    var reply by remember(item.id){mutableStateOf("")}
    val waiting=item.status.equals("PENDING",true)
    val statusLabel=when{
        item.kind=="ASSISTANT"->"Catch-up"
        item.can_respond->"Needs your response"
        item.mine&&waiting->"Waiting for ${item.other_user?.display_name?:"contact"}"
        item.status.equals("RESPONDED",true)->if(item.mine)"Response received" else "You responded"
        item.status.equals("CLOSED",true)->"Closed"
        else->item.status.lowercase().replaceFirstChar{it.uppercase()}
    }
    Card(shape=RoundedCornerShape(20.dp),colors=CardDefaults.cardColors(containerColor=if(item.can_respond)V24Soft else Color.White)){
        Column(Modifier.padding(15.dp),verticalArrangement=Arrangement.spacedBy(7.dp)){
            Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically){
                Text(if(item.kind=="ASSISTANT")"Q · Assistant" else "Q ↔ Q",fontWeight=FontWeight.Black,color=V24Purple,fontSize=11.sp);Spacer(Modifier.weight(1f));Text(statusLabel,fontSize=9.sp,color=if(item.can_respond)Color(0xFFB7791F) else V24Muted)
            }
            Text(item.title,fontWeight=FontWeight.Bold,fontSize=16.sp)
            Text(item.body,fontSize=12.sp,color=V24Ink)
            if(item.can_respond){
                val options=if(item.options.isEmpty())listOf("Available","Not available") else item.options.take(4)
                LazyRow(horizontalArrangement=Arrangement.spacedBy(6.dp)){
                    items(options){choice->
                        OutlinedButton(onClick={item.request_id?.let{vm.respondQCoordination(it,choice)}}){Text(choice,fontSize=10.sp)}
                    }
                }
                OutlinedTextField(reply,{reply=it},modifier=Modifier.fillMaxWidth(),placeholder={Text("Reply to Q…")},singleLine=true)
                Button(onClick={val id=item.request_id;if(id!=null&&reply.isNotBlank()){vm.respondQCoordination(id,reply.trim());reply=""}},enabled=reply.isNotBlank(),modifier=Modifier.fillMaxWidth()){Text("Send response to Q")}
            }
            if(item.can_cancel)TextButton(onClick={vm.cancelQCoordination(item.request_key)}){Text("Cancel request")}
            if(item.created_at.isNotBlank())Text("${v24FriendlyDay(item.created_at)} · ${v24Time(item.created_at)}",fontSize=9.sp,color=V24Muted)
        }
    }
}

@Composable
fun V24NewGroupDialog(vm:LemmiqViewModel,dismiss:()->Unit){
    var name by remember{mutableStateOf("")}
    var q by remember{mutableStateOf("")}
    val selected=remember{mutableStateListOf<UserDto>()}
    AlertDialog(onDismissRequest=dismiss,title={Text("👥 New group")},
        text={Column{
            OutlinedTextField(name,{name=it},Modifier.fillMaxWidth(),label={Text("Group name")},singleLine=true)
            OutlinedTextField(q,{q=it;vm.search(it)},Modifier.fillMaxWidth().padding(top=8.dp),label={Text("Search usernames")},singleLine=true)
            if(selected.isNotEmpty())Text("Selected: "+selected.joinToString{"@${it.username}"},fontSize=10.sp,color=V24Muted,modifier=Modifier.padding(top=6.dp))
            LazyColumn(Modifier.heightIn(max=280.dp)){
                items(vm.users,key={it.id}){u->
                    val checked=selected.any{it.id==u.id}
                    Row(Modifier.fillMaxWidth().clickable{if(checked)selected.removeAll{it.id==u.id}else selected.add(u)}.padding(vertical=7.dp),verticalAlignment=Alignment.CenterVertically){
                        Checkbox(checked,{if(it)selected.add(u)else selected.removeAll{x->x.id==u.id}})
                        V24Avatar(u,38);Spacer(Modifier.width(8.dp));Column{Text(u.display_name,fontWeight=FontWeight.Bold);Text("@${u.username}",fontSize=10.sp,color=V24Muted)}
                    }
                }
            }
        }},
        confirmButton={Button({vm.createGroup(name,selected.map{it.id}){g->dismiss();vm.openGroup(g)}},enabled=name.isNotBlank()&&selected.isNotEmpty()){Text("Create")}},
        dismissButton={TextButton(dismiss){Text("Cancel")}})
}

@Composable
fun V24GroupChat(vm:LemmiqViewModel){
    val g=vm.activeGroup?:return
    val list306=remember(g.id){LazyListState()}
    val scope306=rememberCoroutineScope()
    val newest306=vm.groupMessages.lastOrNull()?.id
    LaunchedEffect(g.id,newest306){if(newest306!=null&&list306.firstVisibleItemIndex<=1)list306.scrollToItem(0)}
    val oldest306=list306.layoutInfo.visibleItemsInfo.maxOfOrNull{it.index}?:-1
    LaunchedEffect(g.id,oldest306,vm.groupMessages.size){if(vm.groupMessages.isNotEmpty()&&oldest306>=vm.groupMessages.size-3&&vm.canLoadOlderGroup306)vm.loadOlderGroup306()}
    val ctx=LocalContext.current
    var draft by remember{mutableStateOf("")}
    var settings by remember{mutableStateOf(false)}
    var askQ by remember{mutableStateOf(false)}
    var question by remember{mutableStateOf("")}
    var meta602 by remember(g.id){mutableStateOf<GroupMeta602Dto?>(null)}
    var replyTo602 by remember(g.id){mutableStateOf<GroupMessageDto?>(null)}
    var showPoll602 by remember{mutableStateOf(false)}
    var showSearch602 by remember{mutableStateOf(false)}
    fun reloadMeta602(){scope306.launch{runCatching{V602GroupApi.fetchMeta(ctx,g.id)}.onSuccess{meta602=it}}}
    LaunchedEffect(g.id,vm.groupMessages.size){reloadMeta602()}
    val recorder=remember{LemmiqVoiceRecorder(ctx)}
    var recording by remember{mutableStateOf(false)}
    val mic=rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()){ok->
        if(ok)runCatching{recorder.start()}.onSuccess{recording=true}.onFailure{vm.error=it.message}
    }
    val filePicker=rememberLauncherForActivityResult(ActivityResultContracts.GetContent()){uri->if(uri!=null)vm.uploadGroupUri(uri)}
    var pendingGroupCamUri by remember{mutableStateOf<android.net.Uri?>(null)}
    val groupTakePic=rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()){ok->
        val u=pendingGroupCamUri; pendingGroupCamUri=null
        if(ok && u!=null) vm.uploadGroupUri(u)
    }
    val groupCamPerm=rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()){ok->
        if(ok){runCatching{val u=createCameraPhotoUri317(ctx); pendingGroupCamUri=u; groupTakePic.launch(u)}.onFailure{vm.error="Unable to open camera"}}
        else vm.error="Camera permission is required to take a photo."
    }
    val openGroupCam317:()->Unit={
        if(ContextCompat.checkSelfPermission(ctx,Manifest.permission.CAMERA)==PackageManager.PERMISSION_GRANTED){
            runCatching{val u=createCameraPhotoUri317(ctx); pendingGroupCamUri=u; groupTakePic.launch(u)}.onFailure{vm.error="Unable to open camera"}
        }else groupCamPerm.launch(Manifest.permission.CAMERA)
    }

    Scaffold(containerColor=V24Bg,
        topBar={Surface(Modifier.fillMaxWidth().statusBarsPadding(),shadowElevation=1.dp){
            Row(Modifier.fillMaxWidth().padding(8.dp),verticalAlignment=Alignment.CenterVertically){
                Text("‹",fontSize=34.sp,modifier=Modifier.clickable{vm.close()}.padding(8.dp))
                V24GroupAvatar(g,44)
                Spacer(Modifier.width(10.dp));Column(Modifier.weight(1f).clickable{settings=true}){
                    Text(meta602?.name?.ifBlank{g.name}?:g.name,fontWeight=FontWeight.Bold,maxLines=1,overflow=TextOverflow.Ellipsis)
                    val modeTag=if(meta602?.admins_only_send==true)" · 📣 Admins" else ""
                    Text("${meta602?.member_count?:g.member_count} members · Q ${g.ai_mode}$modeTag",fontSize=10.sp,color=V24Muted,maxLines=1,overflow=TextOverflow.Ellipsis)
                }
                Text("🔎",fontSize=18.sp,modifier=Modifier.clickable{showSearch602=true}.padding(6.dp))
                if(meta602?.can_send!=false)Text("📊",fontSize=18.sp,modifier=Modifier.clickable{showPoll602=true}.padding(6.dp))
                Text("Q",color=V24Purple,fontWeight=FontWeight.Black,fontSize=19.sp,modifier=Modifier.clickable{askQ=true}.padding(6.dp))
                Text("⋮",fontSize=23.sp,modifier=Modifier.clickable{settings=true}.padding(6.dp))
            }
        }},
        bottomBar={Column(Modifier.background(Color.White).navigationBarsPadding().imePadding()){
            if(meta602?.can_send==false){
                Surface(color=V24Soft,modifier=Modifier.fillMaxWidth()){
                    Text("📣 Only group admins can send messages",modifier=Modifier.padding(14.dp),fontSize=13.sp,fontWeight=FontWeight.SemiBold,color=V24Purple)
                }
            }else{
            if(g.ai_mode=="ASSIST")Row(Modifier.fillMaxWidth().padding(horizontal=10.dp,vertical=2.dp)){
                FilledTonalButton({vm.suggestGroup()},enabled=!vm.groupBusy){Text(if(vm.groupBusy)"Please wait…" else "✨ Suggest reply",fontSize=12.sp)}
            }
            vm.groupSuggestion?.let{s->Card(Modifier.fillMaxWidth().padding(8.dp),colors=CardDefaults.cardColors(containerColor=V24Soft)){Column(Modifier.padding(10.dp)){
                Text("Q suggested reply",fontWeight=FontWeight.Bold,color=V24Purple);Text(s)
                Row{TextButton({vm.groupSuggestion=null}){Text("Discard")};Spacer(Modifier.weight(1f));TextButton({draft=s;vm.groupSuggestion=null}){Text("Edit")};Button({shieldSend(ctx,s){vm.sendGroup(s);vm.groupSuggestion=null}}){Text("Send")}}
            }}}
            replyTo602?.let{rep->
                Surface(color=V24Soft,modifier=Modifier.fillMaxWidth()){
                    Row(Modifier.fillMaxWidth().padding(horizontal=12.dp,vertical=6.dp),verticalAlignment=Alignment.CenterVertically){
                        Column(Modifier.weight(1f)){
                            Text("Replying to ${rep.sender?.display_name?:"Member"}",fontSize=10.sp,fontWeight=FontWeight.Bold,color=V24Purple)
                            Text(rep.text,fontSize=11.sp,maxLines=1,overflow=TextOverflow.Ellipsis,color=V24Muted)
                        }
                        Text("✕",modifier=Modifier.clickable{replyTo602=null}.padding(6.dp),color=V24Muted)
                    }
                }
            }
            Row(Modifier.fillMaxWidth().padding(8.dp),verticalAlignment=Alignment.CenterVertically){
                Text("+",fontSize=28.sp,color=V24Purple,modifier=Modifier.clickable{filePicker.launch("*/*")}.padding(5.dp))
                Surface(Modifier.size(42.dp).clickable{
                    if(recording){recorder.stop()?.let{vm.sendGroupVoiceFile(it.first,it.second)};recording=false}
                    else if(ContextCompat.checkSelfPermission(ctx,Manifest.permission.RECORD_AUDIO)==PackageManager.PERMISSION_GRANTED)runCatching{recorder.start()}.onSuccess{recording=true}
                    else mic.launch(Manifest.permission.RECORD_AUDIO)
                },shape=CircleShape,color=if(recording)Color(0xFFFFE7EA) else V24Soft){Box(contentAlignment=Alignment.Center){Text(if(recording)"■" else "🎙")}}
                Spacer(Modifier.width(7.dp))
                OutlinedTextField(draft,{draft=it},Modifier.weight(1f),singleLine=false,minLines=1,maxLines=6,placeholder={Text("Message group")},trailingIcon={Text("📷",fontSize=18.sp,modifier=Modifier.clickable{openGroupCam317()}.padding(horizontal=8.dp,vertical=6.dp))})
                Spacer(Modifier.width(6.dp));Button({if(draft.isNotBlank()){
                    val pending=draft;val repId=replyTo602?.id
                    shieldSend(ctx,pending){
                        if(repId!=null){
                            draft="";replyTo602=null
                            scope306.launch{
                                runCatching{V602GroupApi.sendReply(ctx,g.id,pending,repId)}
                                    .onSuccess{vm.openGroup(g);reloadMeta602()}
                                    .onFailure{vm.error=it.message}
                            }
                        }else{vm.sendGroup(pending);draft=""}
                    }
                }}){Text("➤")}
            }
            }
        }}
    ){p->
        Column(Modifier.fillMaxSize().padding(p)){
            meta602?.pinned?.let{pin->
                V602PinnedBanner(pin,g.role=="ADMIN"){
                    scope306.launch{runCatching{V602GroupApi.pinMessage(ctx,g.id,null)}.onSuccess{meta602=it}}
                }
            }
            Row(Modifier.fillMaxWidth().padding(10.dp),verticalAlignment=Alignment.CenterVertically){
                /* V303: ASSIST action is next to the composer. */
                FilledTonalButton({vm.summarizeGroup()}){Text("🧠 Catch me up")}
            }
            if(vm.groupBusy)LinearProgressIndicator(Modifier.fillMaxWidth())
            if(list306.firstVisibleItemIndex>2)TextButton({scope306.launch{list306.scrollToItem(0)}}){Text("↓ Latest messages")}
            LazyColumn(Modifier.fillMaxSize(),state=list306,reverseLayout=true,contentPadding=PaddingValues(horizontal=12.dp,vertical=10.dp),verticalArrangement=Arrangement.spacedBy(3.dp)){
                itemsIndexed(vm.groupMessages.asReversed(),key={_,m->m.id}){reverseIndex,m->
                    val index=vm.groupMessages.lastIndex-reverseIndex
                    val day=v24FriendlyDay(m.created_at)
                    val prev=vm.groupMessages.getOrNull(index-1)?.let{v24FriendlyDay(it.created_at)}
                    val midKey=m.id.toString()
                    Column{
                        if(day!=prev)V24DateSeparator(day)
                        V24GroupBubble(
                            m=m,vm=vm,
                            isAdmin=g.role=="ADMIN",
                            reply602=meta602?.replies?.get(midKey),
                            reactions602=meta602?.reactions?.get(midKey)?:emptyList(),
                            poll602=meta602?.polls?.get(midKey),
                            onReply602={replyTo602=m},
                            onReact602={emoji->scope306.launch{runCatching{V602GroupApi.reactMessage(ctx,g.id,m.id,emoji)}.onSuccess{reloadMeta602()}}},
                            onPin602={scope306.launch{runCatching{V602GroupApi.pinMessage(ctx,g.id,m.id)}.onSuccess{meta602=it;android.widget.Toast.makeText(ctx,"Pinned to top",android.widget.Toast.LENGTH_SHORT).show()}}},
                            onVotePoll602={pid,idx->scope306.launch{runCatching{V602GroupApi.votePoll(ctx,g.id,pid,idx)}.onSuccess{reloadMeta602()}}},
                            onClosePoll602={pid->scope306.launch{runCatching{V602GroupApi.closePoll(ctx,g.id,pid)}.onSuccess{reloadMeta602()}}}
                        )
                    }
                }
                if(vm.canLoadOlderGroup306)item(key="group306_history"){TextButton({vm.loadOlderGroup306()},enabled=!vm.loadingOlderGroup306){Text(if(vm.loadingOlderGroup306)"Loading…" else "Load earlier messages")}}
            }
        }
    }

    vm.groupSummary?.let{s->AlertDialog(onDismissRequest={vm.groupSummary=null},title={Text("🧠 Catch me up")},
        text={LazyColumn{item{Text(s.summary)};if(s.decisions.isNotEmpty()){item{Text("Decisions",fontWeight=FontWeight.Bold)};items(s.decisions){Text("• $it")}};if(s.actions.isNotEmpty()){item{Text("Follow-ups",fontWeight=FontWeight.Bold)};items(s.actions){Text("• $it")}}}},
        confirmButton={TextButton({vm.groupSummary=null}){Text("Close")}})}
    if(askQ)AlertDialog(onDismissRequest={askQ=false},title={Text("Q · Group")},
        text={Column{OutlinedTextField(question,{question=it},Modifier.fillMaxWidth(),label={Text("Ask about this group")});vm.groupAnswer?.let{Text(it.answer,modifier=Modifier.padding(top=10.dp))}}},
        confirmButton={Button({vm.askGroup(question)}){Text("Ask")}},dismissButton={TextButton({askQ=false;vm.groupAnswer=null}){Text("Close")}})
    if(showPoll602)V602CreatePollDialog(g.id,onCreated={vm.openGroup(g);reloadMeta602()},onDismiss={showPoll602=false})
    if(showSearch602)V602GroupSearchDialog(g.id,meta602?.name?.ifBlank{g.name}?:g.name,onDismiss={showSearch602=false})
    if(settings)V24GroupSettings(vm,meta602,{meta602=it}){settings=false}
}

@Composable
private fun V24GroupBubble(
    m:GroupMessageDto,
    vm:LemmiqViewModel,
    isAdmin:Boolean=false,
    reply602:GroupReply602Dto?=null,
    reactions602:List<GroupReaction602Dto> = emptyList(),
    poll602:GroupPoll602Dto?=null,
    onReply602:()->Unit={},
    onReact602:(String)->Unit={},
    onPin602:()->Unit={},
    onVotePoll602:(Int,Int)->Unit={_,_->},
    onClosePoll602:(Int)->Unit={},
){
    val mine=m.sender_id==vm.store.userId
    val ctx=LocalContext.current
    val a=m.attachment
    val isPhoto=isLemmiqImageAttachmentV2102(a)&&vm.activeGroup?.media_visible!=false
    val mediaId=a?.media_id
    var bitmap by remember(mediaId){mutableStateOf<android.graphics.Bitmap?>(null)}
    var mediaError by remember(m.id){mutableStateOf<String?>(null)}
    var editPhotoV2122 by remember(m.id){mutableStateOf(false)}
    var photoOpen by remember(m.id){mutableStateOf(false)}
    var forwarding by remember(m.id){mutableStateOf(false)}
    val scope=rememberCoroutineScope()
    val visionAction:()->Unit={if(!vm.visionBusy)scope.launch{try{vm.scanVisionBytes(vm.groupMediaBytes(m.id),"Analyse this group photo and give me useful details.")}catch(e:kotlinx.coroutines.CancellationException){throw e}catch(_:Exception){mediaError="Unable to load photo"}}}

    LaunchedEffect(mediaId,isPhoto){
        if(mediaId!=null && isPhoto){
            try{
                val bytes=withContext(Dispatchers.IO){vm.groupThumbnailV21318(m.id)}
                val bounds=BitmapFactory.Options().apply{inJustDecodeBounds=true}
                BitmapFactory.decodeByteArray(bytes,0,bytes.size,bounds)
                var sample=1
                while(bounds.outWidth/sample>1600 || bounds.outHeight/sample>1600)sample*=2
                bitmap=BitmapFactory.decodeByteArray(bytes,0,bytes.size,BitmapFactory.Options().apply{inSampleSize=sample})
                if(bitmap==null)mediaError="Unable to decode this photo"
            }catch(e:Exception){mediaError=e.message?:"Unable to load this photo"}
        }
    }

    var showActions by remember(m.id){mutableStateOf(false)}
    val bubbleBg=if(isPhoto&&mine)Color(0xFFF1EEFF) else if(mine)Color(0xFFEAE5FF) else Color.White
    val bubbleBorder=if(mine)Color(0x286C4CFF) else Color(0xFFE7E5F0)
    val bubbleText=if(m.deleted_for_everyone)V24Muted else Color(0xFF141226)
    val bubbleMeta=if(mine&&!isPhoto)Color(0xFF5F5689) else V24Muted
    val bubbleShape=if(isPhoto)RoundedCornerShape(16.dp) else RoundedCornerShape(
        topStart=18.dp,topEnd=18.dp,
        bottomStart=if(mine)18.dp else 4.dp,
        bottomEnd=if(mine)4.dp else 18.dp
    )
    val inlineMeta=!isPhoto && a==null && poll602==null && reply602==null &&
        !m.forwarded && reactions602.isEmpty() && !m.deleted_for_everyone &&
        !m.text.contains('\n') && m.text.length<=24

    Column(Modifier.fillMaxWidth().padding(vertical=1.dp),horizontalAlignment=if(mine)Alignment.End else Alignment.Start){
        Surface(
            color=bubbleBg,
            shape=bubbleShape,
            border=androidx.compose.foundation.BorderStroke(0.75.dp,bubbleBorder),
            shadowElevation=if(mine)0.dp else 0.5.dp,
            modifier=if(isPhoto)Modifier else Modifier.clickable{showActions=true}
        ){
            Column(
                Modifier
                    .widthIn(min=if(isPhoto)180.dp else 56.dp,max=if(isPhoto)276.dp else 284.dp)
                    .padding(horizontal=if(isPhoto)4.dp else 11.dp,vertical=if(isPhoto)4.dp else 7.dp)
            ){
                if(!mine)Text(m.sender?.display_name?:"Member",fontSize=11.sp,color=V24Purple,fontWeight=FontWeight.Bold,modifier=Modifier.padding(start=if(isPhoto)6.dp else 0.dp,end=if(isPhoto)6.dp else 0.dp,top=if(isPhoto)3.dp else 0.dp,bottom=2.dp))
                reply602?.let{rep->
                    Surface(color=if(mine)Color.White.copy(alpha=.62f) else Color(0xFFF3F1FC),shape=RoundedCornerShape(9.dp),modifier=Modifier.padding(bottom=4.dp)){
                        Column(Modifier.padding(horizontal=8.dp,vertical=4.dp)){
                            Text(rep.sender_name,fontSize=10.sp,fontWeight=FontWeight.Bold,color=V24Purple)
                            Text(rep.text,fontSize=11.sp,maxLines=1,overflow=TextOverflow.Ellipsis,color=V24Muted)
                        }
                    }
                }
                if(m.forwarded&&!m.deleted_for_everyone)Text("↗ Forwarded",fontSize=10.sp,color=bubbleMeta,modifier=Modifier.padding(bottom=2.dp))
                when{
                    m.deleted_for_everyone -> Text("This message was deleted",color=V24Muted,fontSize=13.5.sp)
                    a?.kind=="VOICE" -> V24VoiceContent(a,m.id,true,vm,mine)
                    isPhoto -> {
                        bitmap?.let{bmp->
                            Box(Modifier.fillMaxWidth()){
                                Image(
                                    bmp.asImageBitmap(),
                                    contentDescription="Group photo",
                                    modifier=Modifier.fillMaxWidth().heightIn(min=150.dp,max=360.dp).clip(RoundedCornerShape(13.dp)).clickable{photoOpen=true},
                                    contentScale=ContentScale.Fit
                                )
                                Surface(
                                    color=Color.Black.copy(alpha=.36f),
                                    shape=CircleShape,
                                    modifier=Modifier.align(Alignment.TopEnd).padding(6.dp).clickable{showActions=true}
                                ){
                                    Text("⋯",color=Color.White,fontSize=16.sp,modifier=Modifier.padding(horizontal=8.dp,vertical=2.dp))
                                }
                                Box(Modifier.align(Alignment.BottomCenter).padding(5.dp)){V21318PhotoActions(visionAction,{editPhotoV2122=true},{forwarding=true})}
                            }
                        } ?: Surface(
                            color=V24Soft,
                            shape=RoundedCornerShape(13.dp),
                            modifier=Modifier.fillMaxWidth().height(180.dp)
                        ){
                            Box(contentAlignment=Alignment.Center){
                                if(mediaError==null)CircularProgressIndicator(modifier=Modifier.size(28.dp),strokeWidth=3.dp)
                                else Text("Unable to load this photo",fontSize=11.sp,color=V24Muted)
                            }
                        }
                    }
                    inlineMeta -> {
                        Row(verticalAlignment=Alignment.Bottom,horizontalArrangement=Arrangement.spacedBy(8.dp)){
                            V2138LinkedText(m.text,bubbleText,onTapNonLink={showActions=true})
                            Text(v24Time(m.created_at),fontSize=10.sp,color=bubbleMeta,modifier=Modifier.padding(bottom=1.dp))
                        }
                    }
                    else -> V2138LinkedText(m.text,bubbleText,onTapNonLink={showActions=true})
                }
                poll602?.let{p->V602PollCard(p,{idx->onVotePoll602(p.id,idx)},{onClosePoll602(p.id)})}
                if(reactions602.isNotEmpty()){
                    Row(Modifier.padding(top=4.dp,start=if(isPhoto)6.dp else 0.dp,end=if(isPhoto)6.dp else 0.dp),horizontalArrangement=Arrangement.spacedBy(4.dp)){
                        reactions602.forEach{rx->
                            Surface(
                                shape=RoundedCornerShape(999.dp),
                                color=if(rx.mine)Color(0xFFE3DCFF) else if(mine)Color.White.copy(alpha=.72f) else V24Soft,
                                modifier=Modifier.clickable{onReact602(rx.emoji)}
                            ){Text("${rx.emoji} ${rx.count}",fontSize=10.5.sp,color=if(rx.mine)V24Purple else V24Ink,modifier=Modifier.padding(horizontal=7.dp,vertical=2.dp))}
                        }
                    }
                }
                if(!inlineMeta){
                    Text(v24Time(m.created_at),fontSize=10.sp,color=bubbleMeta,modifier=Modifier.align(Alignment.End).padding(top=2.dp,start=if(isPhoto)6.dp else 0.dp,end=if(isPhoto)6.dp else 0.dp,bottom=if(isPhoto)2.dp else 0.dp))
                }
            }
        }
    }

    if(showActions){
        AlertDialog(
            onDismissRequest={showActions=false},
            title={Text("Group message actions")},
            text={
                Column{
                    if(!m.deleted_for_everyone){
                        Row(horizontalArrangement=Arrangement.spacedBy(4.dp),modifier=Modifier.padding(bottom=6.dp)){
                            listOf("👍","❤️","😂","🔥","👏","😮").forEach{em->
                                Text(em,fontSize=24.sp,modifier=Modifier.clickable{showActions=false;onReact602(em)}.padding(4.dp))
                            }
                        }
                        TextButton({showActions=false;onReply602()}){Text("↩ Reply")}
                        if(!isPhoto&&m.text.isNotBlank())TextButton({
                            val cb=ctx.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
                            cb.setPrimaryClip(android.content.ClipData.newPlainText("LEMMIQ group message",m.text))
                            android.widget.Toast.makeText(ctx,"Message copied",android.widget.Toast.LENGTH_SHORT).show()
                            showActions=false
                        }){Text("📋 Copy message")}
                        TextButton({showActions=false;forwarding=true}){Text("↗ Forward")}
                        if(isAdmin)TextButton({showActions=false;onPin602()}){Text("📌 Pin to top")}
                    }
                    if((mine||isAdmin)&&!m.deleted_for_everyone)TextButton({showActions=false;vm.activeGroup?.let{vm.deleteGroupMessage(it.id,m.id,"everyone")}}){Text("🗑 Delete for everyone",color=Color(0xFFDC2626))}
                    TextButton({showActions=false;vm.activeGroup?.let{vm.deleteGroupMessage(it.id,m.id,"me")}}){Text("🗑 Delete for me",color=Color(0xFFDC2626))}
                }
            },
            confirmButton={TextButton({showActions=false}){Text("Close")}}
        )
    }

    if(editPhotoV2122) V2122ImageEditDialog(sourceKind="group", sourceMessageId=m.id,
        groupId=vm.activeGroup?.id, onClose={editPhotoV2122=false},
        onSent={vm.activeGroup?.let{vm.openGroup(it)}; Unit})
    if(forwarding)V21318ForwardDialog(vm,m.id,"group",m.text.ifBlank{m.attachment?.name?:"Attachment"}){forwarding=false}
    if(photoOpen&&!m.deleted_for_everyone){
        bitmap?.let{bmp->V21318PhotoViewer(preview=bmp,sender=if(mine)"You" else m.sender?.display_name?:"Group member",stamp=v24Time(m.created_at),loadOriginal={vm.groupMediaBytes(m.id)},onDismiss={photoOpen=false},onVision=visionAction,onEdit={editPhotoV2122=true},onForward={forwarding=true},
            onDeleteEveryone=if(mine||isAdmin){{vm.activeGroup?.let{vm.deleteGroupMessage(it.id,m.id,"everyone")}}} else null,
            onDeleteMe={vm.activeGroup?.let{vm.deleteGroupMessage(it.id,m.id,"me")}})}
    }
}

@Composable
private fun V24GroupSettings(vm:LemmiqViewModel,meta602:GroupMeta602Dto?=null,onMetaUpdated:(GroupMeta602Dto)->Unit={},dismiss:()->Unit){
    val g=vm.activeGroup?:return
    val ctx=LocalContext.current
    val scope=rememberCoroutineScope()
    val photoPicker=rememberLauncherForActivityResult(ActivityResultContracts.GetContent()){uri->if(uri!=null)vm.uploadGroupPhoto(uri)}
    var tab by remember{mutableIntStateOf(0)}
    var localMeta by remember(g.id,meta602){mutableStateOf(meta602)}
    var loadingMeta by remember(g.id){mutableStateOf(meta602==null)}
    var metaErr by remember(g.id){mutableStateOf<String?>(null)}
    fun fetchLatest(){
        scope.launch{
            loadingMeta=true;metaErr=null
            runCatching{V602GroupApi.fetchMeta(ctx,g.id)}
                .onSuccess{localMeta=it;onMetaUpdated(it)}
                .onFailure{metaErr=it.message?:"Unable to load group details"}
            loadingMeta=false
        }
    }
    LaunchedEffect(g.id){fetchLatest()}
    var mode by remember{mutableStateOf(g.ai_mode)}
    var tone by remember{mutableStateOf(g.tone)}
    var search by remember{mutableStateOf("")}
    val reqCount=localMeta?.pending_request_count?:0
    AlertDialog(
        onDismissRequest=dismiss,
        title={
            Row(verticalAlignment=Alignment.CenterVertically){
                V24GroupAvatar(g,40)
                Spacer(Modifier.width(10.dp))
                Column{
                    Text(localMeta?.name?.ifBlank{g.name}?:g.name,fontWeight=FontWeight.Bold,fontSize=17.sp,maxLines=1,overflow=TextOverflow.Ellipsis)
                    Text("${localMeta?.member_count?:g.member_count} members · ${g.role}",fontSize=11.sp,color=V24Muted)
                }
            }
        },
        text={
            Column(verticalArrangement=Arrangement.spacedBy(8.dp)){
                Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(5.dp)){
                    FilterChip(tab==0,{tab=0},label={Text(if(reqCount>0)"🔗 Link ($reqCount)" else "🔗 Link",fontSize=10.sp,maxLines=1)},modifier=Modifier.weight(1f))
                    FilterChip(tab==1,{tab=1},label={Text("👥 (${g.members.size})",fontSize=10.sp,maxLines=1)},modifier=Modifier.weight(1f))
                    FilterChip(tab==2,{tab=2},label={Text("Settings",fontSize=10.sp,maxLines=1)},modifier=Modifier.weight(1f))
                    FilterChip(tab==3,{tab=3},label={Text("Media",fontSize=10.sp,maxLines=1)},modifier=Modifier.weight(1f))
                }
                LazyColumn(Modifier.heightIn(max=420.dp),verticalArrangement=Arrangement.spacedBy(8.dp)){
                    item{OutlinedButton({Meeting610Activity.open(ctx,g.id)},Modifier.fillMaxWidth()){Text("Q Meeting")}}
                    when(tab){
                        3->{item{Group610Media(g.id)}}
                        0->{
                            item{
                                V602GroupInviteOverview(
                                    vm=vm,g=g,meta=localMeta,loading=loadingMeta,errorText=metaErr,
                                    onRetry={fetchLatest()},
                                    onMetaUpdated={localMeta=it;onMetaUpdated(it)},
                                    onLeft=dismiss
                                )
                            }
                        }
                        1->{
                            if(g.role=="ADMIN"){
                                item{OutlinedTextField(search,{search=it;vm.search(it)},Modifier.fillMaxWidth(),singleLine=true,label={Text("Add member by username")})}
                                items(vm.users.filter{u->g.members.none{it.id==u.id}}.take(8),key={it.id}){u->Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically){Text("${u.display_name} @${u.username}",Modifier.weight(1f),fontSize=11.sp);TextButton({vm.addGroupMember(u.id)}){Text("Add")}}}
                            }
                            items(g.members,key={it.id}){m->Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically){
                                V24Avatar(UserDto(m.id,m.username,m.display_name,m.avatar,m.avatar_url),34);Spacer(Modifier.width(7.dp))
                                Text("${m.display_name} · ${if(m.id==g.created_by)"OWNER" else m.role}",Modifier.weight(1f),fontSize=11.sp)
                                if(g.role=="ADMIN"&&m.id!=vm.store.userId&&m.id!=g.created_by){TextButton({vm.setGroupRole(m.id,if(m.role=="ADMIN")"MEMBER" else "ADMIN")}){Text(if(m.role=="ADMIN")"Member" else "Admin",fontSize=9.sp)};TextButton({vm.removeGroupMember(m.id)}){Text("Remove",fontSize=9.sp)}}
                            }}
                        }
                        else->{
                            item{V602GroupPermissionsForm(vm,g,localMeta){localMeta=it;onMetaUpdated(it)}}
                            item{Group610Prefs(g.id,onSaved={vm.refreshGroups()})}
                            if(g.role=="ADMIN")item{OutlinedButton({photoPicker.launch("image/*")},Modifier.fillMaxWidth()){Text("🖼 Change group photo")}}
                            item{
                                Text("Q Assistant in Group",fontWeight=FontWeight.Bold,fontSize=13.sp)
                                Row{listOf("OFF","ASSIST","SUMMARY").forEach{x->FilterChip(mode==x,{mode=x},{Text(x,fontSize=10.sp)},modifier=Modifier.padding(end=4.dp))}}
                                OutlinedTextField(tone,{tone=it},Modifier.fillMaxWidth(),singleLine=true,label={Text("Tone")})
                                Spacer(Modifier.height(6.dp))
                                Button({vm.saveGroupSettings(mode,tone);dismiss()},Modifier.fillMaxWidth()){Text("Save AI settings")}
                                Text("Group AUTO replies remain disabled.",fontSize=10.sp,color=V24Muted)
                            }
                        }
                    }
                }
            }
        },
        confirmButton={TextButton(onClick=dismiss){Text("Done")}}
    )
}

@Composable
fun V24Updates(vm:LemmiqViewModel,embedded317:Boolean=false,onPersonal317:()->Unit={},onCreator317:()->Unit={}){
    var creator by remember{mutableStateOf(false)}
    var text by remember{mutableStateOf("")}
    var opened by remember{mutableStateOf<StatusDto?>(null)}
    val mediaPicker=rememberLauncherForActivityResult(ActivityResultContracts.GetContent()){uri->
        if(uri!=null)vm.uploadStatusUri(uri)
    }
    LaunchedEffect(Unit){vm.refreshStatuses()}

    val mine=vm.statuses.filter{it.user.id==vm.store.userId}.sortedByDescending{it.created_at}
    val recent=vm.statuses.filter{it.user.id!=vm.store.userId}
        .groupBy{it.user.id}.mapNotNull{(_,items)->items.maxByOrNull{it.created_at}}
        .sortedByDescending{it.created_at}

    LazyColumn(
        Modifier.fillMaxSize().background(V24Bg),
        contentPadding=PaddingValues(bottom=28.dp),
        verticalArrangement=Arrangement.spacedBy(8.dp)
    ){
        item{
            Column(Modifier.padding(horizontal=18.dp,vertical=14.dp)){
                if(embedded317){
                    val ctx611u=LocalContext.current
                    V640SlidingSegmentedTabs(
                        items=listOf("Personal","Meetings","Creators","Updates"),
                        selectedIndex=3,
                        onSelect={idx->
                            when(idx){
                                0->onPersonal317()
                                1->Meeting610Activity.open(ctx611u)
                                2->onCreator317()
                            }
                        }
                    )
                    Spacer(Modifier.height(6.dp))
                }else Text("Updates",fontSize=30.sp,fontWeight=FontWeight.Black)
                Text("Status · disappears after 24 hours",fontSize=11.sp,color=V24Muted)
                Text("Status",fontSize=21.sp,fontWeight=FontWeight.Bold,modifier=Modifier.padding(top=if(embedded317)8.dp else 18.dp,bottom=10.dp))
                // V300: show owned statuses once in the list below.
                Row(Modifier.fillMaxWidth().padding(top=12.dp),horizontalArrangement=Arrangement.spacedBy(8.dp)){
                    OutlinedButton(onClick={creator=true},modifier=Modifier.weight(1f)){Text("✎ Text status")}
                    Button(onClick={mediaPicker.launch("*/*")},modifier=Modifier.weight(1f)){Text("📷 Photo / video")}
                }
            }
        }
        if(recent.isNotEmpty()){
            item{Text("Recent updates",fontSize=18.sp,fontWeight=FontWeight.Bold,modifier=Modifier.padding(horizontal=18.dp,vertical=6.dp))}
            items(recent,key={"recent_"+it.user.id}){s->
                Row(
                    Modifier.fillMaxWidth().clickable{vm.viewStatus(s.id){opened=it}}.padding(horizontal=18.dp,vertical=9.dp),
                    verticalAlignment=Alignment.CenterVertically
                ){
                    Box(
                        Modifier.size(56.dp).clip(CircleShape).background(if(s.viewed)Color(0xFFD9D9E1) else V24Purple).padding(3.dp),
                        contentAlignment=Alignment.Center
                    ){
                        Box(Modifier.fillMaxSize().clip(CircleShape).background(Color.White).padding(2.dp)){V24Avatar(s.user,46)}
                    }
                    Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f)){
                        Text(s.user.display_name,fontWeight=FontWeight.Bold)
                        Text(v24Time(s.created_at),fontSize=10.sp,color=V24Muted)
                    }
                    Text(if(s.viewed)"Viewed" else "New",fontSize=10.sp,color=if(s.viewed)V24Muted else V24Purple,fontWeight=FontWeight.Bold)
                }
            }
        }else{
            item{
                Card(Modifier.fillMaxWidth().padding(horizontal=18.dp)){
                    Text("No recent updates yet.",modifier=Modifier.padding(16.dp),color=V24Muted)
                }
            }
        }
        if(mine.isNotEmpty()){
            item{Text("My status",fontSize=18.sp,fontWeight=FontWeight.Bold,modifier=Modifier.padding(horizontal=18.dp,vertical=6.dp))}
            items(mine,key={"mine_"+it.id}){s->
                Row(
                    Modifier.fillMaxWidth().clickable{vm.viewStatus(s.id){opened=it}}.padding(horizontal=18.dp,vertical=9.dp),
                    verticalAlignment=Alignment.CenterVertically
                ){
                    V24Avatar(s.user,50);Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f)){
                        Text(s.text.ifBlank{s.kind},fontWeight=FontWeight.Bold,maxLines=1,overflow=TextOverflow.Ellipsis)
                        Text("${v24Time(s.created_at)} · ${s.view_count?:0} views",fontSize=10.sp,color=V24Muted)
                    }
                    TextButton({vm.deleteStatus(s.id)}){Text("Delete")}
                }
            }
        }
    }

    if(creator){
        AlertDialog(
            onDismissRequest={creator=false},
            title={Text("Add status")},
            text={
                Column(verticalArrangement=Arrangement.spacedBy(10.dp)){
                    OutlinedTextField(value=text,onValueChange={text=it.take(1500)},modifier=Modifier.fillMaxWidth(),placeholder={Text("Type a status…")},minLines=4,maxLines=7)
                    Text("Status disappears automatically after 24 hours.",fontSize=10.sp,color=V24Muted)
                    OutlinedButton(onClick={creator=false;mediaPicker.launch("*/*")},modifier=Modifier.fillMaxWidth()){Text("📷 Choose photo / video")}
                }
            },
            confirmButton={Button(onClick={vm.postStatusText(text);text="";creator=false},enabled=text.isNotBlank()){Text("Post")}},
            dismissButton={TextButton({creator=false}){Text("Cancel")}}
        )
    }

    opened?.let{st->
        V27StatusViewer(st,vm,onClose={opened=null},onReply={
            vm.replyToStatus(st.user.id,st.text.ifBlank{st.kind});opened=null
        },onDelete={vm.deleteStatus(st.id);opened=null})
    }
}

@Composable
private fun V27AddStatusCard(vm:LemmiqViewModel,onClick:()->Unit){
    Card(
        Modifier.width(112.dp).height(170.dp).clickable(onClick=onClick),
        shape=RoundedCornerShape(22.dp),
        colors=CardDefaults.cardColors(containerColor=Color.White)
    ){
        Box(Modifier.fillMaxSize(),contentAlignment=Alignment.Center){
            Column(horizontalAlignment=Alignment.CenterHorizontally){
                vm.currentUser?.let{V24Avatar(it,62)}
                Box(Modifier.offset(y=(-10).dp).size(24.dp).clip(CircleShape).background(V24Purple),contentAlignment=Alignment.Center){
                    Text("+",color=Color.White,fontWeight=FontWeight.Black)
                }
                Text("Add status",fontSize=11.sp,fontWeight=FontWeight.Bold)
            }
        }
    }
}

@Composable
private fun V27StatusCard(s:StatusDto,vm:LemmiqViewModel,mine:Boolean,onClick:()->Unit){
    val ctx=LocalContext.current
    Card(
        Modifier.width(120.dp).height(170.dp).clickable(onClick=onClick),
        shape=RoundedCornerShape(22.dp),
        colors=CardDefaults.cardColors(containerColor=V24Ink)
    ){
        Box(Modifier.fillMaxSize()){
            if(s.kind=="IMAGE"&&s.media_url!=null){
                val url=if(s.media_url.startsWith("http"))s.media_url else "${BuildConfig.API_BASE_URL.trimEnd('/')}${s.media_url}"
                AsyncImage(
                    model=ImageRequest.Builder(ctx).data(url).addHeader("Authorization","Bearer ${vm.store.token.orEmpty()}").crossfade(true).build(),
                    contentDescription="Status",
                    modifier=Modifier.fillMaxSize()
                )
            }else{
                Box(Modifier.fillMaxSize().background(if(s.kind=="VIDEO")Color(0xFF20243A) else V24Purple),contentAlignment=Alignment.Center){
                    Text(if(s.kind=="VIDEO")"▶" else (s.text.take(22).ifBlank{"Status"}),color=Color.White,fontWeight=FontWeight.Bold,fontSize=if(s.kind=="VIDEO")28.sp else 16.sp,modifier=Modifier.padding(12.dp))
                }
            }
            Box(Modifier.fillMaxWidth().height(58.dp).align(Alignment.BottomCenter).background(Color.Black.copy(alpha=.45f)))
            Box(Modifier.padding(9.dp).size(38.dp).clip(CircleShape).background(if(mine||!s.viewed)V24Purple else Color.Gray).padding(2.dp)){
                Box(Modifier.fillMaxSize().clip(CircleShape).background(Color.White).padding(2.dp)){V24Avatar(s.user,30)}
            }
            Text(if(mine)"My status" else s.user.display_name,color=Color.White,fontWeight=FontWeight.Bold,fontSize=11.sp,modifier=Modifier.align(Alignment.BottomStart).padding(9.dp),maxLines=1,overflow=TextOverflow.Ellipsis)
        }
    }
}

@Composable
private fun V27StatusViewer(st:StatusDto,vm:LemmiqViewModel,onClose:()->Unit,onReply:()->Unit,onDelete:()->Unit){
    val ctx=LocalContext.current
    val scope=rememberCoroutineScope()
    Dialog(onDismissRequest=onClose){
        Surface(
            Modifier.fillMaxWidth().heightIn(min=520.dp,max=720.dp),
            color=Color(0xFF080A12),
            shape=RoundedCornerShape(24.dp)
        ){
            Column(Modifier.fillMaxSize()){
                Row(Modifier.fillMaxWidth().padding(12.dp),verticalAlignment=Alignment.CenterVertically){
                    V24Avatar(st.user,42);Spacer(Modifier.width(9.dp))
                    Column(Modifier.weight(1f)){
                        Text(st.user.display_name,color=Color.White,fontWeight=FontWeight.Bold)
                        Text(v24Time(st.created_at),color=Color.White.copy(alpha=.65f),fontSize=10.sp)
                    }
                    TextButton(onClose){Text("✕",color=Color.White)}
                }
                Box(Modifier.fillMaxWidth().height(3.dp).padding(horizontal=12.dp).background(Color.White.copy(alpha=.25f))){
                    Box(Modifier.fillMaxSize().background(Color.White))
                }
                Box(Modifier.weight(1f).fillMaxWidth(),contentAlignment=Alignment.Center){
                    if(st.kind=="IMAGE"&&st.media_url!=null){
                        val url=if(st.media_url.startsWith("http"))st.media_url else "${BuildConfig.API_BASE_URL.trimEnd('/')}${st.media_url}"
                        AsyncImage(
                            model=ImageRequest.Builder(ctx).data(url).addHeader("Authorization","Bearer ${vm.store.token.orEmpty()}").build(),
                            contentDescription="Status image",modifier=Modifier.fillMaxSize()
                        )
                    }else if(st.kind=="VIDEO"){
                        Column(horizontalAlignment=Alignment.CenterHorizontally){
                            Text("▶",color=Color.White,fontSize=48.sp)
                            Button(onClick={
                                scope.launch{
                                    try{
                                        val bytes=withContext(Dispatchers.IO){vm.statusMediaBytes(st.id)}
                                        val f=File(ctx.cacheDir,"status/status_${st.id}.mp4").apply{parentFile?.mkdirs()}
                                        withContext(Dispatchers.IO){f.writeBytes(bytes)}
                                        val uri=androidx.core.content.FileProvider.getUriForFile(ctx,"${ctx.packageName}.files",f)
                                        ctx.startActivity(Intent(Intent.ACTION_VIEW).apply{setDataAndType(uri,st.mime_type?:"video/*");addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)})
                                    }catch(e:Exception){vm.error=e.message}
                                }
                            }){Text("Play video")}
                        }
                    }else{
                        Text(st.text,color=Color.White,fontSize=28.sp,fontWeight=FontWeight.Bold,modifier=Modifier.padding(28.dp))
                    }
                    if(st.kind!="TEXT"&&st.text.isNotBlank()){
                        Surface(color=Color.Black.copy(alpha=.55f),shape=RoundedCornerShape(12.dp),modifier=Modifier.align(Alignment.BottomCenter).padding(16.dp)){
                            Text(st.text,color=Color.White,modifier=Modifier.padding(10.dp))
                        }
                    }
                }
                if(st.user.id==vm.store.userId){
                    Row(Modifier.fillMaxWidth().padding(10.dp),verticalAlignment=Alignment.CenterVertically){
                        Text("${st.view_count?:0} views",color=Color.White.copy(alpha=.7f),fontSize=11.sp,modifier=Modifier.weight(1f))
                        TextButton(onDelete){Text("Delete",color=Color.White)}
                    }
                }else{
                    Button(onClick=onReply,modifier=Modifier.fillMaxWidth().padding(12.dp)){Text("Reply in chat")}
                }
            }
        }
    }
}

@Composable
fun V24Trust(vm:LemmiqViewModel){
    var text by remember{mutableStateOf("")}
    var search by remember{mutableStateOf("")}
    var selected by remember{mutableStateOf<TrustHistoryDto?>(null)}
    LaunchedEffect(Unit){vm.refreshTrustHistory()}
    LazyColumn(Modifier.fillMaxSize(),contentPadding=PaddingValues(18.dp),verticalArrangement=Arrangement.spacedBy(10.dp)){
        item{Text("Trust",fontSize=29.sp,fontWeight=FontWeight.Black);Text("Fact / Scam Check with saved history",color=V24Muted,fontSize=11.sp)}
        item{Card(Modifier.fillMaxWidth()){Column(Modifier.padding(14.dp)){OutlinedTextField(text,{text=it},Modifier.fillMaxWidth(),label={Text("Paste a claim or suspicious message")},minLines=3);Button({vm.trustCheck(text);vm.refreshTrustHistory()},enabled=text.isNotBlank()&&!vm.trustBusy,modifier=Modifier.padding(top=8.dp)){Text(if(vm.trustBusy)"Checking…" else "🛡 Check")}}}}
        vm.trustResult?.let{r->item{Card(Modifier.fillMaxWidth(),colors=CardDefaults.cardColors(containerColor=V24Soft)){Column(Modifier.padding(14.dp)){Text(r.status.replace("_"," "),fontWeight=FontWeight.Black,color=V24Purple);Text(r.summary);Text("${r.confidence}% evidence strength",fontSize=10.sp,color=V24Muted)}}}}
        item{Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically){Text("History",fontSize=18.sp,fontWeight=FontWeight.Bold,modifier=Modifier.weight(1f));TextButton({vm.clearTrustHistory()}){Text("Clear")}};OutlinedTextField(search,{search=it;vm.refreshTrustHistory(it)},Modifier.fillMaxWidth(),placeholder={Text("Search previous checks")},singleLine=true)}
        items(vm.trustHistory,key={it.id}){h->Card(Modifier.fillMaxWidth().clickable{selected=h}){Column(Modifier.padding(12.dp)){Text(h.status.replace("_"," "),fontWeight=FontWeight.Bold);Text(h.checked_text,maxLines=2,overflow=TextOverflow.Ellipsis);Text("${h.confidence}% · ${v24Time(h.checked_at)}",fontSize=10.sp,color=V24Muted)}}}
    }
    selected?.let{h->AlertDialog(onDismissRequest={selected=null},title={Text(h.status.replace("_"," "))},text={LazyColumn{item{Text(h.summary);Text("Evidence strength: ${h.confidence}%",fontWeight=FontWeight.Bold,modifier=Modifier.padding(top=8.dp))};items(h.reasons){Text("• $it",fontSize=12.sp)};items(h.sources){Text("${it.title}\n${it.url}",fontSize=10.sp,color=V24Purple,modifier=Modifier.padding(top=6.dp))}}},confirmButton={TextButton({selected=null}){Text("Close")}},dismissButton={TextButton({vm.deleteTrustHistory(h.id);selected=null}){Text("Delete")}})}
}

@Composable
fun V24SocialIqCard(vm:LemmiqViewModel){
    val b=vm.socialBrief
    Card(Modifier.fillMaxWidth().padding(horizontal=20.dp,vertical=8.dp)){
        Column(Modifier.padding(14.dp)){
            Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically){Column(Modifier.weight(1f)){Text("Q · Social IQ Memory",fontWeight=FontWeight.Bold);Text("Explicit commitments, follow-ups and plans",fontSize=10.sp,color=V24Muted)};TextButton({vm.scanSocialIq()}){Text("Scan")}}
            if(b==null)Text("No scan yet.",fontSize=11.sp,color=V24Muted)
            else{
                Text("${b.count} remembered · ${b.promises} promises · ${b.follow_ups} follow-ups",fontSize=11.sp,color=V24Purple)
                b.items.take(5).forEach{m->Row(Modifier.fillMaxWidth().padding(top=7.dp),verticalAlignment=Alignment.CenterVertically){Column(Modifier.weight(1f)){Text("${m.memory_type} · ${m.title}",fontSize=11.sp,fontWeight=FontWeight.Bold);Text(m.detail,fontSize=10.sp,color=V24Muted,maxLines=2)};TextButton({vm.deleteSocialMemory(m.id)}){Text("×")}}}
            }
        }
    }
}

@Composable
fun V24PrivacyCard(vm:LemmiqViewModel){
    var photo by remember(vm.privacy){mutableStateOf(vm.privacy.profile_photo)}
    var lastSeen by remember(vm.privacy){mutableStateOf(vm.privacy.last_seen)}
    var status by remember(vm.privacy){mutableStateOf(vm.privacy.status_visibility)}
    LaunchedEffect(Unit){vm.refreshPrivacy()}
    Card(Modifier.fillMaxWidth().padding(horizontal=20.dp,vertical=6.dp)){
        Column(Modifier.padding(14.dp),verticalArrangement=Arrangement.spacedBy(8.dp)){
            Text("Privacy",fontWeight=FontWeight.Bold,fontSize=18.sp)
            fun label(v:String)=when(v){"CONTACTS"->"Contacts";"NOBODY"->"Nobody";else->"Everyone"}
            Text("Profile photo · ${label(photo)}",fontSize=11.sp,color=V24Muted)
            Row(horizontalArrangement=Arrangement.spacedBy(5.dp)){listOf("EVERYONE","CONTACTS","NOBODY").forEach{x->FilterChip(photo==x,{photo=x},{Text(label(x),fontSize=9.sp)})}}
            Text("Last seen · ${label(lastSeen)}",fontSize=11.sp,color=V24Muted)
            Row(horizontalArrangement=Arrangement.spacedBy(5.dp)){listOf("EVERYONE","CONTACTS","NOBODY").forEach{x->FilterChip(lastSeen==x,{lastSeen=x},{Text(label(x),fontSize=9.sp)})}}
            Text("Status · ${label(status)}",fontSize=11.sp,color=V24Muted)
            Row(horizontalArrangement=Arrangement.spacedBy(5.dp)){listOf("EVERYONE","CONTACTS","NOBODY").forEach{x->FilterChip(status==x,{status=x},{Text(label(x),fontSize=9.sp)})}}
            Button({vm.savePrivacy(PrivacyDto(photo,lastSeen,status))},Modifier.fillMaxWidth()){Text("Save privacy")}
            Text("Choose who can see your profile photo, last seen, and status updates.",fontSize=10.sp,color=V24Muted)
        }
    }
}

@Composable
fun V24ProfilePhotoCard(vm:LemmiqViewModel){
    val picker=rememberLauncherForActivityResult(ActivityResultContracts.GetContent()){uri->if(uri!=null)vm.uploadProfilePhoto(uri)}
    LaunchedEffect(Unit){vm.refreshMe()}
    val u=vm.currentUser?:UserDto(vm.store.userId,vm.store.username.orEmpty(),vm.store.displayName.orEmpty())
    Card(Modifier.fillMaxWidth().padding(horizontal=20.dp,vertical=8.dp),shape=RoundedCornerShape(20.dp)){
        Column(Modifier.padding(16.dp),verticalArrangement=Arrangement.spacedBy(12.dp)){
            Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically){
                V24Avatar(u,68);Spacer(Modifier.width(14.dp))
                Column(Modifier.weight(1f),verticalArrangement=Arrangement.spacedBy(2.dp)){
                    Text(u.display_name.ifBlank{u.username},fontSize=20.sp,fontWeight=FontWeight.Bold,color=V24Ink)
                    Text("@${u.username}",fontSize=13.sp,color=V24Muted)
                    if(u.verified_user){
                        Surface(color=Color(0xFFE6F8EF),shape=RoundedCornerShape(99.dp),modifier=Modifier.padding(top=4.dp)){
                            Text("✓ Verified User",color=Color(0xFF0E7A56),fontSize=11.sp,fontWeight=FontWeight.Bold,modifier=Modifier.padding(horizontal=10.dp,vertical=3.dp))
                        }
                    }
                    vm.profilePhotoStatus?.let { Text(it,fontSize=10.sp,color=if(it.startsWith("Photo saved"))Color(0xFF157F65) else V24Muted,modifier=Modifier.padding(top=2.dp)) }
                }
            }
            if(vm.profilePhotoUploading)LinearProgressIndicator(Modifier.fillMaxWidth())
            Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(8.dp)){
                OutlinedButton({picker.launch("image/*")},enabled=!vm.profilePhotoUploading,modifier=Modifier.weight(1f)){Text("Change photo",fontSize=12.sp)}
                if(!u.avatar_url.isNullOrBlank()){
                    OutlinedButton({vm.removeProfilePhoto()},enabled=!vm.profilePhotoUploading){Text("Remove",fontSize=12.sp)}
                }
            }
        }
    }
}

@Composable
fun V24VoiceContent(a:AttachmentDto,messageId:Int,isGroup:Boolean,vm:LemmiqViewModel,mine:Boolean){
    val ctx=LocalContext.current
    val scope=rememberCoroutineScope()
    var playing by remember{mutableStateOf(false)}
    var speed by remember{mutableFloatStateOf(1f)}
    var player by remember{mutableStateOf<LemmiqVoicePlayer?>(null)}
    var ai by remember{mutableStateOf<VoiceAiDto?>(null)}
    Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(4.dp)){
        TextButton({
            scope.launch{
                try{
                    if(playing){player?.release();playing=false}else{
                        val bytes=withContext(Dispatchers.IO){if(isGroup)vm.groupMediaBytes(messageId) else vm.mediaBytes(messageId)}
                        val f=File(ctx.cacheDir,"voice_$messageId.m4a");withContext(Dispatchers.IO){f.writeBytes(bytes)}
                        player=LemmiqVoicePlayer(f).also{it.speed(speed);it.play{playing=false}};playing=true
                    }
                }catch(e:Exception){vm.error=e.message}
            }
        }){Text(if(playing)"⏸" else "▶",color=V24Purple)}
        Text("${((a.duration_ms?:0)/1000)}s",fontSize=11.sp,color=V24Ink)
        TextButton({speed=when(speed){1f->1.5f;1.5f->2f;else->1f};player?.speed(speed)}){Text("${speed}×",fontSize=10.5.sp,color=V24Purple)}
        if(!isGroup)TextButton({vm.voiceAi(messageId){ai=it}}){Text("Q",color=V24Purple,fontWeight=FontWeight.Bold)}
    }
    if(!a.transcript.isNullOrBlank())Text("Transcript: ${a.transcript}",fontSize=10.sp,color=V24Muted,maxLines=3)
    ai?.let{Text("Q: ${it.summary}\nSuggested: ${it.suggested_reply}",fontSize=10.sp,color=V24Purple)}
}

@Composable
fun V24DateSeparator(label:String){
    Row(Modifier.fillMaxWidth().padding(vertical=7.dp),horizontalArrangement=Arrangement.Center){
        Surface(color=Color.White.copy(alpha=.92f),shape=RoundedCornerShape(99.dp),border=androidx.compose.foundation.BorderStroke(0.75.dp,Color(0xFFE7E5F0)),shadowElevation=0.5.dp){
            Text(label,Modifier.padding(horizontal=11.dp,vertical=4.dp),fontSize=10.5.sp,fontWeight=FontWeight.Medium,color=V24Muted)
        }
    }
}

fun v24Time(iso:String):String=runCatching{
    OffsetDateTime.parse(iso).atZoneSameInstant(ZoneId.systemDefault()).format(DateTimeFormatter.ofPattern("h:mm a",Locale.getDefault()))
}.getOrElse{""}

fun v24InboxStamp(iso:String):String=runCatching{
    val z=OffsetDateTime.parse(iso).atZoneSameInstant(ZoneId.systemDefault())
    val d=z.toLocalDate();val now=java.time.LocalDate.now(ZoneId.systemDefault())
    when{
        d==now -> z.format(DateTimeFormatter.ofPattern("h:mm a",Locale.getDefault()))
        d==now.minusDays(1) -> "Yesterday"
        d.isAfter(now.minusDays(7)) -> d.format(DateTimeFormatter.ofPattern("EEEE",Locale.getDefault()))
        else -> d.format(DateTimeFormatter.ofPattern("d/M/yy",Locale.getDefault()))
    }
}.getOrElse{""}

fun v24FriendlyDay(iso:String):String=runCatching{
    val d=OffsetDateTime.parse(iso).atZoneSameInstant(ZoneId.systemDefault()).toLocalDate()
    val now=java.time.LocalDate.now()
    when(d){
        now->"Today"
        now.minusDays(1)->"Yesterday"
        else->if(d.isAfter(now.minusDays(7)))d.format(DateTimeFormatter.ofPattern("EEEE")) else d.format(DateTimeFormatter.ofPattern("d MMMM yyyy"))
    }
}.getOrElse{""}
// V21318_MEDIA_INSTALLED
// V300_INSTALLED
// V303_INSTALLED
