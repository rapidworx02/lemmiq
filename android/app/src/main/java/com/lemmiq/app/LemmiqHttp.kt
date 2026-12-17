package com.lemmiq.app

import okhttp3.ConnectionPool
import okhttp3.OkHttpClient
import java.util.concurrent.TimeUnit

/**
 * LEMMIQ V3.1.10 — Shared tuned HTTP/2 OkHttpClient singleton.
 * Reuses warm TLS/HTTP2 sockets across Chats, Q Economy, Q Predict, Networker & Admin screens
 * instead of allocating separate thread/connection pools per screen.
 */
object LemmiqHttp {
    val client: OkHttpClient by lazy {
        OkHttpClient.Builder()
            .connectionPool(ConnectionPool(10, 5, TimeUnit.MINUTES))
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(25, TimeUnit.SECONDS)
            .writeTimeout(25, TimeUnit.SECONDS)
            .retryOnConnectionFailure(true)
            .build()
    }
}
