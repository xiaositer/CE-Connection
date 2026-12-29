package com.ceconnection.aoa

import org.json.JSONObject
import java.nio.ByteBuffer
internal data class WireMessage(val type: Int, val generation: Int, val payload: ByteArray,
                                val ping: Long = -1, val queuedAt: Long = System.nanoTime(),
                                val autoPulse: Boolean = false)
internal object V3Wire {
    fun header(type: Int, generation: Int, sequence: Long, size: Int): ByteArray =
        ByteBuffer.allocate(24).put("CEV3".toByteArray(Charsets.US_ASCII)).put(3).put(type.toByte())
            .putShort(0).putInt(generation).putLong(sequence).putInt(size).array()
    fun parseJson(bytes: ByteArray) = StrictJson.parseJson(bytes)
    fun uuid(json: JSONObject, key: String) = StrictJson.uuid(json, key)
    fun integer(json: JSONObject, key: String, min: Int, max: Int) = StrictJson.integer(json, key, min.toLong(), max.toLong())
    fun falseValue(json: JSONObject, key: String) = StrictJson.falseValue(json, key)
    fun emptyArray(json: JSONObject, key: String) = StrictJson.emptyArray(json, key)
}
