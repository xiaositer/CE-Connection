package com.ceconnection.capture

import org.json.JSONObject
import java.io.File

/** Host simulation only, never captures real screen content. Secrets arrive on stdin. */
fun main(args: Array<String>) {
    val golden = JSONObject(File(args[0]).readText()).getJSONArray("vectors")
    for (i in 0 until golden.length()) {
        val vector = golden.getJSONObject(i)
        if (!vector.has("type")) continue
        val hex = vector.getString("packet_hex")
        val packet = hex.chunked(2).map { it.toInt(16).toByte() }.toByteArray()
        val header = M1Wire.header(vector.getInt("type"), vector.getInt("generation"), vector.getLong("sequence"), packet.size - 24)
        check(header.contentEquals(packet.copyOfRange(0,24)))
    }
    for (bad in listOf("{\"a\":1,\"a\":2}", "{\"a\":NaN}", "{\"a\":01}", "{\"a\":true,}", "{}{}")) {
        check(runCatching { M1Wire.parseJson(bad.toByteArray()) }.isFailure)
    }
    check(M1Wire.parseJson("{\"a\":1,\"b\":false}".toByteArray()).get("a") is Long)
    check(runCatching { M1Wire.integer(M1Wire.parseJson("{\"a\":true}".toByteArray()), "a", 0, 1) }.isFailure)
    val avcc = byteArrayOf(0,0,0,2,0x65,0x01)
    check(AnnexB.types(AnnexB.convert(avcc)) == listOf(5))
    check(runCatching { AnnexB.convert(byteArrayOf(0,0,0,9,0x65)) }.isFailure)
    AnnexB.requireBaselineConfig(byteArrayOf(0,0,0,1,0x67,66,0,0,0,1,0x68,1))
    check(runCatching { AnnexB.requireBaselineConfig(byteArrayOf(0,0,0,1,0x67,100,0,0,0,1,0x68,1)) }.isFailure)
    println("WIRE_CHECKS_OK")
    if (args.size < 2) return
    val settings = JSONObject(readln())
    var stopped = false
    val client = M1Client("00000000-0000-4000-8000-000000000001", event = {}, dispatch = { it() })
    client.onStop = { reason -> client.released(reason, true); stopped = true }
    client.connect("127.0.0.1", settings.getInt("port"), settings.getString("pin"), settings.getString("token"))
    val deadline = System.nanoTime() + 10_000_000_000L
    while (!client.canAuthorize && !stopped && System.nanoTime() < deadline) Thread.sleep(10)
    if (args[1] == "badpin") { check(stopped); client.close(); println("PIN_REJECTED"); return }
    check(client.canAuthorize)
    client.status("starting", true, "none")
    var config: JSONObject? = null
    var au: ByteArray? = null
    for (i in 0 until golden.length()) {
        val vector = golden.getJSONObject(i)
        if (vector.optInt("type") == 7) config = vector.getJSONObject("payload")
        if (vector.optInt("type") == 8) {
            val packet = vector.getString("packet_hex").chunked(2).map { it.toInt(16).toByte() }.toByteArray()
            au = packet.copyOfRange(33, packet.size)
        }
    }
    client.status("streaming", true, "none")
    client.configure(config!!)
    client.frame(0, true, au!!)
    while (!stopped && System.nanoTime() < deadline) Thread.sleep(10)
    check(stopped)
    Thread.sleep(100)
    client.close()
    println("TLS_SIMULATION_OK")
}
