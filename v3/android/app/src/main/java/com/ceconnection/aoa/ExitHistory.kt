package com.ceconnection.aoa

import android.app.ActivityManager
import android.app.ApplicationExitInfo
import android.content.Context

/** Only a single enum is stored. The OS process record is independent of capture state. */
internal object ExitHistory {
    enum class Capture(val label: String) {
        ACTIVE("已开始，未记录结束"), TASK("任务已移除"), REVOKED("系统投屏已停止或撤销"),
        LOCKED("锁屏"), NETWORK("连接结束"), ERROR("采集异常"), USER("主动停止"),
        RESIZED("采集尺寸变化"), ROTATION("屏幕旋转"), EOS("编码器输出结束"),
        DESTROYED("服务销毁"), UNKNOWN("未知")
    }
    private fun prefs(context: Context) = context.getSharedPreferences("capture_state", Context.MODE_PRIVATE)
    fun record(context: Context, value: Capture) {
        runCatching { prefs(context).edit().putString("last", value.name).apply() }
    }
    fun latest(context: Context) = runCatching {
        Capture.valueOf(prefs(context).getString("last", null) ?: "UNKNOWN").label
    }.getOrDefault("未知")

    fun previousProcess(context: Context) = runCatching {
        val info = context.getSystemService(ActivityManager::class.java)
            .getHistoricalProcessExitReasons(context.packageName, 0, 1).firstOrNull()
        when (info?.reason) {
            ApplicationExitInfo.REASON_LOW_MEMORY -> "系统内存不足"
            ApplicationExitInfo.REASON_ANR -> "应用无响应"
            ApplicationExitInfo.REASON_CRASH, ApplicationExitInfo.REASON_CRASH_NATIVE -> "崩溃"
            ApplicationExitInfo.REASON_USER_REQUESTED -> "用户请求"
            ApplicationExitInfo.REASON_USER_STOPPED -> "用户已停止"
            ApplicationExitInfo.REASON_EXIT_SELF -> "自行退出"
            ApplicationExitInfo.REASON_SIGNALED -> "系统信号"
            else -> "未知"
        }
    }.getOrDefault("未知")
}
