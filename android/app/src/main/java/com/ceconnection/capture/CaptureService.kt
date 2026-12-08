package com.ceconnection.capture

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

/** Local lifecycle spike. No sockets, recording, audio, or accessibility. */
class CaptureService : Service() {
    private val handler = Handler(Looper.getMainLooper())
    private var projection: MediaProjection? = null
    private var codec: MediaCodec? = null
    private var surface: Surface? = null
    private var display: VirtualDisplay? = null
    private var ending = false
    private var receiverRegistered = false
    private var initialRotation = 0
    private val projectionCallback = object : MediaProjection.Callback() {
        override fun onStop() = end()
        override fun onCapturedContentResize(width: Int, height: Int) {
            // A fresh grant is required for changed geometry; never silently stretch.
            if (width != sourceWidth || height != sourceHeight) end()
        }
    }
    private var sourceWidth = 0
    private var sourceHeight = 0
    private val screenReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            if (intent?.action == Intent.ACTION_SCREEN_OFF) end()
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null
    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == "STOP") { end(); return START_NOT_STICKY }
        if (projection != null || ending) return START_NOT_STICKY
        val notifications = getSystemService(NotificationManager::class.java)
        notifications.createNotificationChannel(NotificationChannel("capture", "本地屏幕采集", NotificationManager.IMPORTANCE_LOW))
        val stop = PendingIntent.getService(this, 0, Intent(this, CaptureService::class.java).setAction("STOP"), PendingIntent.FLAG_IMMUTABLE)
        val notification = Notification.Builder(this, "capture")
            .setSmallIcon(android.R.drawable.ic_menu_camera)
            .setContentTitle("本地采集运行中；未连接 Windows")
            .setContentText("H.264 输出立即丢弃；锁屏或停止即结束")
            .setOngoing(true).addAction(Notification.Action.Builder(null, "停止", stop).build()).build()
        try {
            startForeground(1, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)
            val data = intent?.getParcelableExtra("resultData", Intent::class.java)
            require(intent?.getIntExtra("resultCode", 0) == Activity.RESULT_OK && data != null)
            val keyguard = getSystemService(KeyguardManager::class.java)
            check(!keyguard.isKeyguardLocked && getSystemService(PowerManager::class.java).isInteractive)
            registerReceiver(screenReceiver, IntentFilter(Intent.ACTION_SCREEN_OFF), RECEIVER_NOT_EXPORTED)
            receiverRegistered = true
            val manager = getSystemService(MediaProjectionManager::class.java)
            projection = manager.getMediaProjection(Activity.RESULT_OK, data!!)
            projection!!.registerCallback(projectionCallback, handler)
            startEncoder()
        } catch (error: Exception) {
            android.widget.Toast.makeText(this, "采集失败：${error.javaClass.simpleName}", android.widget.Toast.LENGTH_LONG).show()
            end()
        }
        return START_NOT_STICKY
    }

    private fun startEncoder() {
        val wm = getSystemService(WindowManager::class.java)
        val bounds = wm.maximumWindowMetrics.bounds
        sourceWidth = bounds.width(); sourceHeight = bounds.height()
        initialRotation = wm.defaultDisplay.rotation
        val info = MediaCodecList(MediaCodecList.REGULAR_CODECS).codecInfos.firstOrNull {
            it.isEncoder && it.isHardwareAccelerated && it.supportedTypes.any { type -> type.equals("video/avc", true) } &&
                it.getCapabilitiesForType("video/avc").colorFormats.contains(MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface)
        } ?: error("No hardware AVC surface encoder")
        val caps = info.getCapabilitiesForType("video/avc").videoCapabilities
        val scale = minOf(1.0, 1280.0 / maxOf(sourceWidth, sourceHeight))
        val width = ((sourceWidth * scale).toInt() / caps.widthAlignment * caps.widthAlignment).coerceAtLeast(caps.widthAlignment)
        val height = ((sourceHeight * scale).toInt() / caps.heightAlignment * caps.heightAlignment).coerceAtLeast(caps.heightAlignment)
        check(caps.areSizeAndRateSupported(width, height, 30.0))
        val format = MediaFormat.createVideoFormat("video/avc", width, height).apply {
            setInteger(MediaFormat.KEY_COLOR_FORMAT, MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface)
            setInteger(MediaFormat.KEY_BIT_RATE, 4_000_000)
            setInteger(MediaFormat.KEY_FRAME_RATE, 30)
            setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 1)
        }
        codec = MediaCodec.createByCodecName(info.name).also { encoder ->
            encoder.setCallback(object : MediaCodec.Callback() {
                override fun onInputBufferAvailable(codec: MediaCodec, index: Int) {}
                override fun onOutputFormatChanged(codec: MediaCodec, format: MediaFormat) {}
                override fun onError(codec: MediaCodec, error: MediaCodec.CodecException) = end()
                override fun onOutputBufferAvailable(codec: MediaCodec, index: Int, info: MediaCodec.BufferInfo) {
                    if (!ending) try { codec.releaseOutputBuffer(index, false) } catch (_: IllegalStateException) { end() }
                }
            }, handler)
            encoder.configure(format, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE)
            surface = encoder.createInputSurface()
            encoder.start()
        }
        display = projection!!.createVirtualDisplay("CE local capture", width, height,
            resources.displayMetrics.densityDpi, DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, surface, null, handler)
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        if (getSystemService(WindowManager::class.java).defaultDisplay.rotation != initialRotation) end()
    }
    override fun onTaskRemoved(rootIntent: Intent?) = end()
    private fun end() {
        if (ending) return
        ending = true
        if (receiverRegistered) { unregisterReceiver(screenReceiver); receiverRegistered = false }
        runCatching { display?.release() }; display = null
        runCatching { codec?.stop() }; runCatching { codec?.release() }; codec = null
        runCatching { surface?.release() }; surface = null
        val old = projection; projection = null
        runCatching { old?.unregisterCallback(projectionCallback) }
        runCatching { old?.stop() }
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }
    override fun onDestroy() { end(); super.onDestroy() }
}
