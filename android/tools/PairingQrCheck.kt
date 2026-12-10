package com.ceconnection.capture

import com.google.zxing.BarcodeFormat
import com.google.zxing.BinaryBitmap
import com.google.zxing.PlanarYUVLuminanceSource
import com.google.zxing.common.HybridBinarizer
import com.google.zxing.qrcode.QRCodeReader
import com.google.zxing.qrcode.QRCodeWriter
import org.json.JSONObject
import java.io.File

/** Offline fake-data checks only. Does not open a camera, URL, socket or identity. */
fun main(args: Array<String>) {
    val text = JSONObject(File(args[0]).readText()).toString()
    val original = PairingQr.parse(text)
    check(original.host == "192.168.42.100" && original.port == 27184)
    check(!original.toString().contains(original.token))
    val invalid = mutableListOf("https://example.com", "ce://pair", "[]", "\uFEFF$text", " ".repeat(1025), "{\"a\":\"\uD800\"}")
    fun changed(key: String, value: Any) { invalid.add(JSONObject(text).put(key, value).toString()) }
    changed("version", true); changed("version", 2)
    invalid.add(text.replace("\"version\":1", "\"version\":1.0"))
    changed("port", true); changed("port", "27184"); changed("port", 1023)
    changed("certificate_sha256", original.pin.uppercase()); changed("token", original.token.lowercase())
    changed("expires_at_unix_ms", 0); changed("expires_at_unix_ms", 9007199254740992L)
    changed("host", JSONObject().put("host", original.host)); changed("extra", "unknown")
    for (host in listOf("127.0.0.1", "8.8.8.8", "0.0.0.0", "255.255.255.255", "224.0.0.1", "192.168.042.100", "localhost", "192.168.42.100:80")) changed("host", host)
    invalid.add(JSONObject(text).apply { remove("token") }.toString())
    invalid.add(text.dropLast(1) + ",\"version\":1}")
    invalid.add(text.replace("\"version\":1", "\"version\":1e999"))
    for (bad in invalid) {
        val failure = runCatching { PairingQr.parse(bad) }.exceptionOrNull()
        check(failure is IllegalArgumentException && failure.message == PairingQr.INVALID && failure.cause == null)
    }
    val size = 512
    val matrix = QRCodeWriter().encode(text, BarcodeFormat.QR_CODE, size, size)
    val image = ByteArray(size * size) { i -> if (matrix[i % size, i / size]) 0 else 255.toByte() }
    val rotated = ByteArray(image.size) { i -> image[(size - 1 - i % size) * size + i / size] }
    for (pixels in listOf(image, rotated)) {
        val source = PlanarYUVLuminanceSource(pixels, size, size, 0, 0, size, size, false)
        val decoded = QRCodeReader().decode(BinaryBitmap(HybridBinarizer(source))).text
        check(PairingQr.parse(decoded).token == original.token)
    }
    println("PAIRING_QR_PASS: golden, ${invalid.size} invalid payloads, local QR decode at 0/90 degrees; fake data only")
}
