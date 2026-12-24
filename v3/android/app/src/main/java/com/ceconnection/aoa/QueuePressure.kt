package com.ceconnection.aoa

/** Called under the video queue lock. A zero incoming size is a dequeue check. */
internal class QueuePressure {
    var extended = false
    private var frames = 0L
    private var bytes = 0L
    private var age = 0L
    private var stale = 0L

    fun resetNeeded(depth: Int, queued: Int, incoming: Int, ageNs: Long): Boolean {
        when {
            depth == 0 -> return false
            ageNs >= 100_000_000L -> { age++; stale += depth }
            incoming == 0 -> return false
            depth >= (if (extended) 5 else 3) -> frames++
            queued + incoming > 8 * 1024 * 1024 -> bytes++
            else -> return false
        }
        return true
    }

    fun snapshot() = mapOf("v" to 1L, "frames" to frames, "bytes" to bytes, "age" to age, "stale" to stale)
}
