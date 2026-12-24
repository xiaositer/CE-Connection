package com.ceconnection.aoa

import android.app.*
import android.content.*
import android.content.pm.ServiceInfo
import android.content.res.Configuration
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.*
import android.media.projection.*
import android.os.*
import android.view.Surface
import android.view.WindowManager
import org.json.JSONObject
import android.util.Base64
import com.ceconnection.aoa.ExitHistory.Capture

/** One explicit projection grant; encoder and projection resources have one worker owner. */
class CaptureService : Service() {
    private val worker = HandlerThread("ce-v3-codec").apply { start() }
    private val handler = Handler(worker.looper)
    private var projection: MediaProjection? = null
    private var codec: MediaCodec? = null
    private var surface: Surface? = null
    private var display: VirtualDisplay? = null
    private var ending = false
    private var receiverRegistered = false
    private var initialRotation = 0
    private var connection: AoaClient? = null
    private var stopReason = "user"
    private var remoteStop = false
    private var lastPts = -1L
    private var diagnosticStage = "service_start"
    private var outputCount = 0L
    private fun trace(code: String) {
        runCatching { android.util.Log.i("CEAoaV3", "code=$code stage=$diagnosticStage gen=1 output_count=$outputCount") }
    }
    private val projectionCallback = object : MediaProjection.Callback() {
        override fun onStop() { trace("S_PROJECTION_REVOKED"); stopReason = "projection_revoked"; end() }
        override fun onCapturedContentResize(width: Int, height: Int) {
            // A fresh grant is required for changed geometry; never silently stretch.
            if (width != sourceWidth || height != sourceHeight) { trace("S_CAPTURE_SIZE_CHANGED"); end(Capture.RESIZED) }
        }
    }
    private var sourceWidth = 0
    private var sourceHeight = 0
    private val screenReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            if (intent?.action == Intent.ACTION_SCREEN_OFF) handler.post { stopReason = "locked"; end() }
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null
    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == "STOP") { handler.post { end() }; return START_NOT_STICKY }
        if (projection != null || ending) return START_NOT_STICKY
        val notifications = getSystemService(NotificationManager::class.java)
        notifications.createNotificationChannel(NotificationChannel("capture", "本地屏幕采集", NotificationManager.IMPORTANCE_LOW))
        val stop = PendingIntent.getService(this, 0, Intent(this, CaptureService::class.java).setAction("STOP"), PendingIntent.FLAG_IMMUTABLE)
        val notification = Notification.Builder(this, "capture")
            .setSmallIcon(android.R.drawable.ic_menu_camera)
            .setContentTitle("CE v3 AOA 屏幕共享")
            .setContentText("通过已配对 USB 配件发送画面；锁屏或停止即结束")
            .setOngoing(true).addAction(Notification.Action.Builder(null, "停止", stop).build()).build()
        try { startForeground(3, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION) }
        catch (_: Exception) { handler.post { stopReason = "error"; end() }; return START_NOT_STICKY }
        handler.post { begin(intent) }
        return START_NOT_STICKY
    }
    private fun begin(intent: Intent?) {
        if (projection != null || ending) return
        ExitHistory.record(this, Capture.ACTIVE)
        try {
            val data = intent?.getParcelableExtra("resultData", Intent::class.java)
            require(intent?.getIntExtra("resultCode", 0) == Activity.RESULT_OK && data != null)
            val owner = checkNotNull(ActiveConnection.client)
            check(owner.canAuthorize && owner.sessionId == intent.getStringExtra("owner"))
            val keyguard = getSystemService(KeyguardManager::class.java)
            check(!keyguard.isKeyguardLocked && getSystemService(PowerManager::class.java).isInteractive)
            registerReceiver(screenReceiver, IntentFilter(Intent.ACTION_SCREEN_OFF), RECEIVER_NOT_EXPORTED)
            receiverRegistered = true
            check(!keyguard.isKeyguardLocked && getSystemService(PowerManager::class.java).isInteractive)
            val manager = getSystemService(MediaProjectionManager::class.java)
            diagnosticStage = "projection_grant"
            projection = manager.getMediaProjection(Activity.RESULT_OK, data)
            projection!!.registerCallback(projectionCallback, handler)
            check(ActiveConnection.client === owner && owner.canAuthorize)
            connection = owner
            diagnosticStage = "connection_owner"
            check(connection!!.canAuthorize)
            connection!!.onStop = { reason -> handler.post { stopReason = reason; remoteStop = true; end() } }
            connection!!.onKeyframe = { ticket -> requestKeyframe(ticket) }
            connection!!.status("starting", true, "none")
            startEncoder()
        } catch (error: Exception) {
            trace("S_START_FAILED")

            stopReason = "error"; end()
        }

    }

    private fun startEncoder() {
        diagnosticStage = "encoder_select"
        val options = connection!!.options!!
        val wm = getSystemService(WindowManager::class.java)
        val bounds = wm.maximumWindowMetrics.bounds
        sourceWidth = bounds.width(); sourceHeight = bounds.height()
        initialRotation = wm.defaultDisplay.rotation
        val info = MediaCodecList(MediaCodecList.REGULAR_CODECS).codecInfos.firstOrNull {
            it.isEncoder && it.isHardwareAccelerated && it.supportedTypes.any { type -> type.equals("video/avc", true) } &&
                it.getCapabilitiesForType("video/avc").colorFormats.contains(MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface)
        } ?: error("No hardware AVC surface encoder")
        val caps = info.getCapabilitiesForType("video/avc").videoCapabilities
        val scale = minOf(1.0, options.maxSize.toDouble() / maxOf(sourceWidth, sourceHeight))
        val width = ((sourceWidth * scale).toInt() / caps.widthAlignment * caps.widthAlignment).coerceAtLeast(caps.widthAlignment)
        val height = ((sourceHeight * scale).toInt() / caps.heightAlignment * caps.heightAlignment).coerceAtLeast(caps.heightAlignment)
        check(caps.areSizeAndRateSupported(width, height, options.fps.toDouble()))
        val format = MediaFormat.createVideoFormat("video/avc", width, height).apply {
            setInteger(MediaFormat.KEY_COLOR_FORMAT, MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface)
            setInteger(MediaFormat.KEY_BIT_RATE, options.bitRate)
            setInteger(MediaFormat.KEY_FRAME_RATE, options.fps)
            setFloat(MediaFormat.KEY_MAX_FPS_TO_ENCODER, options.fps.toFloat())
            // Feed a pending sync request even when the projection surface goes idle.
            setLong(MediaFormat.KEY_REPEAT_PREVIOUS_FRAME_AFTER, 250_000L)
            setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 1)
            setInteger(MediaFormat.KEY_MAX_B_FRAMES, 0)
            setInteger(MediaFormat.KEY_PROFILE, MediaCodecInfo.CodecProfileLevel.AVCProfileBaseline)
        }
        codec = MediaCodec.createByCodecName(info.name).also { encoder ->
            encoder.setCallback(object : MediaCodec.Callback() {
                override fun onInputBufferAvailable(codec: MediaCodec, index: Int) {}
                override fun onOutputFormatChanged(codec: MediaCodec, format: MediaFormat) {
                    if (ending) return
                    try {
                        diagnosticStage = "format_dimensions"
                        require(format.getInteger(MediaFormat.KEY_WIDTH) == width && format.getInteger(MediaFormat.KEY_HEIGHT) == height)
                        fun csd(key: String): ByteArray {
                            val buffer = format.getByteBuffer(key) ?: return byteArrayOf()
                            return ByteArray(buffer.remaining()).also { buffer.duplicate().get(it) }
                        }
                        diagnosticStage = "format_csd"
                        val config = AnnexB.convert(csd("csd-0")) + (csd("csd-1").takeIf { it.isNotEmpty() }?.let { AnnexB.convert(it) } ?: byteArrayOf())
                        require(config.size <= 6144 && AnnexB.types(config).containsAll(listOf(7, 8)))
                        diagnosticStage = "format_baseline"
                        AnnexB.requireBaselineConfig(config)
                        diagnosticStage = "format_config_queue"
                        connection!!.status("streaming", true, "none")
                        connection!!.configure(JSONObject().put("codec", "h264_annexb")
                            .put("width", width).put("height", height).put("display_width", sourceWidth).put("display_height", sourceHeight)
                            .put("rotation", initialRotation * 90)
                            .put("content_rect", JSONObject().put("x", 0).put("y", 0).put("width", width).put("height", height))
                            .put("csd_base64", Base64.encodeToString(config, Base64.NO_WRAP)).put("timebase", "microseconds"))
                        trace("S_CONFIG_QUEUED")
                    } catch (_: Exception) { trace("S_FORMAT_REJECTED"); stopReason = "error"; end() }
                }
                override fun onError(codec: MediaCodec, error: MediaCodec.CodecException) { trace("S_CODEC_ERROR"); stopReason = "error"; end() }
                override fun onOutputBufferAvailable(codec: MediaCodec, index: Int, info: MediaCodec.BufferInfo) {
                    val callbackNs = System.nanoTime()
                    if (ending) return

                    var failed = false
                    if (!getSystemService(PowerManager::class.java).isInteractive || getSystemService(KeyguardManager::class.java).isKeyguardLocked) { stopReason = "locked"; end(); return }
                    try {
                        diagnosticStage = "au_partial_flag"
                        require(info.flags and MediaCodec.BUFFER_FLAG_PARTIAL_FRAME == 0)
                        if (info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM != 0) { handler.post { end(Capture.EOS) }; return }
                        if (info.size > 0 && info.flags and MediaCodec.BUFFER_FLAG_CODEC_CONFIG == 0) {
                            diagnosticStage = "au_length_pts"
                            require(info.size <= 4194304 - 9 && info.presentationTimeUs >= lastPts)
                            val buffer = codec.getOutputBuffer(index) ?: error("No output")
                            buffer.position(info.offset); buffer.limit(info.offset + info.size)
                            val bytes = ByteArray(info.size); buffer.get(bytes)
                            diagnosticStage = "au_annexb"
                            val au = AnnexB.convert(bytes)
                            val types = AnnexB.types(au)
                            require(types.any { it == 1 || it == 5 })
                            lastPts = info.presentationTimeUs
                            diagnosticStage = "au_queue"
                            connection!!.frame(lastPts, types.contains(5), au, callbackNs)
                            outputCount++
                            if (outputCount == 1L) trace("S_FIRST_AU_QUEUED")
                        }
                    } catch (_: Exception) { trace("S_AU_REJECTED"); failed = true }
                    finally { if (!ending) { try { codec.releaseOutputBuffer(index, false) } catch (_: Exception) { failed = true } } }
                    if (failed) { stopReason = "error"; end() }
                }
            }, handler)
            diagnosticStage = "encoder_configure"
            encoder.configure(format, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE)
            surface = encoder.createInputSurface()
            encoder.start()
        }
        diagnosticStage = "virtual_display"
        display = projection!!.createVirtualDisplay("CE local capture", width, height,
            resources.displayMetrics.densityDpi, DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, surface, null, handler)
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        handler.post { if (getSystemService(WindowManager::class.java).defaultDisplay.rotation != initialRotation) end(Capture.ROTATION) }
    }
    override fun onTaskRemoved(rootIntent: Intent?) { handler.post { end(Capture.TASK) } }
    /** Enqueue on the codec owner; acknowledgement means setParameters actually returned. */
    private fun requestKeyframe(ticket: Long): Boolean {
        val owner = connection ?: return false
        return handler.post {
            if (ending || connection !== owner || !owner.claimSync(ticket)) return@post
            try {
                val encoder = codec ?: error("NO_CODEC")
                encoder.setParameters(Bundle().apply { putInt(MediaCodec.PARAMETER_KEY_REQUEST_SYNC_FRAME, 0) })
                owner.syncRequested(ticket, true)
            } catch (_: Exception) {
                owner.syncRequested(ticket, false)
                stopReason = "error"; end()
            }
        }
    }
    private fun end(local: Capture? = null) {
        if (ending) return
        ExitHistory.record(this, local ?: when (stopReason) {
            "projection_revoked" -> Capture.REVOKED
            "locked" -> Capture.LOCKED
            "network" -> Capture.NETWORK
            "error" -> Capture.ERROR
            "user" -> Capture.USER
            else -> Capture.UNKNOWN
        })
        trace("S_STOP_" + stopReason.uppercase(java.util.Locale.ROOT))
        ending = true
        connection?.status("stopping", false, if (stopReason in setOf("projection_revoked", "locked", "network", "user")) stopReason else "codec_error")
        if (!remoteStop) connection?.stop(stopReason)
        if (receiverRegistered) { unregisterReceiver(screenReceiver); receiverRegistered = false }
        runCatching { display?.release() }; display = null
        runCatching { codec?.stop() }; runCatching { codec?.release() }; codec = null
        runCatching { surface?.release() }; surface = null
        val old = projection; projection = null
        runCatching { old?.unregisterCallback(projectionCallback) }
        runCatching { old?.stop() }
        connection?.onKeyframe = null
        connection?.onStop = null
        runCatching { connection?.status("stopped", false, "none"); connection?.released(stopReason, remoteStop) }
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
        worker.quitSafely()
    }
    override fun onDestroy() { handler.post { end(Capture.DESTROYED) }; super.onDestroy() }
}
