package com.ceconnection.aoa

import android.os.Handler
import android.os.Looper
import org.json.JSONArray
import org.json.JSONObject
import java.nio.ByteBuffer
import java.util.ArrayDeque
import java.util.concurrent.ScheduledThreadPoolExecutor
import java.util.concurrent.ScheduledFuture
import java.util.concurrent.TimeUnit

import java.io.EOFException
import java.net.SocketTimeoutException

internal data class CaptureOptions(val maxSize: Int, val fps: Int, val bitRate: Int)

/** One pairing and one projection; bounded video, heartbeats and explicit per-session HID permission. */
internal class AoaClient(private val instanceId: String, private val event: (String) -> Unit,
    private val scanned: Boolean = false,
    private val unlocked: () -> Boolean = { false },
    private val dispatch: ((() -> Unit) -> Unit) = { Handler(Looper.getMainLooper()).post(it) }) {
    private fun post(action: () -> Unit) = dispatch(action)
    private val lock = Object()
    private val controls = ArrayDeque<WireMessage>()
    private val video = ArrayDeque<WireMessage>()
    private val timer = ScheduledThreadPoolExecutor(1).apply { removeOnCancelPolicy = true }
    @Volatile private var socket: UsbTls? = null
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
    private val quality = PhoneQuality()
    private val pressure = QueuePressure()
    @Volatile var chartVersion = 0
        private set
    private var chartId = 0L
    @Volatile private var chart: Map<String, Long>? = null
    fun startChart(): Long = synchronized(lock) {
        if (!authenticated || !isStreaming) return@synchronized 0L
        ++chartId
    }
    fun markChart(id: Long, step: Int, ms: Long) {
        if (chartVersion > 0 && id == chartId) chart = mapOf("v" to chartVersion.toLong(), "id" to id, "step" to step.toLong(), "ms" to ms)
    }
    private var waitingIdr = true
    private var config: WireMessage? = null
    private var pingId = 0L
    private val pingSent = java.util.concurrent.atomic.AtomicReference<Pair<Long, Long>?>(null)
    @Volatile private var rttMs = -1L
    @Volatile private var controlMs = -1L
    @Volatile private var controlDepth = 0
    @Volatile private var idrBytes = 0
    @Volatile private var idrWait = -1L
    @Volatile private var idrWrite = -1L
    @Volatile private var superseded = 0L
    @Volatile private var overflow = 0L
    @Volatile private var skipped = 0L
    @Volatile private var terminal: String? = null
    fun summary() = (terminal ?: liveSummary()) + if (socket?.readerTimeout == true) "\n读线程退出超时" else ""
    private fun liveSummary() = (socket?.summary() ?: "等待 TLS") +
        "\nIDR ${idrBytes}B 请求等待/发送 $idrWait/$idrWrite ms" +
        "\n心跳 RTT ${rttMs}ms 控制队列 $controlDepth 等待 ${controlMs}ms" +
        "\n丢帧 替换/溢出/等待 $superseded/$overflow/$skipped"
    private val sync = SyncRecovery()
    private var wake: ScheduledFuture<*>? = null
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
        runCatching { android.util.Log.i("CEAoaV3", "code=$code phase=$readPhase writer=$writerPhase write_ms=$writeMs control_q=${queued.first} video_q=${queued.second} ping_rx=$pingRx pong_rx=$pongRx ping_tx=$pingTx pong_tx=$pongTx tx_config=$sentConfigs tx_frame=$sentFrames gen=1") }
    }
    @Volatile private var releaseSent = false
    val isClosed: Boolean get() = closed
    val isStreaming: Boolean get() = !closed && !stopping && state == "streaming" && projectionGranted
    val canAuthorize: Boolean get() = !closed && !stopping && state == "awaiting_projection"
    @Volatile var onStop: ((String) -> Unit)? = null
    @Volatile var onProjectionRequest: (() -> Unit)? = null
    @Volatile var onKeyframe: ((Long) -> Boolean)? = null
    private fun notify(text: String) { post { event(text) } }

    fun connect(usb: AccessoryIo, pin: String, channel: String, token: String) {
        require(token.matches(Regex("[A-Z2-7]{26}")))
        if (closed) { usb.close(); return }
        var authToken: String? = token
        val startedAt = System.nanoTime()
        timer.scheduleWithFixedDelay({
            if (!closed) {
                val now = System.nanoTime()
                if (!authenticated && now - startedAt > 15_000_000_000L) fail("N_AUTH_TIMEOUT")
                else if (writeStarted != 0L && now - writeStarted > 2_000_000_000L) fail("N_WRITE_TIMEOUT")
                if (authenticated && !stopping) maintainSync(now)
            }
        }, 100, 100, TimeUnit.MILLISECONDS)
        Thread({
            try {
                if (closed) { usb.close(); return@Thread }
                val tls = UsbTls(usb, pin)
                socket = tls
                if (closed) { tls.close(); return@Thread }
                tls.awaitReady()
                if (closed) { tls.close(); return@Thread }
                writeDirect(1, JSONObject().put("versions", JSONArray().put("3.0-AOA-M1"))
                    .put("app_version", "0.1.20-AOA").put("app_instance_id", instanceId).put("channel_id", channel)
                    .put("chart_v", 2)
                    .put("control_v", 1).apply { if (scanned) put("scan_control_v", 1) }
                    .put("codecs", JSONArray().put("h264_annexb")).put("control_capabilities", capabilities()).put("audio", false))
                val hello = readMessage(2)
                require(hello.getString("version") == "3.0-AOA-M1" && hello.getString("auth_method") == "one_time_token")
                V3Wire.uuid(hello, "server_id")
                require(V3Wire.integer(hello, "max_json_bytes", 16384, 16384) == 16384)
                V3Wire.integer(hello, "max_video_bytes", 4194304, 4194304)
                V3Wire.integer(hello, "heartbeat_ms", 2000, 2000)
                pressure.extended = hello.opt("queue_v") in listOf<Any>(1, 1L)
                numberedControl = hello.opt("control_v") in listOf<Any>(1, 1L)
                chartVersion = when (hello.opt("chart_v")) {
                    1, 1L -> 1
                    2, 2L -> 2
                    else -> 0
                }
                writeDirect(3, JSONObject().put("token", checkNotNull(authToken)).put("app_instance_id", instanceId))
                authToken = null
                val auth = readMessage()
                if (lastType == 14) {
                    close(); notify("配对未成功，二维码可能已过期或已使用，请在电脑刷新后重新扫码")
                    return@Thread
                }
                require(lastType == 4)
                sessionId = V3Wire.uuid(auth, "session_id")

                val caps = auth.getJSONArray("control_capabilities"); require(caps.length() <= 2)
                negotiated = (0 until caps.length()).map { caps.getString(it) }.toSet()
                require(negotiated.all { it in setOf("aoa_keyboard", "aoa_mouse") })
                authenticated = true
                Thread({ writer() }, "ce-v3-writer").start()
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
                authToken = null
                fail(when (error) {
                    is SocketTimeoutException -> "N_READ_TIMEOUT"
                    is EOFException -> "N_PEER_EOF"
                    is javax.net.ssl.SSLException -> "N_TLS"
                    else -> "N_READ_OR_PROTOCOL"
                })
            }
        }, "ce-v3-reader").start()
    }

    @Volatile private var negotiated: Set<String> = emptySet()
    @Volatile private var projectionGranted = false
    @Volatile private var controlGranted = false
    @Volatile private var pendingControl: Any? = null
    private var numberedControl = false
    private var controlId = 0
    private var scanRevoked = false
    fun revokeScanControl() = synchronized(lock) {
        scanRevoked = true
        control(false, "user")
    }
    val controlActive get() = controlGranted && isStreaming
    private fun capabilities() = JSONArray().put("aoa_keyboard").put("aoa_mouse")
    fun activeGrant(): Int = synchronized(lock) { if (controlActive) controlId else 0 }
    @Volatile var touchMode = false
        private set
    private fun controlMessage() = session().apply { if (touchMode) put("touch_v", 1) }
    private var auto: HidAuto? = null
    @Volatile var onAutoChallenge: (() -> Unit)? = null
    fun supportsAuto(id: Int): Boolean = synchronized(lock) {
        id > 0 && activeGrant() == id && auto != null && negotiated.containsAll(listOf("aoa_keyboard", "aoa_mouse"))
    }
    fun pulse(id: Int, step: Int, skip: Int): Int = synchronized(lock) {
        if (!supportsAuto(id)) return@synchronized -1
        val test = checkNotNull(auto)
        val nonce = test.pulse(step, skip)
        val data = JSONObject().put("v", 2).put("id", id).put("step", step).put("skip", skip)
            .put("seq", test.seq).put("nonce", nonce)
        sendJson(16, controlMessage().put("enabled", true).put("reason", "user")
            .put("control_id", id).put("hid_auto", data))
        nonce
    }
    fun markManual(id: Int) = synchronized(lock) {
        if (!touchMode || !supportsAuto(id)) return@synchronized false
        sendJson(16, controlMessage().put("enabled", true).put("reason", "user")
            .put("control_id", id).put("touch_diag_start", 1))
        true
    }
    fun endCheck(id: Int, report: HidReport, cause: Int, diag: TouchDiag? = null) = synchronized(lock) {
        if (id > 0 && activeGrant() == id) control(false, "user",
            diagnostics = if (touchMode && diag != null) JSONObject(diag.summary(report.errorBp.max())) else null,
            summary = if (diag?.manual == true) null else
            JSONObject().put("v",2).put("steps",report.passed).put("result",report.result(cause))
                .put("cause", cause).put("items",JSONArray(report.items.toList())).put("ms", JSONArray(report.ms.toList()))
                .apply { if (touchMode) put("error_bp", JSONArray(report.errorBp.toList())) })
    }
    fun control(enabled: Boolean, reason: String, ticket: Any? = null, summary: JSONObject? = null, diagnostics: JSONObject? = null): Unit = synchronized(lock) {
        if ((enabled || ticket != null) && (ticket == null || ticket !== pendingControl)) return@synchronized
        if (!authenticated || closed) { controlGranted = false; return }
        val grant = enabled && scanned && !scanRevoked && isStreaming && negotiated.isNotEmpty() &&
            ActiveConnection.client === this && unlocked()
        if (!grant) {
            auto = null
            controls.removeAll { it.autoPulse }
        }
        controlGranted = grant
        pendingControl = null
        sendJson(16, controlMessage().put("enabled", grant).put("reason", if (grant) "user" else reason)
            .put("control_id", controlId).put("hid_test", summary).put("touch_diag", diagnostics))
        status(state, projectionGranted, "none")
    }
    private fun session() = JSONObject().put("session_id", sessionId)
    fun status(next: String, granted: Boolean, reason: String) {
        state = next
        projectionGranted = granted
        if (!granted) { controlGranted = false; pendingControl = null }
        sendJson(5, session().put("state", next).put("projection_granted", granted)
            .put("accessibility_enabled", false).put("user_control_enabled", controlGranted)
            .put("control_capabilities", JSONArray(negotiated.toList())).put("reason", reason))
    }
    private fun sendJson(type: Int, value: JSONObject) {
        synchronized(lock) {
            if (closed) return
            if (controls.size >= 32) { fail("N_CONTROL_QUEUE_LIMIT"); return }
            if (authenticated && (type == 11 || type == 12 || type == 13)) {
                value.put("phone_quality", JSONObject(quality.snapshot(superseded, overflow, skipped)))
                if (pressure.extended) value.put("phone_pressure", JSONObject(pressure.snapshot()))
                if (pressure.extended) value.put("phone_sync", JSONObject(sync.snapshot()))
                chart?.let { value.put("chart", JSONObject(it)) }
            }
            controls.add(WireMessage(type, 0, value.toString().toByteArray(Charsets.UTF_8),
                if (type == 10) value.getLong("ping_id") else -1L, autoPulse = type == 16 && value.has("hid_auto")))
            controlDepth = controls.size
            lock.notifyAll()
        }
    }
    fun configure(json: JSONObject) {
        synchronized(lock) {
            check(!stopping)
            val next = WireMessage(7, 1, json.put("session_id", sessionId).toString().toByteArray(Charsets.UTF_8))
            require(config == null || config!!.payload.contentEquals(next.payload))
            config = next
            quality.configured()
            video.clear(); queuedBytes = 0; waitingIdr = true
            video.add(config!!)
            requestSync()
            lock.notifyAll()
        }
    }
    fun frame(pts: Long, idr: Boolean, data: ByteArray, callbackNs: Long = System.nanoTime()) {
        if (closed || stopping) return
        require(pts >= 0 && data.isNotEmpty() && data.size <= 4194304 - 9)
        val expired = synchronized(lock) {
            if (closed || stopping || config == null) return
            quality.output(pts, callbackNs)
            val now = System.nanoTime()
            if (sync.expired(now)) return@synchronized true
            // A new IDR supersedes queued pictures, but never discard a pending CONFIG.
            if (idr) {
                superseded += video.count { it.type == 8 }
                if (video.removeAll { it.type == 8 }) queuedBytes = 0
            }
            val depth = video.count { it.type == 8 }
            if (!idr) checkPressure(depth, data.size + 9)
            if (waitingIdr && !idr) { skipped++; return }
            waitingIdr = false
            if (idr) {
                idrBytes = data.size
                sync.idr(now)?.let { idrWait = it / 1_000_000 }
                wake?.cancel(false); wake = null
            }
            val payload = ByteBuffer.allocate(data.size + 9).putLong(pts).put(if (idr) 1.toByte() else 0.toByte()).put(data).array()
            video.add(WireMessage(8, 1, payload)); queuedBytes += payload.size; lock.notifyAll()
            quality.queued(depth + 1, queuedBytes)
            false
        }
        if (expired) fail("N_IDR_TIMEOUT")
    }
    private fun checkPressure(depth: Int, incoming: Int) {
        val first = video.firstOrNull { it.type == 8 } ?: return
        if (!pressure.resetNeeded(depth, queuedBytes, incoming, System.nanoTime() - first.queuedAt)) return
        overflow += depth
        video.removeAll { it.type == 8 } // keep the pending CONFIG, never enqueue a duplicate
        queuedBytes = 0
        waitingIdr = true
        sync.request(System.nanoTime(), localLoss = true)
        armLocalWake()
    }
    private fun requestSync() { synchronized(lock) { sync.request(System.nanoTime()) } }
    private fun armLocalWake() {
        if (closed || stopping || wake != null || onKeyframe == null) return
        val delay = sync.localWake(System.nanoTime()) ?: return
        lateinit var scheduled: ScheduledFuture<*>
        scheduled = timer.schedule({
            synchronized(lock) {
                if (wake !== scheduled) return@schedule
                wake = null
            }
            maintainSync(System.nanoTime())
        }, delay, TimeUnit.NANOSECONDS)
        wake = scheduled
    }
    private fun maintainSync(now: Long) {
        synchronized(lock) {
            if (closed || stopping) return
            if (!sync.expired(now)) {
                val postRequest = onKeyframe ?: return
                val ticket = sync.reserve(now)
                if (ticket == null) { armLocalWake(); return }
                if (postRequest(ticket)) return // Handler.post only, never codec I/O under lock.
            }
        }
        fail(if (synchronized(lock) { sync.expired(now) }) "N_IDR_TIMEOUT" else "N_SYNC_REQUEST")
    }
    fun claimSync(ticket: Long): Boolean = synchronized(lock) {
        if (closed || stopping || onKeyframe == null) return@synchronized false
        sync.claim(ticket, System.nanoTime()).also { if (!it) armLocalWake() }
    }
    fun syncRequested(ticket: Long, success: Boolean) {
        synchronized(lock) {
            if (closed || stopping) return
            if (success) sync.success(ticket, System.nanoTime())
        }
        if (!success) fail("N_SYNC_REQUEST")
    }
    private fun writer() {
        try {
            while (!closed) {
                val message = synchronized(lock) {
                    while (!closed && controls.isEmpty() && video.isEmpty()) lock.wait()
                    if (closed) return
                    if (controls.isNotEmpty()) controls.removeFirst().also {
                        controlDepth = controls.size
                        controlMs = (System.nanoTime() - it.queuedAt) / 1_000_000
                    } else {
                        checkPressure(video.count { it.type == 8 }, 0)
                        video.pollFirst()?.also { if (it.type == 8) queuedBytes -= it.payload.size }
                    }
                } ?: continue
                writeStarted = System.nanoTime()
                if (message.type == 10) pingSent.set(message.ping to writeStarted)
                writerPhase = "get_stream"
                val stream = socket!!
                check(outSequence < Long.MAX_VALUE)
                writerPhase = "write_header"
                stream.write(V3Wire.header(message.type, message.generation, outSequence++, message.payload.size))
                writerPhase = "write_body"
                stream.write(message.payload)
                if (message.type == 8) quality.written(message.queuedAt, writeStarted, System.nanoTime())
                if (message.type == 7) quality.configSent()
                writerPhase = "flush"

                if (message.type == 10) pingTx++
                if (message.type == 8 && message.payload[8].toInt() == 1)
                    idrWrite = (System.nanoTime() - writeStarted) / 1_000_000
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
        socket!!.apply { write(V3Wire.header(type, 0, outSequence++, bytes.size)); write(bytes) }
        writeStarted = 0
    }
    private fun exact(size: Int): ByteArray = socket!!.readExact(size)
    private var lastType = 0
    private fun readMessage(expected: Int? = null): JSONObject {
        readPhase = "read_header"
        val header = ByteBuffer.wrap(exact(24))
        readPhase = "validate_header"
        require(header.int == 0x43455633 && header.get().toInt() == 3)
        val type = header.get().toInt() and 255
        require(type in setOf(2, 4, 6, 9, 10, 11, 12, 13, 14, 15))
        require(header.short.toInt() == 0)
        val generation = header.int
        require(generation == if (type == 9) 1 else 0)
        require(header.long == inSequence++ && inSequence > 0)
        val size = header.int
        require(size in 2..16384 && (expected == null || type == expected))
        readPhase = "read_body"
        val body = exact(size)
        readPhase = "validate_json"
        val json = V3Wire.parseJson(body)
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
                V3Wire.falseValue(json, "audio"); V3Wire.emptyArray(json, "requested_controls")
                options = CaptureOptions(V3Wire.integer(json, "max_size", 256, 1920), V3Wire.integer(json, "max_fps", 1, 60), V3Wire.integer(json, "bit_rate", 100000, 20000000))
                status("awaiting_projection", false, "none")
                notify("电脑已请求投屏，请在系统弹窗中确认；未弹出时可手动申请。")
                post { if (canAuthorize) onProjectionRequest?.invoke() }
            }
            9 -> { check(state == "streaming"); require(json.getString("reason") in setOf("startup", "backpressure", "decode_error")); requestSync() }
            10 -> { val id = json.get("ping_id"); require(id is Long && id in 0..0xffffffffL); pingRx++; sendJson(11, session().put("ping_id", id)) }
            11 -> {
                val id = json.get("ping_id"); require(id is Long && id in 0..0xffffffffL); pongRx++
                pingSent.get()?.let {
                    if (it.first == id && pingSent.compareAndSet(it, null))
                        rttMs = (System.nanoTime() - it.second) / 1_000_000
                }
            }
            12 -> { require(json.getString("reason") in setOf("user", "projection_revoked", "locked", "network", "error")); control(false, "stopped"); stopping = true; clearVideo(); onStop?.invoke("user") ?: released("user", true) }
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
            15 -> {
                require(json.get("enabled") is Boolean)
                if (json.getBoolean("enabled")) {
                    if (numberedControl && isStreaming && negotiated.isNotEmpty()) {
                        val next = V3Wire.integer(json, "control_id", 1, Int.MAX_VALUE)
                        val ticket = synchronized(lock) {
                            if (json.has("hid_auto_nonce")) {
                                if (activeGrant() == next) {
                                    if (json.has("touch_v") != touchMode || (touchMode && json.opt("touch_v") != 1L)) {
                                        control(false, "denied")
                                        return@synchronized null
                                    }
                                    auto?.challenge(V3Wire.integer(json, "hid_auto_nonce", 1, Int.MAX_VALUE))
                                    onAutoChallenge?.let { post(it) }
                                }
                                null
                            } else if (next <= controlId || pendingControl != null || controlGranted) null
                            else Any().also {
                                touchMode = json.has("touch_v")
                                require(!touchMode || (json.opt("touch_v") == 1L && json.opt("hid_auto_v") == 2L))
                                pendingControl = it
                                controlId = next
                                auto = if (json.opt("hid_auto_v") == 2L) HidAuto() else null
                            }
                        }
                        if (ticket != null) {
                            val compatible = json.opt("scan_control_v") == 1L
                            control(compatible, "denied", ticket)
                        }
                    }
                    else control(false, "denied")
                } else control(false, "user")
            }
            // PC cannot authoritatively report phone permission/status.
            else -> error("Unexpected message")
        }
    }
    private fun clearVideo() { synchronized(lock) { video.clear(); queuedBytes = 0 } }
    fun stop(reason: String) {
        if (closed || stopping) return
        if (!authenticated) { close(); return }
        stopping = true
        control(false, if (reason == "locked") "locked" else "stopped")
        clearVideo()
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
        close(); onStop?.invoke("network"); notify("连接已结束（$code），请重新扫码配对")
    }
    fun close() {
        synchronized(lock) {
            if (closed) return
            terminal = "停止时快照\n" + liveSummary()
            closed = true
            controls.clear()
            video.clear()
            lock.notifyAll()
        }
        controlGranted = false; projectionGranted = false
        runCatching { socket?.close() }
        timer.shutdownNow()
    }
}

internal object ActiveConnection { @Volatile var client: AoaClient? = null }
