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

class CaptureActivity : Activity() {
    private lateinit var status: TextView
    private var pending = false

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        pending = state?.getBoolean("pending") ?: false
        status = TextView(this).apply {
            text = "本地采集原型：未连接 Windows。编码结果立即丢弃，不存储、不传输。\n每次开始需系统授权；旋转后需重新开始。"
        }
        setContentView(LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(32, 48, 32, 32)
            addView(status)
            addView(Button(this@CaptureActivity).apply {
                text = "授权并开始本地采集"
                setOnClickListener {
                    if (!pending) {
                        // Stop the previous session before requesting a fresh one-use token.
                        stopService(Intent(this@CaptureActivity, CaptureService::class.java))
                        pending = true
                        val manager = getSystemService(MediaProjectionManager::class.java)
                        @Suppress("DEPRECATION")
                        startActivityForResult(manager.createScreenCaptureIntent(), 100)
                    }
                }
            })
            addView(Button(this@CaptureActivity).apply {
                text = "停止采集"
                setOnClickListener {
                    stopService(Intent(this@CaptureActivity, CaptureService::class.java))
                    status.text = "已请求停止；未连接 Windows。"
                }
            })
            addView(Button(this@CaptureActivity).apply {
                text = "停止并退出"
                setOnClickListener {
                    stopService(Intent(this@CaptureActivity, CaptureService::class.java))
                    finishAndRemoveTask()
                }
            })
        })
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
        stopService(Intent(this, CaptureService::class.java))
        super.onBackPressed()
    }

    @Deprecated("Platform result API used to keep scaffold dependency-free")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != 100) return
        pending = false
        if (resultCode != RESULT_OK || data == null) {
            stopService(Intent(this, CaptureService::class.java))
            status.text = "采集授权已拒绝；未开始采集。"
            return
        }
        try {
            startForegroundService(Intent(this, CaptureService::class.java).apply {
                putExtra("resultCode", resultCode)
                putExtra("resultData", data)
            })
            status.text = "已提交本地采集请求，请查看持续通知中的运行或失败状态。未连接 Windows。"
        } catch (error: RuntimeException) {
            status.text = "无法启动前台服务：${error.javaClass.simpleName}"
        }
    }
}
