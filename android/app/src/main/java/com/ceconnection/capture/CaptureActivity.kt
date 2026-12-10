package com.ceconnection.capture

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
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
    private var scanned: QrPairing? = null
    private var confirmation: AlertDialog? = null
    private lateinit var pinField: EditText
    private lateinit var tokenField: EditText
    private lateinit var ipField: EditText
    private lateinit var portField: EditText

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        pending = state?.getBoolean("pending") ?: false
        status = TextView(this).apply {
            text = "在电脑开始接收后，点击扫码连接，扫描电脑当前显示的二维码。连接后再单独授权屏幕共享。"
        }
        fun input(hintText: String, initial: String = "") = EditText(this).apply {
            hint = hintText; setText(initial); isSingleLine = true
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            isSaveEnabled = false
        }
        val ip = input("电脑 USB IPv4").also { ipField = it }
        val port = input("端口", "27184").also { portField = it }
        val pin = input("安全校验指纹（完整64位）").also { pinField = it }
        val token = input("配对码（26位）").apply {
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
        }.also { tokenField = it }
        val advanced = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            visibility = android.view.View.GONE
            addView(ip); addView(port); addView(pin); addView(token)
            addView(Button(this@CaptureActivity).apply {
                text = "确认手动配置并连接"
                setOnClickListener {
                    try { startConnection(ip.text.toString().trim(), port.text.toString().toInt(), pin.text.toString().trim(), token.text.toString().trim()) }
                    catch (_: Exception) { status.text = "手动配置无效，请核对电脑上的信息" }
                }
            })
        }
        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(32, 48, 32, 32)
            addView(status)
            addView(Button(this@CaptureActivity).apply {
                text = "扫码连接"
                setOnClickListener {
                    stopSession()
                    if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) openScanner()
                    else requestPermissions(arrayOf(Manifest.permission.CAMERA), 102)
                }
            })
            addView(Button(this@CaptureActivity).apply {
                text = "高级手动配置"
                setOnClickListener { advanced.visibility = if (advanced.visibility == android.view.View.GONE) android.view.View.VISIBLE else android.view.View.GONE }
            })
            addView(advanced)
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
        clearPendingPairing()
        confirmation?.dismiss(); confirmation = null
        if (::tokenField.isInitialized) tokenField.text.clear()
        if (::pinField.isInitialized) pinField.text.clear()
        ActiveConnection.client?.stop("user")
        if (!stopService(Intent(this, CaptureService::class.java))) ActiveConnection.client?.released("user")
    }

    private fun clearPendingPairing() {
        scanned = null
        if (::tokenField.isInitialized) tokenField.text.clear()
        if (::pinField.isInitialized) pinField.text.clear()
    }

    private fun startConnection(host: String, port: Int, pin: String, token: String) {
        stopService(Intent(this, CaptureService::class.java))
        ActiveConnection.client?.close()
        val prefs = getSharedPreferences("identity", MODE_PRIVATE)
        val id = prefs.getString("id", null) ?: java.util.UUID.randomUUID().toString().also { prefs.edit().putString("id", it).apply() }
        val client = M1Client(id, event = { status.text = it })
        client.onStop = { reason -> if (!stopService(Intent(this, CaptureService::class.java))) client.released(reason, true) }
        ActiveConnection.client = client
        pinField.text.clear(); tokenField.text.clear(); scanned = null
        client.connect(host, port, pin, token)
        status.text = "正在连接到电脑 $host:$port；未开始屏幕共享"
    }

    @Suppress("DEPRECATION")
    private fun openScanner() { startActivityForResult(Intent(this, ScanActivity::class.java), 200) }

    override fun onRequestPermissionsResult(code: Int, permissions: Array<out String>, results: IntArray) {
        super.onRequestPermissionsResult(code, permissions, results)
        if (code == 102) {
            if (results.firstOrNull() == PackageManager.PERMISSION_GRANTED) openScanner()
            else status.text = "未获得相机权限，可选择高级手动配置，或再次点击扫码连接"
        }
    }

    override fun onStop() {
        clearPendingPairing()
        confirmation?.dismiss(); confirmation = null
        pinField.text.clear(); tokenField.text.clear()
        super.onStop()
    }

    @Deprecated("Platform result API used to keep scaffold dependency-free")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == 200) {
            if (resultCode != RESULT_OK) { status.text = if (data?.getBooleanExtra("scan_error", false) == true) "扫码未成功，可重试或选择高级手动配置" else "已取消扫码"; return }
            try {
                val value = PairingQr.parse(data?.getStringExtra("pairing_qr") ?: "")
                scanned = value
                ipField.setText(value.host); portField.setText(value.port.toString())
                pinField.setText(value.pin); tokenField.setText(value.token)
                val expired = if (value.expiresAt <= System.currentTimeMillis()) "\n二维码可能已过期，请在电脑刷新。最终以电脑校验为准。" else ""
                confirmation = AlertDialog.Builder(this).setTitle("确认连接")
                    .setMessage("连接到电脑 ${value.host}:${value.port}\n请确认这是您电脑当前显示的配对二维码。$expired")
                    .setNegativeButton("取消") { _, _ -> clearPendingPairing() }
                    .setOnCancelListener { clearPendingPairing() }
                    .setPositiveButton("连接") { _, _ ->
                        val selected = scanned
                        scanned = null
                        if (selected != null) startConnection(selected.host, selected.port, selected.pin, selected.token)
                    }.show()
            } catch (_: Exception) { scanned = null; status.text = PairingQr.INVALID }
            return
        }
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
