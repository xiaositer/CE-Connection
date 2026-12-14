package com.ceconnection.aoa

import java.io.Closeable
import java.io.EOFException
import java.io.InterruptedIOException
import java.nio.ByteBuffer
import java.security.SecureRandom
import java.security.cert.X509Certificate
import java.util.ArrayDeque
import javax.net.ssl.*

/** Single SSLEngine owner. Engine locks are never held across USB I/O or caller waits. */
internal class UsbTls(private val usb: AccessoryIo, private val pin: String) : Closeable {
    private val engine: SSLEngine
    private val lock = Object()
    // Accessory drivers can block in read even after poll. Never put that syscall
    // on the SSLEngine owner. One outstanding read, one bounded handoff.
    private var encrypted: ByteArray? = null
    private var readRequested = false
    private fun readUsb() {
        val buffer = ByteArray(16384)
        try {
            while (!closed) {
                synchronized(lock) {
                    while (!readRequested && !closed) lock.wait()
                    if (closed) return
                }
                val count = usb.read(buffer)
                if (count == 0) continue
                synchronized(lock) {
                    if (closed) return
                    encrypted = buffer.copyOf(count)
                    readRequested = false
                    lock.notifyAll()
                }
            }
        } catch (_: Exception) { close() }
    }
    private val inbound = ArrayDeque<ByteArray>()
    private var inboundBytes = 0
    private var inputOffset = 0
    private var outbound: ByteBuffer? = null
    private var failure = false
    @Volatile private var closed = false
    @Volatile private var ready = false
    init {
        val trust = object : X509TrustManager {
            override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
            override fun checkClientTrusted(chain: Array<X509Certificate>?, authType: String?) { throw java.security.cert.CertificateException() }
            override fun checkServerTrusted(chain: Array<X509Certificate>?, authType: String?) {
                val leaf = chain?.firstOrNull() ?: throw java.security.cert.CertificateException()
                leaf.checkValidity()
                if (!Pairing.matches(pin, leaf.encoded)) throw java.security.cert.CertificateException()
            }
        }
        // Fresh context per explicit pairing: no resumable session is retained between connections.
        engine = SSLContext.getInstance("TLS").apply { init(null, arrayOf(trust), SecureRandom()) }.createSSLEngine().apply {
            useClientMode = true
            enabledProtocols = supportedProtocols.filter { it == "TLSv1.3" || it == "TLSv1.2" }.toTypedArray()
            require(enabledProtocols.isNotEmpty())
        }
        require(android.net.ssl.SSLEngines.isSupportedEngine(engine))
        android.net.ssl.SSLEngines.setUseSessionTickets(engine, false)
        Thread({ readUsb() }, "ce-v3-usb-reader").start()
        Thread({ pump() }, "ce-v3-tls-pump").start()
    }
    fun awaitReady() {
        val end = System.nanoTime() + 5_000_000_000L
        synchronized(lock) {
            while (!ready && !closed) waitUntil(end)
            check(ready && !closed && !failure)
        }
    }
    private fun waitUntil(end: Long) {
        val left = end - System.nanoTime()
        if (left <= 0) throw InterruptedIOException("TLS_DEADLINE")
        lock.wait((left / 1_000_000).coerceIn(1, 100))
    }
    fun readExact(size: Int): ByteArray {
        require(size in 1..4194304)
        val bytes = ByteArray(size)
        val end = System.nanoTime() + 5_000_000_000L
        var at = 0
        synchronized(lock) {
            while (at < size) {
                while (inbound.isEmpty() && !closed) waitUntil(end)
                if (closed) throw EOFException()
                val front = inbound.first
                val n = minOf(size - at, front.size - inputOffset)
                front.copyInto(bytes, at, inputOffset, inputOffset + n)
                at += n; inputOffset += n; inboundBytes -= n
                if (inputOffset == front.size) { inbound.removeFirst(); inputOffset = 0 }
                lock.notifyAll()
            }
        }
        return bytes
    }
    /** One protocol writer only; caller's watchdog also bounds the whole message. */
    fun write(bytes: ByteArray) {
        check(ready)
        var offset = 0
        val end = System.nanoTime() + 2_000_000_000L
        while (offset < bytes.size) {
            val n = minOf(16384, bytes.size - offset)
            synchronized(lock) {
                while (outbound != null && !closed) waitUntil(end)
                check(!closed)
                outbound = ByteBuffer.wrap(bytes.copyOfRange(offset, offset + n))
                lock.notifyAll()
                while (outbound != null && !closed) waitUntil(end)
                check(!closed)
            }
            offset += n
        }
    }
    private fun pump() {
        val netIn = ByteBuffer.allocate(256 * 1024)
        val netOut = ByteBuffer.allocate(256 * 1024)
        val plain = ByteBuffer.allocate(64 * 1024)

        val writeBuffer = ByteArray(16384)
        val empty = ByteBuffer.allocate(0)
        val handshakeEnd = System.nanoTime() + 5_000_000_000L
        fun sendOutput() {
            netOut.flip()
            while (netOut.hasRemaining()) {
                val n = minOf(netOut.remaining(), writeBuffer.size)
                netOut.get(writeBuffer, 0, n); usb.write(writeBuffer, n)
            }
            netOut.clear()
        }
        fun receiveInput() {
            require(netIn.remaining() >= 16384)
            synchronized(lock) {
                if (encrypted == null && !closed) {
                    readRequested = true
                    lock.notifyAll()
                    if (!ready || outbound == null) lock.wait(50)
                }
                encrypted?.let { netIn.put(it) }
                encrypted = null
            }
        }
        fun unwrap(): Boolean {
            plain.clear(); netIn.flip()
            val result = engine.unwrap(netIn, plain)
            netIn.compact()
            when (result.status) {
                SSLEngineResult.Status.CLOSED -> throw EOFException()
                SSLEngineResult.Status.BUFFER_OVERFLOW -> error("TLS_PLAIN_LIMIT")
                else -> Unit
            }
            if (plain.position() > 0) {
                plain.flip(); val chunk = ByteArray(plain.remaining()); plain.get(chunk)
                synchronized(lock) {
                    require(inboundBytes + chunk.size <= 256 * 1024)
                    inbound.add(chunk); inboundBytes += chunk.size; lock.notifyAll()
                }
            }
            return result.bytesConsumed() > 0 || result.bytesProduced() > 0
        }
        try {
            engine.beginHandshake()
            while (!closed) {
                if (!ready && System.nanoTime() >= handshakeEnd) throw InterruptedIOException("TLS_HANDSHAKE")
                when (engine.handshakeStatus) {
                    SSLEngineResult.HandshakeStatus.NEED_TASK -> {
                        while (true) { val task = engine.delegatedTask ?: break; task.run() }
                    }
                    SSLEngineResult.HandshakeStatus.NEED_WRAP -> {
                        netOut.clear(); val r = engine.wrap(empty, netOut)
                        check(r.status == SSLEngineResult.Status.OK); sendOutput()
                    }
                    SSLEngineResult.HandshakeStatus.NEED_UNWRAP -> {
                        if (netIn.position() == 0 || !unwrap()) receiveInput()
                    }
                    else -> {
                        if (engine.handshakeStatus.name == "NEED_UNWRAP_AGAIN") { unwrap(); continue }
                        if (!ready) {
                            // Check again before permitting HELLO/AUTH, including providers' resumed-session paths.
                            val leaf = engine.session.peerCertificates.first() as X509Certificate
                            leaf.checkValidity()
                            require(Pairing.matches(pin, leaf.encoded))
                            require(engine.session.protocol in setOf("TLSv1.3", "TLSv1.2"))
                            synchronized(lock) { ready = true; lock.notifyAll() }
                        }
                        val pending = synchronized(lock) { outbound }
                        if (pending != null) {
                            netOut.clear(); val r = engine.wrap(pending, netOut)
                            check(r.status == SSLEngineResult.Status.OK); sendOutput()
                            if (!pending.hasRemaining()) synchronized(lock) { outbound = null; lock.notifyAll() }
                        }
                        val room = synchronized(lock) { inboundBytes <= 192 * 1024 }
                        if (room) {
                            if (netIn.position() == 0 || !unwrap()) receiveInput()
                        } else synchronized(lock) { lock.wait(10) }
                    }
                }
            }
        } catch (_: Exception) {
            synchronized(lock) { failure = true }
        } finally { close() }
    }
    override fun close() {
        closed = true
        usb.close()
        synchronized(lock) { inbound.clear(); inboundBytes = 0; outbound = null; lock.notifyAll() }
    }
}
