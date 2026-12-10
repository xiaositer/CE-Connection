package com.ceconnection.capture

import java.net.InetSocketAddress
import java.net.Socket
import java.security.MessageDigest
import java.security.SecureRandom
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLSocket
import javax.net.ssl.X509TrustManager

/** Explicit user-confirmed certificate pin, never TOFU or a permissive trust manager.
 * Not connected to the Activity until the complete M1 state machine is ready.
 */
internal object PinnedTls {
    fun connect(ipv4: String, port: Int, confirmedSha256: String): SSLSocket {
        require(port in 1024..65535)
        val parts = ipv4.split('.')
        require(parts.size == 4 && parts.all {
            it.matches(Regex("0|[1-9][0-9]{0,2}")) && it.toInt() in 0..255
        })
        require(parts[0].toInt() in 1..223 && parts.last() != "255")
        require(confirmedSha256.matches(Regex("[a-fA-F0-9]{64}")))
        val expected = confirmedSha256.chunked(2).map { it.toInt(16).toByte() }.toByteArray()
        val trust = object : X509TrustManager {
            override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
            override fun checkClientTrusted(chain: Array<X509Certificate>?, authType: String?) {
                throw CertificateException("Client certificates unsupported")
            }
            override fun checkServerTrusted(chain: Array<X509Certificate>?, authType: String?) {
                val leaf = chain?.firstOrNull() ?: throw CertificateException("Missing certificate")
                leaf.checkValidity()
                if (!MessageDigest.isEqual(expected, MessageDigest.getInstance("SHA-256").digest(leaf.encoded))) {
                    throw CertificateException("Certificate pin mismatch")
                }
            }
        }
        // A fresh context for every connection avoids cross-connection TLS session reuse.
        val context = SSLContext.getInstance("TLS").apply { init(null, arrayOf(trust), SecureRandom()) }
        val raw = Socket()
        var tls: SSLSocket? = null
        try {
            raw.connect(InetSocketAddress(ipv4, port), 5000)
            tls = context.socketFactory.createSocket(raw, ipv4, port, true) as SSLSocket
            tls.enabledProtocols = tls.supportedProtocols.filter { it == "TLSv1.3" || it == "TLSv1.2" }.toTypedArray()
            tls.soTimeout = 5000
            tls.startHandshake()
            // Recheck peer identity before any caller can send HELLO/token/video.
            trust.checkServerTrusted(tls.session.peerCertificates.map { it as X509Certificate }.toTypedArray(), null)
            return tls
        } catch (failure: Exception) {
            runCatching { tls?.close() }
            runCatching { raw.close() }
            throw failure
        }
    }
}
