package com.ceconnection.aoa

import java.io.InterruptedIOException

/** One writer per direction. No payload or exception text survives the call. */
internal class IoStats {
    @Volatile private var start = 0L
    @Volatile private var success = 0L
    @Volatile private var last = -1L
    @Volatile private var peak = -1L
    @Volatile private var status = "未调用"

    fun measure(call: () -> Int): Int {
        start = System.nanoTime()
        try {
            val n = call()
            if (n > 0) success = System.nanoTime()
            status = if (n > 0) "成功" else "空轮询"
            return n
        } catch (e: Exception) {
            status = if (e is InterruptedIOException) "超时" else "失败"
            throw e
        } finally {
            last = (System.nanoTime() - start) / 1000
            peak = maxOf(last, peak)
            start = 0
        }
    }

    fun summary(): String {
        val since = start
        val ok = success
        val now = System.nanoTime()
        val state = if (since == 0L) status else "进行中${(now-since)/1000000}ms"
        val age = if (ok == 0L) -1 else (now-ok)/1000000
        return "$state 最近/峰值 $last/$peak μs 成功距今 ${age}ms"
    }
}
