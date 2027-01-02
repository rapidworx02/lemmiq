/* V21311_RELEASE */
/* V21310_PREDICT_Q */
/* V2138_COMBINED */
/* V2137_NOTIFICATIONS_CRICKET */
/* V21362_REFERRAL_LINKS */
/* V21361_NAV_TRANSFER_SCHEDULE */
/* V21360_CREATOR_UX */
/* V21356_STUDIO_DELETE */
/* V21354_CREATOR_AUTOPUBLISH */
const CACHE = "lemmiq-650-r2";
const SHELL = [
  "/web/fonts/DMSans-Regular.ttf",
  "/web/fonts/DMSans-Bold.ttf",
  "/web/v650_minimal_ui.css?v=6.5.0-r2",
  "/web/v650_minimal_ui.js?v=6.5.0-r2",
  "/web/v640_sleek_ui.css?v=6.4.0-r2",
  "/web/v640_sleek_ui.js?v=6.5.0",
  "/web/v630_unified.css?v=6.3.0",
  "/web/v630_unified.js?v=6.3.0",
  "/web/v621_premium_ui.css?v=6.3.1",
  "/web/v621_premium_ui.js?v=6.2.1",
  "/web/connect610.css?v=6.1.2",
  "/web/connect610.js?v=6.3.0",
  "/web/v502_ui_polish.css?v=6.0.2",
  "/web/v602_groups.css?v=6.1.2",
  "/web/v602_groups.js?v=6.1.2",
  "/web/brand-logo-light.svg?v=5.0.2",
  "/web/brand-logo-dark.svg?v=5.0.2",
  "/web/brand-icon.png?v=5.0.2",
  "/web/v318_networker.css?v=3.1.8-r1",
  "/web/v318_networker.js?v=3.1.8-r3",
  "/web/v317_features.css?v=3.1.7-r1",
  "/web/v317_features.js?v=3.1.7-r1",
  "/web/v316_auth_premium.css?v=3.1.6-r1",
  "/web/v315_smart_ui.css?v=3.1.5-r1",
  "/web/v315_smart_ui.js?v=6.3.0",
  "/web/v314_ui_polish.css?v=6.0.2",
  "/web/v314_ui_polish.js?v=6.5.0-r2",
  "/web/v313_trading.css?v=3.1.3-r3",
  "/web/v313_trading.js?v=6.1.0",
  "/web/v2136_creator_ux.js?v=3.0.4",
  "/web/v2134_professional.js?v=6.3.0",
  "/web/v213_creators.css?v=3.0.4",
  "/web/v213_creators.js?v=3.0.4",
  "/web/",
  "/web/safe5.js?v=5.0.1",
  "/web/v21074_q_economy.css?v=5.0.1",
  "/web/v21074_q_economy.js?v=6.2.1",
  "/web/v21011.js?v=6.3.1",
  "/web/app.js?v=6.3.1",
  "/web/v310_action.css?v=3.1.0",
  "/web/v311_predict.css?v=3.1.2-r2",
  "/web/v308_business.css?v=3.0.9",
  "/web/v307_admin.js?v=3.1.5-r1",
  "/web/v307_admin.css?v=3.0.7",
  "/web/v306.css?v=3.0.6",
  "/web/v306.js?v=3.0.7",
  "/web/v21310_predict_q.css?v=3.1.9-r1",
  "/web/v21310_predict_q.js?v=6.3.0",
  "/web/v21312_predict_q.js?v=6.2.1",
  "/web/v21312_predict_q.css?v=3.1.2-lock-r6",
  "/web/v301.css?v=3.0.1",
  "/web/v301_admin.js?v=3.0.1",
  "/web/v21311_upgrade.js?v=6.2.1",
  "/web/v300.css?v=3.0.5",
  "/web/v300.js?v=5.0.1",
  "/web/v21318_media.css?v=2.13.18",
  "/web/v21318_media.js?v=2.13.18",
  "/web/v21317_ui.js?v=6.1.1",
  "/web/v21317_calls.js?v=6.3.0",
  "/web/v21317_ui.css?v=2.13.17",
  "/web/styles.css?v=2.10.7",
  "/web/manifest.webmanifest",
];

