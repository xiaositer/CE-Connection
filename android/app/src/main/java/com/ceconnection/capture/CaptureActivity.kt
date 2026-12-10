package com.ceconnection.capture

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.media.projection.MediaProjectionManager
import android.os.Bundle
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.EditText
import android.widget.ScrollView
import android.text.InputType
import android.media.projection.MediaProjectionConfig
import android.os.Build

class CaptureActivity : Activity() {
    private lateinit var status: TextView
    private var pending = false

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        pending = state?.getBoolean("pending") ?: false
        status = TextView(this).apply {
            text = "M1 只投屏开发版：输入电脑USB网卡IPv4、端口、完整证书SHA256及一次性配对码。请先在电脑核对指纹。无音频或反控；旋转后停止并重新配对授权。"
        }
        fun input(hintText: String, initial: String = "") = EditText(this).apply {
            hint = hintText; setText(initial); isSingleLine = true
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            isSaveEnabled = false
        }
        val ip = input("电脑 USB IPv4")
        val port = input("端口", "27184")
        val pin = input("核对后的完整 DER SHA256（64位hex）")
        val token = input("一次性配对码（26位Base32）").apply {
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
        }
        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(32, 48, 32, 32)
            addView(status)
            addView(ip); addView(port); addView(pin); addView(token)
            addView(Button(this@CaptureActivity).apply {
                text = "已核对指纹，连接并配对"
                setOnClickListener {
                    try {
                        stopService(Intent(this@CaptureActivity, CaptureService::class.java))
                        ActiveConnection.client?.close()
                        val prefs = getSharedPreferences("identity", MODE_PRIVATE)
                        val id = prefs.getString("id", null) ?: java.util.UUID.randomUUID().toString().also { prefs.edit().putString("id", it).apply() }
                        val client = M1Client(id, event = { status.text = it })
                        client.onStop = { reason ->
                            if (!stopService(Intent(this@CaptureActivity, CaptureService::class.java))) client.released(reason, true)
                        }
                        ActiveConnection.client = client
                        client.connect(ip.text.toString().trim(), port.text.toString().toInt(), pin.text.toString().trim(), token.text.toString().trim())
                        token.text.clear()
                        status.text = "正在连接；未开始采集"
                    } catch (_: Exception) { status.text = "参数无效，或无法开始连接" }
                }
            })
            addView(Button(this@CaptureActivity).apply {
                text = "授权并开始屏幕共享"
                setOnClickListener {
                    if (!pending) {
                        if (ActiveConnection.client?.canAuthorize != true) {
                            status.text = "请先完成配对并等待电脑发出开始请求"
                            return@setOnClickListener
                        }
                        // Stop the previous session before requesting a fresh one-use token.
                        stopService(Intent(this@CaptureActivity, CaptureService::class.java))
                        pending = true
                        val manager = getSystemService(MediaProjectionManager::class.java)
                        @Suppress("DEPRECATION")
                        startActivityForResult(if (Build.VERSION.SDK_INT >= 34) manager.createScreenCaptureIntent(MediaProjectionConfig.createConfigForDefaultDisplay()) else manager.createScreenCaptureIntent(), 100)
                    }
                }
            })
            addView(Button(this@CaptureActivity).apply {
                text = "停止采集"
                setOnClickListener {
                    stopSession()
                    status.text = "已请求停止"
                }
            })
            addView(Button(this@CaptureActivity).apply {
                text = "停止并退出"
                setOnClickListener {
                    stopSession()
                    finishAndRemoveTask()
                }
            })
        }
        setContentView(ScrollView(this).apply { addView(content) })
        if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 101)
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        outState.putBoolean("pending", pending)
        super.onSaveInstanceState(outState)
    }

    @Deprecated("Platform back API")
    override fun onBackPressed() {
        stopSession()
        super.onBackPressed()
    }

    private fun stopSession() {
        ActiveConnection.client?.stop("user")
        if (!stopService(Intent(this, CaptureService::class.java))) ActiveConnection.client?.released("user")
    }

    @Deprecated("Platform result API used to keep scaffold dependency-free")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != 100) return
        pending = false
        if (resultCode != RESULT_OK || data == null) {
            stopService(Intent(this, CaptureService::class.java))
            ActiveConnection.client?.status("stopped", false, "permission_denied")
            ActiveConnection.client?.released("user")
            status.text = "采集授权已拒绝；未开始采集。"
            return
        }
        try {
            check(ActiveConnection.client?.canAuthorize == true)
            startForegroundService(Intent(this, CaptureService::class.java).apply {
                putExtra("resultCode", resultCode)
                putExtra("resultData", data)
            })
            status.text = "已提交采集请求，请查看持续通知；画面是否成功由电脑实际解码结果确认。"
        } catch (error: RuntimeException) {
            status.text = "无法启动前台服务：${error.javaClass.simpleName}"
        }
    }
}
