package com.ceconnection.capture

import org.json.JSONArray
import org.json.JSONObject
import java.nio.ByteBuffer
import java.nio.charset.CodingErrorAction

internal data class WireMessage(val type: Int, val generation: Int, val payload: ByteArray)

internal object M1Wire {
    fun header(type: Int, generation: Int, sequence: Long, size: Int): ByteArray =
        ByteBuffer.allocate(24).put("CEV2".toByteArray(Charsets.US_ASCII)).put(2).put(type.toByte())
            .putShort(0).putInt(generation).putLong(sequence).putInt(size).array()

    fun parseJson(bytes: ByteArray): JSONObject {
        require(bytes.size <= 16384)
        val text = Charsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
            .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(bytes)).toString()
        require(!text.startsWith('\uFEFF'))
        var cursor = 0
        fun whitespace() { while (cursor < text.length && text[cursor] in " \r\n\t") cursor++ }
        fun string(): String {
            require(cursor < text.length && text[cursor++] == '"')
            val result = StringBuilder()
            while (cursor < text.length) {
                val ch = text[cursor++]
                if (ch == '"') return result.toString().also { require(it.length <= 256) }
                require(ch.code >= 32)
                if (ch != '\\') result.append(ch) else {
                    require(cursor < text.length)
                    when (val escape = text[cursor++]) {
                        '"', '\\', '/' -> result.append(escape)
                        'b' -> result.append('\b')
                        'f' -> result.append('\u000c')
                        'n' -> result.append('\n')
                        'r' -> result.append('\r')
                        't' -> result.append('\t')
                        'u' -> {
                            require(cursor + 4 <= text.length)
                            val hex = text.substring(cursor, cursor + 4)
                            require(hex.matches(Regex("[0-9a-fA-F]{4}")))
                            result.append(hex.toInt(16).toChar()); cursor += 4
                        }
                        else -> error("Invalid escape")
                    }
                }
                require(result.length <= 256)
            }
            error("Unterminated string")
        }
        fun value(depth: Int): Any {
            require(depth <= 8)
            whitespace(); require(cursor < text.length)
            return when (text[cursor]) {
                '{' -> {
                    cursor++; whitespace()
                    val obj = JSONObject()
                    val keys = HashSet<String>()
                    if (cursor < text.length && text[cursor] == '}') { cursor++; return obj }
                    while (true) {
                        whitespace(); val key = string()
                        require(keys.add(key)); whitespace()
                        require(cursor < text.length && text[cursor++] == ':')
                        obj.put(key, value(depth + 1))
                        whitespace(); require(cursor < text.length)
                        val separator = text[cursor++]
                        if (separator == '}') break
                        require(separator == ',')
                    }
                    obj
                }
                '[' -> {
                    cursor++; whitespace(); val array = JSONArray()
                    if (cursor < text.length && text[cursor] == ']') { cursor++; return array }
                    while (true) {
                        require(array.length() < 16); array.put(value(depth + 1))
                        whitespace(); require(cursor < text.length)
                        val separator = text[cursor++]
                        if (separator == ']') break
                        require(separator == ',')
                    }
                    array
                }
                '"' -> string()
                't' -> { require(text.startsWith("true", cursor)); cursor += 4; true }
                'f' -> { require(text.startsWith("false", cursor)); cursor += 5; false }
                'n' -> { require(text.startsWith("null", cursor)); cursor += 4; JSONObject.NULL }
                else -> {
                    val start = cursor
                    while (cursor < text.length && text[cursor] in "-+0123456789.eE") cursor++
                    val raw = text.substring(start, cursor)
                    require(raw.matches(Regex("-?(0|[1-9][0-9]*)(\\.[0-9]+)?([eE][+-]?[0-9]+)?")))
                    if (raw.contains('.') || raw.contains('e', true)) raw.toDouble().also { require(it.isFinite()) }
                    else raw.toLong()
                }
            }
        }
        val result = value(0) as? JSONObject ?: error("Object required")
        whitespace(); require(cursor == text.length)
        return result
    }

    fun integer(json: JSONObject, key: String, min: Long, max: Long): Int {
        val value = json.get(key)
        require(value is Long && value in min..max)
        return value.toInt()
    }
    fun uuid(json: JSONObject, key: String): String = json.getString(key).also {
        require(java.util.UUID.fromString(it).toString() == it)
    }
    fun emptyArray(json: JSONObject, key: String) { require(json.getJSONArray(key).length() == 0) }
    fun falseValue(json: JSONObject, key: String) { require(json.get(key) == false) }
}
