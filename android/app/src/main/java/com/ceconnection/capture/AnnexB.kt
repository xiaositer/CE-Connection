package com.ceconnection.capture

import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer

internal object AnnexB {
    fun requireBaselineConfig(bytes: ByteArray) {
        require(types(bytes).containsAll(listOf(7, 8)))
        var found = false
        for (i in 0 until bytes.size - 4) {
            val length = when {
                bytes[i] == 0.toByte() && bytes[i+1] == 0.toByte() && bytes[i+2] == 1.toByte() -> 3
                bytes[i] == 0.toByte() && bytes[i+1] == 0.toByte() && bytes[i+2] == 0.toByte() && bytes[i+3] == 1.toByte() -> 4
                else -> 0
            }
            if (length > 0 && i + length + 1 < bytes.size && bytes[i + length].toInt() and 31 == 7) {
                require(bytes[i + length + 1].toInt() and 255 == 66) // Baseline / constrained Baseline forbids B slices.
                found = true
            }
        }
        require(found)
    }
    fun convert(bytes: ByteArray): ByteArray {
        require(bytes.isNotEmpty())
        if (bytes.size >= 4 && bytes[0] == 0.toByte() && bytes[1] == 0.toByte() &&
            (bytes[2] == 1.toByte() || (bytes[2] == 0.toByte() && bytes[3] == 1.toByte()))) {
            types(bytes); return bytes
        }
        // Surface AVC encoders conventionally emit 4-byte AVCC lengths. Reject ambiguous formats.
        val input = ByteBuffer.wrap(bytes)
        val out = ByteArrayOutputStream()
        while (input.hasRemaining()) {
            require(input.remaining() >= 4)
            val size = input.int
            require(size > 0 && size <= input.remaining())
            out.write(byteArrayOf(0, 0, 0, 1))
            val nal = ByteArray(size); input.get(nal); out.write(nal)
        }
        return out.toByteArray().also { types(it) }
    }
    fun types(bytes: ByteArray): List<Int> {
        val starts = ArrayList<Pair<Int, Int>>()
        var i = 0
        while (i + 2 < bytes.size) {
            val length = if (bytes[i] == 0.toByte() && bytes[i+1] == 0.toByte()) {
                if (bytes[i+2] == 1.toByte()) 3
                else if (i+3 < bytes.size && bytes[i+2] == 0.toByte() && bytes[i+3] == 1.toByte()) 4 else 0
            } else 0
            if (length > 0) { starts.add(i to length); i += length } else i++
        }
        require(starts.isNotEmpty() && starts.first().first == 0)
        return starts.mapIndexed { index, (offset, length) ->
            val begin = offset + length
            val end = starts.getOrNull(index+1)?.first ?: bytes.size
            require(begin < end && (bytes[begin].toInt() and 128) == 0)
            (bytes[begin].toInt() and 31).also { require(it in 1..23) }
        }
    }
}
