# LEMMIQ Android R8 / ProGuard rules

# Preserve generic type signatures (required by Gson TypeToken & Kotlin reflection)
# and line numbers for readable deobfuscated stack traces.
-keepattributes Signature, InnerClasses, EnclosingMethod
-keepattributes *Annotation*
-keepattributes SourceFile, LineNumberTable

# Gson: preserve TypeToken subclasses and custom adapters
-keep class * extends com.google.gson.reflect.TypeToken
-keep public class * implements com.google.gson.TypeAdapter
-keep public class * implements com.google.gson.TypeAdapterFactory
-keep public class * implements com.google.gson.JsonSerializer
-keep public class * implements com.google.gson.JsonDeserializer

# Preserve Gson-serialized DTO classes, field names, and constructors
# (Models.kt, Api.kt, Creators, Professional, Call Recovery, Q Assistant, Local Storage).
# Non-DTO app classes (Api, LemmiqViewModel, Compose screens) remain obfuscated.
-keep class com.lemmiq.app.*Dto { <fields>; <init>(...); }
-keep class com.lemmiq.app.*Response { <fields>; <init>(...); }
-keep class com.lemmiq.app.*Native { <fields>; <init>(...); }
-keep class com.lemmiq.app.*Result { <fields>; <init>(...); }
-keep class com.lemmiq.app.*Brief { <fields>; <init>(...); }
-keep class com.lemmiq.app.*Source { <fields>; <init>(...); }
-keep class com.lemmiq.app.*Contact { <fields>; <init>(...); }
-keep class com.lemmiq.app.*Item { <fields>; <init>(...); }
-keep class com.lemmiq.app.*Conversation { <fields>; <init>(...); }
-keep class com.lemmiq.app.*Profile { <fields>; <init>(...); }
-keep class com.lemmiq.app.*Reference { <fields>; <init>(...); }
-keep class com.lemmiq.app.*Answer { <fields>; <init>(...); }
-keep class com.lemmiq.app.*Summary { <fields>; <init>(...); }
-keep class com.lemmiq.app.*Bundle { <fields>; <init>(...); }
-keep class com.lemmiq.app.*Candidate { <fields>; <init>(...); }
-keep class com.lemmiq.app.Pro*V2134 { <fields>; <init>(...); }
-keep class com.lemmiq.app.ProDirectMediaV2135 { <fields>; <init>(...); }
-keep class com.lemmiq.app.AvatarStatusV21351 { <fields>; <init>(...); }
-keep class com.lemmiq.app.CallRecovery*V2132 { <fields>; <init>(...); }
-keep class com.lemmiq.app.BusinessCustomer308 { <fields>; <init>(...); }
-keep class com.lemmiq.app.BusinessDecision309 { <fields>; <init>(...); }
-keep class com.lemmiq.app.BusinessDiagnostics309 { <fields>; <init>(...); }
-keep class com.lemmiq.app.ActionPrefs310 { <fields>; <init>(...); }
-keep class com.lemmiq.app.ActionItem310 { <fields>; <init>(...); }
-keep class com.lemmiq.app.ActionFeed310 { <fields>; <init>(...); }
-keep class com.lemmiq.app.QPrefs317 { <fields>; <init>(...); }
-keep class com.lemmiq.app.QBrief317 { <fields>; <init>(...); }
-keep class com.lemmiq.app.PhoneEvent { <fields>; <init>(...); }
-keep class com.lemmiq.app.AppChoice { <fields>; <init>(...); }
-keep class com.lemmiq.app.ExternalSnippet { <fields>; <init>(...); }
-keep class com.lemmiq.app.LemmiqNoticeV2103 { <fields>; <init>(...); }
-keep class com.lemmiq.app.SavedPredictAnalysisV2104 { <fields>; <init>(...); }

# Preserve explicit enum values/names serialized to JSON
-keepclassmembers enum com.lemmiq.app.** {
    public static **[] values();
    public static ** valueOf(java.lang.String);
}

# LiveKit / WebRTC JNI callbacks safety net (in addition to library consumer rules)
-keep class org.webrtc.** { *; }
-dontwarn org.webrtc.**