self.addEventListener("install",event=>{event.waitUntil(caches.open(CACHE).then(c=>c.addAll(SHELL.map(url=>new Request(url,{cache:"reload"})))).then(()=>self.skipWaiting()))});
self.addEventListener("activate",event=>{event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith("lemmiq-")&&k!==CACHE).map(k=>caches.delete(k)))));self.clients.claim()});

self.addEventListener("fetch",event=>{
  const req=event.request;if(req.method!=="GET"||req.headers.has("Authorization"))return;const url=new URL(req.url);
  if(url.pathname.startsWith("/web/shield/")||url.pathname.startsWith("/web/life/")||url.pathname.startsWith("/web/meet/")||url.pathname.startsWith("/v6/")||url.pathname.startsWith("/v610/"))return;
  if(url.origin!==self.location.origin||!url.pathname.startsWith("/web/"))return;
  const apiPrefixes=["/chats","/agent","/business","/trust","/insights","/media","/users","/login","/register","/download","/push","/v24","/v26","/v27","/v28","/v29","/v210","/v2104","/v2105","/v2106","/v21072","/v21074","/v213","/v2131","/v2132","/v2134","/app-config"];
  if(apiPrefixes.some(x=>url.pathname.startsWith(x)))return;
  const isHtml=url.pathname==="/web/"||url.pathname.endsWith("/index.html");
  const versioned=/\.(js|css|png|ttf|webmanifest)$/.test(url.pathname);
  if(isHtml){event.respondWith(fetch(req).then(res=>{const copy=res.clone();caches.open(CACHE).then(c=>c.put(req,copy)).catch(()=>{});return res}).catch(()=>caches.match(req).then(x=>x||caches.match("/web/"))));return}
  if(versioned){event.respondWith(caches.match(req).then(hit=>hit||fetch(req).then(res=>{const copy=res.clone();caches.open(CACHE).then(c=>c.put(req,copy)).catch(()=>{});return res})));}
});

function payloadFrom(event){
  try{const j=event.data?.json?.()||{};return j.data||j.notification||j}catch{}
  try{return {body:event.data?.text?.()||"New LEMMIQ activity"}}catch{return {}}
}
function targetFor(d){
  if(d.chat_id)return `/web/#chat-${encodeURIComponent(d.chat_id)}`;
  if(d.group_id)return `/web/#group-${encodeURIComponent(d.group_id)}`;
  if(String(d.type||"").includes("call"))return "/web/#calls";
  if(String(d.type||"").startsWith("q_predict"))return "/web/#q-predict";
  if(String(d.type||"").startsWith("q_"))return "/web/#q-economy";
  return "/web/#chats";
}
self.addEventListener("push",event=>{
  const d=payloadFrom(event),type=String(d.type||"");
  const title=d.sender_name||d.group_name||(type.includes("call")?"LEMMIQ Call":"LEMMIQ");
  const body=d.body||(type.includes("call")?"Incoming call":"New activity");
  event.waitUntil(self.registration.showNotification(title,{body,icon:"/web/icon-192.png",badge:"/web/icon-192.png",tag:d.call_id?`call-${d.call_id}`:d.chat_id?`chat-${d.chat_id}`:d.group_id?`group-${d.group_id}`:undefined,data:{url:targetFor(d)},renotify:false}));
});
self.addEventListener("notificationclick",event=>{
  event.notification.close();const url=new URL(event.notification.data?.url||"/web/#chats",self.location.origin).href;
  event.waitUntil(self.clients.matchAll({type:"window",includeUncontrolled:true}).then(list=>{for(const c of list){if("focus" in c){c.navigate(url);return c.focus()}}return self.clients.openWindow?self.clients.openWindow(url):undefined}));
});
// V21318_MEDIA_INSTALLED
// V300_INSTALLED
// V301_INSTALLED
// V302_INSTALLED
// V303_INSTALLED
// V304_INSTALLED
// V305_INSTALLED
