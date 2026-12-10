package com.ceconnection.capture

import java.nio.CharBuffer
import java.nio.charset.CodingErrorAction

internal class QrPairing(val host: String, val port: Int, val pin: String, val token: String, val expiresAt: Long) {
    override fun toString() = "QrPairing(secret fields hidden)"
}

internal object PairingQr {
    const val INVALID = "不支持的配对二维码，请扫描电脑上当前显示的二维码"
    fun parse(text: String): QrPairing {
        try {
            require(text.length <= 1024)
            val encoded = Charsets.UTF_8.newEncoder().onMalformedInput(CodingErrorAction.REPORT)
                .onUnmappableCharacter(CodingErrorAction.REPORT).encode(CharBuffer.wrap(text))
            require(encoded.remaining() in 1..1024)
            val bytes = ByteArray(encoded.remaining()).also { encoded.get(it) }
            val json = M1Wire.parseJson(bytes)
            val fields = setOf("type", "version", "host", "port", "certificate_sha256", "token", "expires_at_unix_ms")
            require(json.keys().asSequence().toSet() == fields)
            require(json.get("type") == "ce-connection-pairing" && json.get("version") == 1L)
            val host = json.get("host") as? String ?: error("type")
            require(host.length in 7..15)
            val parts = host.split('.')
            require(parts.size == 4 && parts.all { it.matches(Regex("0|[1-9][0-9]{0,2}")) && it.toInt() in 0..255 })
            val octets = parts.map { it.toInt() }
            require(octets[0] == 10 || (octets[0] == 172 && octets[1] in 16..31) ||
                (octets[0] == 192 && octets[1] == 168) || (octets[0] == 169 && octets[1] == 254))
            val port = M1Wire.integer(json, "port", 1024, 65535)
            val pin = json.get("certificate_sha256") as? String ?: error("type")
            val token = json.get("token") as? String ?: error("type")
            require(pin.matches(Regex("[0-9a-f]{64}")) && token.matches(Regex("[A-Z2-7]{26}")))
            val expires = json.get("expires_at_unix_ms")
            require(expires is Long && expires in 1..9007199254740991L)
            return QrPairing(host, port, pin, token, expires)
        } catch (_: Exception) { throw IllegalArgumentException(INVALID) }
    }
}
