package com.ceconnection.capture

import android.os.Handler
import android.os.Looper
import org.json.JSONArray
import org.json.JSONObject
import java.nio.ByteBuffer
import java.util.ArrayDeque
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import javax.net.ssl.SSLSocket
import java.io.EOFException
import java.net.SocketTimeoutException

internal data class CaptureOptions(val maxSize: Int, val fps: Int, val bitRate: Int)

/** One pairing, one capture; no reconnect, cached credentials or control support. */
internal class M1Client(private val instanceId: String, private val event: (String) -> Unit,
    private val dispatch: ((() -> Unit) -> Unit) = { Handler(Looper.getMainLooper()).post(it) }) {
    private fun post(action: () -> Unit) = dispatch(action)
    private val lock = Object()
    private val controls = ArrayDeque<WireMessage>()
    private val video = ArrayDeque<WireMessage>()
    private val timer = Executors.newSingleThreadScheduledExecutor()
    @Volatile private var socket: SSLSocket? = null
    @Volatile private var closed = false
    @Volatile private var authenticated = false
    @Volatile private var lastRead = System.nanoTime()
    @Volatile private var writeStarted = 0L
    @Volatile var sessionId = ""; private set
    @Volatile var options: CaptureOptions? = null; private set
    @Volatile private var stopping = false
    @Volatile private var state = "paired"
    private var inSequence = 0L
    private var outSequence = 0L
    private var queuedBytes = 0
    private var waitingIdr = true
    private var config: WireMessage? = null
    private var pingId = 0L
    @Volatile private var readPhase = "connect"
    private var sentFrames = 0L
    private var sentConfigs = 0L
    @Volatile private var writerPhase = "idle"
    @Volatile private var pingRx = 0L
    @Volatile private var pongRx = 0L
    @Volatile private var pingTx = 0L
    @Volatile private var pongTx = 0L
    private fun diagnose(code: String) {
        // All values are internal enums/counters; no exception text or peer payloads.
        val queued = synchronized(lock) { controls.size to video.size }
        val started = writeStarted
        val writeMs = if (started == 0L) 0L else (System.nanoTime() - started) / 1_000_000
        runCatching { android.util.Log.i("CECapture", "code=$code phase=$readPhase writer=$writerPhase write_ms=$writeMs control_q=${queued.first} video_q=${queued.second} ping_rx=$pingRx pong_rx=$pongRx ping_tx=$pingTx pong_tx=$pongTx tx_config=$sentConfigs tx_frame=$sentFrames gen=1") }
    }
    @Volatile private var releaseSent = false
    val canAuthorize: Boolean get() = !closed && !stopping && state == "awaiting_projection"
    var onStop: ((String) -> Unit)? = null
    var onKeyframe: (() -> Unit)? = null
    private fun notify(text: String) { post { event(text) } }

    fun connect(ip: String, port: Int, pin: String, token: String) {
        require(token.matches(Regex("[A-Z2-7]{26}")))
        val startedAt = System.nanoTime()
        timer.scheduleWithFixedDelay({
            if (!closed) {
                val now = System.nanoTime()
                if (!authenticated && now - startedAt > 15_000_000_000L) fail("N_AUTH_TIMEOUT")
                else if (writeStarted != 0L && now - writeStarted > 2_000_000_000L) fail("N_WRITE_TIMEOUT")
            }
        }, 100, 100, TimeUnit.MILLISECONDS)
        Thread({
            try {
                val tls = PinnedTls.connect(ip, port, pin)
                if (closed) { tls.close(); return@Thread }
                socket = tls
                writeDirect(1, JSONObject().put("versions", JSONArray().put("2.0"))
                    .put("app_version", "0.3.1-M1").put("app_instance_id", instanceId)
                    .put("codecs", JSONArray().put("h264_annexb")).put("control_capabilities", JSONArray()).put("audio", false))
                val hello = readMessage(2)
                require(hello.getString("version") == "2.0" && hello.getString("auth_method") == "one_time_token")
                M1Wire.uuid(hello, "server_id")
                require(M1Wire.integer(hello, "max_json_bytes", 16384, 16384) == 16384)
                M1Wire.integer(hello, "max_video_bytes", 4194304, 4194304)
                M1Wire.integer(hello, "heartbeat_ms", 2000, 2000)
                writeDirect(3, JSONObject().put("token", token).put("app_instance_id", instanceId))
                val auth = readMessage()
                if (lastType == 14) {
                    close(); notify("配对未成功，二维码可能已过期或已使用，请在电脑刷新后重新扫码")
                    return@Thread
                }
                require(lastType == 4)
                sessionId = M1Wire.uuid(auth, "session_id")
                require(auth.getString("mode") == "view_only")
                M1Wire.emptyArray(auth, "control_capabilities")
                authenticated = true
                Thread({ writer() }, "ce-m1-writer").start()
                status("paired", false, "none")
                notify("已配对，等待电脑开始请求")
                timer.scheduleWithFixedDelay({
                    if (!closed) {
                        val now = System.nanoTime()
                        if (now - lastRead > 6_000_000_000L) fail("N_HEARTBEAT_TIMEOUT")
                        else if (writeStarted != 0L && now - writeStarted > 2_000_000_000L) fail("N_WRITE_TIMEOUT")
                        else if (authenticated && !stopping) sendJson(10, session().put("ping_id", pingId++ and 0xffffffffL))
                    }
                }, 1, 2, TimeUnit.SECONDS)
                while (!closed) receive()
            } catch (error: Exception) {
                fail(when (error) {
                    is SocketTimeoutException -> "N_READ_TIMEOUT"
                    is EOFException -> "N_PEER_EOF"
                    is javax.net.ssl.SSLException -> "N_TLS"
                    else -> "N_READ_OR_PROTOCOL"
                })
            }
        }, "ce-m1-reader").start()
    }

    private fun session() = JSONObject().put("session_id", sessionId)
    fun status(next: String, granted: Boolean, reason: String) {
        state = next
        sendJson(5, session().put("state", next).put("projection_granted", granted)
            .put("accessibility_enabled", false).put("user_control_enabled", false)
            .put("control_capabilities", JSONArray()).put("reason", reason))
    }
    private fun sendJson(type: Int, value: JSONObject) {
        synchronized(lock) {
            if (closed) return
            if (controls.size >= 32) { fail("N_CONTROL_QUEUE_LIMIT"); return }
            controls.add(WireMessage(type, 0, value.toString().toByteArray(Charsets.UTF_8)))
            lock.notifyAll()
        }
    }
    fun configure(json: JSONObject) {
        synchronized(lock) {
            check(!stopping)
            config = WireMessage(7, 1, json.put("session_id", sessionId).toString().toByteArray(Charsets.UTF_8))
            video.clear(); queuedBytes = 0; waitingIdr = true
            video.add(config!!)
            lock.notifyAll()
        }
    }
    fun frame(pts: Long, idr: Boolean, data: ByteArray) {
        if (closed || stopping) return
        require(pts >= 0 && data.isNotEmpty() && data.size <= 4194304 - 9)
        synchronized(lock) {
            if (config == null) return
            if (video.count { it.type == 8 } >= 3 || queuedBytes + data.size + 9 > 8 * 1024 * 1024) {
                video.clear(); queuedBytes = 0; waitingIdr = true
                video.add(config!!)
                post { onKeyframe?.invoke() }
            }
            if (waitingIdr && !idr) return
            waitingIdr = false
            val payload = ByteBuffer.allocate(data.size + 9).putLong(pts).put(if (idr) 1.toByte() else 0.toByte()).put(data).array()
            video.add(WireMessage(8, 1, payload)); queuedBytes += payload.size; lock.notifyAll()
        }
    }
    private fun writer() {
        try {
            while (!closed) {
                val message = synchronized(lock) {
                    while (!closed && controls.isEmpty() && video.isEmpty()) lock.wait()
                    if (closed) return
                    if (controls.isNotEmpty()) controls.removeFirst() else video.removeFirst().also {
                        if (it.type == 8) queuedBytes -= it.payload.size
                    }
                }
                writeStarted = System.nanoTime()
                writerPhase = "get_stream"
                val stream = socket!!.outputStream
                check(outSequence < Long.MAX_VALUE)
                writerPhase = "write_header"
                stream.write(M1Wire.header(message.type, message.generation, outSequence++, message.payload.size))
                writerPhase = "write_body"
                stream.write(message.payload)
                writerPhase = "flush"
                stream.flush()
                if (message.type == 10) pingTx++
                if (message.type == 11) pongTx++
                if (message.type == 7) { sentConfigs++; diagnose("N_CONFIG_SENT") }
                if (message.type == 8) { sentFrames++; if (sentFrames == 1L) diagnose("N_FIRST_FRAME_SENT") }
                writeStarted = 0L
                writerPhase = "idle"
            }
        } catch (_: Exception) { fail("N_WRITE") }
    }
    private fun writeDirect(type: Int, json: JSONObject) {
        val bytes = json.toString().toByteArray(Charsets.UTF_8)
        writeStarted = System.nanoTime()
        socket!!.outputStream.apply { write(M1Wire.header(type, 0, outSequence++, bytes.size)); write(bytes); flush() }
        writeStarted = 0
    }
    private fun exact(size: Int): ByteArray {
        val data = ByteArray(size)
        val deadline = System.nanoTime() + 5_000_000_000L
        var offset = 0
        while (offset < size) {
            val remaining = deadline - System.nanoTime()
            require(remaining > 0)
            socket!!.soTimeout = (remaining / 1_000_000).coerceAtLeast(1).toInt()
            val count = socket!!.inputStream.read(data, offset, size - offset)
            if (count < 0) throw EOFException()
            check(count > 0); offset += count
        }
        return data
    }
    private var lastType = 0
    private fun readMessage(expected: Int? = null): JSONObject {
        readPhase = "read_header"
        val header = ByteBuffer.wrap(exact(24))
        readPhase = "validate_header"
        require(header.int == 0x43455632 && header.get().toInt() == 2)
        val type = header.get().toInt() and 255
        require(type in setOf(2, 4, 5, 6, 9, 10, 11, 12, 13, 14))
        require(header.short.toInt() == 0)
        val generation = header.int
        require(generation == if (type == 9) 1 else 0)
        require(header.long == inSequence++ && inSequence > 0)
        val size = header.int
        require(size in 2..16384 && (expected == null || type == expected))
        readPhase = "read_body"
        val body = exact(size)
        readPhase = "validate_json"
        val json = M1Wire.parseJson(body)
        lastType = type; lastRead = System.nanoTime()
        if (authenticated && type != 14) require(json.getString("session_id") == sessionId)
        return json
    }
    private fun receive() {
        val json = readMessage()
        readPhase = "dispatch_" + lastType
        when (lastType) {
            6 -> {
                check(options == null && !stopping)
                require(json.getString("codec") == "h264_annexb" && json.getString("capture_mode") == "full_display")
                M1Wire.falseValue(json, "audio"); M1Wire.emptyArray(json, "requested_controls")
                options = CaptureOptions(M1Wire.integer(json, "max_size", 256, 1920), M1Wire.integer(json, "max_fps", 1, 60), M1Wire.integer(json, "bit_rate", 100000, 20000000))
                status("awaiting_projection", false, "none")
                notify("电脑已请求投屏，请点击屏幕授权")
            }
            9 -> { check(state == "streaming"); require(json.getString("reason") in setOf("startup", "backpressure", "decode_error")); post { onKeyframe?.invoke() } }
            10 -> { val id = json.get("ping_id"); require(id is Long && id in 0..0xffffffffL); pingRx++; sendJson(11, session().put("ping_id", id)) }
            11 -> { val id = json.get("ping_id"); require(id is Long && id in 0..0xffffffffL); pongRx++ }
            12 -> { require(json.getString("reason") in setOf("user", "projection_revoked", "locked", "network", "error")); stopping = true; clearVideo(); post { onStop?.invoke("user") ?: released("user", true) } }
            13 -> {
                check(stopping)
                require(json.get("resources_released") == true)
                require(json.getString("reason") in setOf("user", "projection_revoked", "locked", "network", "error"))
                close()
            }
            14 -> {
                val code = json.optString("code")
                val known = setOf("version", "auth", "expired", "busy", "bad_frame", "bad_state", "limit", "unsupported", "codec", "timeout", "internal")
                fail(if (code in known) "N_REMOTE_" + code.uppercase(java.util.Locale.ROOT) else "N_REMOTE_UNKNOWN")
            }
            // PC cannot authoritatively report phone permission/status.
            else -> error("Unexpected message")
        }
    }
    private fun clearVideo() { synchronized(lock) { video.clear(); queuedBytes = 0 } }
    fun stop(reason: String) {
        if (closed || stopping) return
        if (!authenticated) { close(); return }
        stopping = true; clearVideo()
        synchronized(lock) {
            controls.clear()
            sendJson(12, session().put("reason", reason))
        }
    }
    fun released(reason: String, remote: Boolean = false) {
        if (closed || releaseSent) return
        if (!authenticated) { close(); return }
        releaseSent = true
        clearVideo()
        if (!remote) stop(reason)
        sendJson(13, session().put("reason", reason).put("resources_released", true))
        runCatching { timer.schedule({ close() }, 2500, TimeUnit.MILLISECONDS) }
    }
    private fun fail(code: String) {
        if (closed) return
        diagnose(code)
        close(); post { onStop?.invoke("network") }; notify("连接已结束（$code），请重新扫码配对")
    }
    fun close() {
        if (closed) return
        closed = true
        runCatching { socket?.close() }
        timer.shutdownNow()
        synchronized(lock) { controls.clear(); video.clear(); lock.notifyAll() }
    }
}

internal object ActiveConnection { var client: M1Client? = null }
