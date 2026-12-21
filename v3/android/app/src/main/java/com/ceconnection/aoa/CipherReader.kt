package com.ceconnection.aoa

import java.io.EOFException
import java.nio.ByteBuffer
import java.util.ArrayDeque

/** Used includes bytes delivered to the engine until unwrap acknowledges consumption.
 * Only one producer, so checking room for a full read reserves it until completion. */
internal class CipherReader(private val lock: Object, private val read: (ByteArray) -> Int) {
    private val chunks = ArrayDeque<ByteArray>()
    private var stopped = false
    private var failed = false
    private var used = 0
    private var peak = 0
    private var stalls = 0L
    private var state = "待启动"
    private val thread = Thread({ run() }, "ce-v3-usb-reader")
    fun start() = thread.start()
    fun summary() = synchronized(lock) {
        "预读 $state 密文 $used/$peak B（当前/峰值）背压 $stalls"
    }
    private fun run() {
        val buffer = ByteArray(16384)
        try {
            while (true) {
                synchronized(lock) {
                    while (!stopped && (used > 262144-buffer.size || chunks.size >= 64)) {
                        if (state != "满载") stalls++
                        state = "满载"
                        lock.wait()
                    }
                    if (stopped) return
                    state = "已调度"
                }
                val n = read(buffer)
                require(n in 0..buffer.size)
                if (n == 0) continue
                synchronized(lock) {
                    if (stopped) return
                    chunks.add(buffer.copyOf(n))
                    used += n
                    peak = maxOf(peak, used)
                    lock.notifyAll()
                }
            }
        } catch (_: Exception) {
            synchronized(lock) {
                if (!stopped) { failed = true; state = "读失败" }
                lock.notifyAll()
            }
        }
    }
    fun transfer(dest: ByteBuffer, wait: Boolean) = synchronized(lock) {
        if (chunks.isEmpty() && !failed && !stopped && wait) lock.wait(50)
        if (stopped || (chunks.isEmpty() && failed)) throw EOFException()
        if (chunks.isNotEmpty()) {
            dest.put(chunks.removeFirst())
            lock.notifyAll()
        }
    }
    fun consumed(n: Int) = synchronized(lock) {
        require(n in 0..used)
        used -= n
        lock.notifyAll()
    }
    fun stop() = synchronized(lock) {
        stopped = true
        chunks.clear()
        lock.notifyAll()
    }
    fun awaitStop(): Boolean {
        thread.join(500)
        return !thread.isAlive
    }
}
