package com.ceconnection.capture

import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.util.ArrayDeque
import javax.net.ssl.HandshakeCompletedListener
import javax.net.ssl.SSLSession
import javax.net.ssl.SSLSocket
import org.json.JSONObject

private class MemoryTls(packet: ByteArray) : SSLSocket() {
    private val input = ByteArrayInputStream(packet)
    override fun getInputStream() = input
    override fun getOutputStream() = ByteArrayOutputStream()
    override fun setSoTimeout(value: Int) {}
    override fun close() {}
    override fun getSupportedCipherSuites() = emptyArray<String>()
    override fun getEnabledCipherSuites() = emptyArray<String>()
    override fun setEnabledCipherSuites(value: Array<out String>?) {}
    override fun getSupportedProtocols() = emptyArray<String>()
    override fun getEnabledProtocols() = emptyArray<String>()
    override fun setEnabledProtocols(value: Array<out String>?) {}
    override fun getSession(): SSLSession? = null
    override fun addHandshakeCompletedListener(value: HandshakeCompletedListener?) {}
    override fun removeHandshakeCompletedListener(value: HandshakeCompletedListener?) {}
    override fun startHandshake() {}
    override fun setUseClientMode(value: Boolean) {}
    override fun getUseClientMode() = true
    override fun setNeedClientAuth(value: Boolean) {}
    override fun getNeedClientAuth() = false
    override fun setWantClientAuth(value: Boolean) {}
    override fun getWantClientAuth() = false
    override fun setEnableSessionCreation(value: Boolean) {}
    override fun getEnableSessionCreation() = false
}

fun main() {
    // Android's JSONTokener narrows small numbers, but production M1Wire does not use it.
    check(JSONObject("{\"ping_id\":0}").get("ping_id") is Int)
    var cases = 0
    for (type in listOf(10, 11)) for (id in listOf(0L, 1L, 2147483647L, 2147483648L, 4294967295L)) {
        val sid = "00000000-0000-4000-8000-000000000002"
        val payload = "{\"session_id\":\"$sid\",\"ping_id\":$id}".toByteArray()
        check(M1Wire.parseJson(payload).get("ping_id") is Long)
        val client = M1Client("00000000-0000-4000-8000-000000000001", event = {}, dispatch = { it() })
        fun field(name: String) = M1Client::class.java.getDeclaredField(name).apply { isAccessible = true }
        field("socket").set(client, MemoryTls(M1Wire.header(type, 0, 0, payload.size) + payload))
        field("authenticated").setBoolean(client, true)
        field("sessionId").set(client, sid)
        val receive = M1Client::class.java.getDeclaredMethod("receive").apply { isAccessible = true }
        receive.invoke(client)
        @Suppress("UNCHECKED_CAST")
        val controls = field("controls").get(client) as ArrayDeque<WireMessage>
        if (type == 10) {
            check(controls.size == 1)
            val pong = controls.first
            check(pong.type == 11 && M1Wire.parseJson(pong.payload).get("ping_id") == id)
        } else check(controls.isEmpty())
        check(!field("closed").getBoolean(client))
        client.close(); cases++
    }
    for (value in listOf("true", "1.0", "\"1\"", "-1", "4294967296")) {
        val obj = M1Wire.parseJson("{\"ping_id\":$value}".toByteArray())
        val id = obj.get("ping_id")
        check(id !is Long || id !in 0..0xffffffffL)
    }
    println("HEARTBEAT_NUMBER_PASS: Android13 JSONObject direct small Int; production M1Wire/receive $cases PING/PONG cases retain Long and reply; 5 invalid numeric cases rejected")
}
