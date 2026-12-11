package com.ceconnection.aoa

import java.security.MessageDigest

/** In-memory only. Never include this object in messages, logs or saved state. */
internal class Pairing private constructor(val channel: String, val pin: String, private var secret: String?, val expires: Long) {
    fun consumeToken(): String = checkNotNull(secret).also { secret = null }
    fun clear() { secret = null }
    fun validNow() = secret != null && System.currentTimeMillis() < expires
    override fun toString() = "Pairing(redacted)"
    companion object {
        fun parse(text: String): Pairing {
            val bytes = text.toByteArray(Charsets.UTF_8)
            require(bytes.size in 1..1024)
            val j = StrictJson.parseJson(bytes)
            require(j.keys().asSequence().toSet() == setOf("type", "version", "channel_id", "certificate_sha256", "token", "expires_at_unix_ms"))
            for (key in listOf("type", "channel_id", "certificate_sha256", "token")) require(j.get(key) is String)
            require(j.getString("type") == "ce-connection-aoa-pairing")
            require(j.get("version") is Long && j.getLong("version") == 3L)
            val channel = StrictJson.uuid(j, "channel_id")
            val pin = j.getString("certificate_sha256"); require(pin.matches(Regex("[0-9a-f]{64}")))
            val token = j.getString("token"); require(token.matches(Regex("[A-Z2-7]{26}")))
            val expiry = j.get("expires_at_unix_ms"); require(expiry is Long && expiry in 1..9007199254740991L)
            require(System.currentTimeMillis() < expiry)
            return Pairing(channel, pin, token, expiry)
        }
        fun pinBytes(pin: String) = ByteArray(32) { pin.substring(it * 2, it * 2 + 2).toInt(16).toByte() }
        fun matches(pin: String, der: ByteArray) = MessageDigest.isEqual(pinBytes(pin), MessageDigest.getInstance("SHA-256").digest(der))
    }
}

