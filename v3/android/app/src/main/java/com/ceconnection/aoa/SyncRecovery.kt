package com.ceconnection.aoa

/** All transitions run under AoaClient's queue lock. Clock is monotonic ns. */
internal class SyncRecovery {
    private val second = 1_000_000_000L
    private var last: Long? = null
    private var lastEarly: Long? = null
    private var demand: Long? = null
    private var loss: Long? = null
    private var normal = false
    private var first: Long? = null
    private var generation = 0L
    private var posted: Long? = null
    private var inFlight: Long? = null
    private var local = 0L
    private var early = 0L
    private var retry = 0L
    private var auto = 0L
    private class Timing {
        var n = 0L
        var sum = 0L
        var peak = 0L
        fun add(ns: Long) {
            val us = ns / 1000
            n++; sum += us; peak = maxOf(peak, us)
        }
        fun emit(target: MutableMap<String, Long>, name: String) {
            target[name + "_n"] = n
            target[name + "_sum_us"] = sum
            target[name + "_max_us"] = peak
        }
    }
    private val wait = Timing()
    private val response = Timing()
    private val recover = Timing()
    fun snapshot() = mutableMapOf("v" to 1L, "local" to local, "early" to early,
        "retry" to retry, "auto" to auto).also {
        wait.emit(it, "wait"); response.emit(it, "response"); recover.emit(it, "recover")
    }

    fun request(now: Long, localLoss: Boolean = false) {
        if (demand == null) demand = now
        if (!localLoss) normal = true
        else if (loss == null) { loss = now; local++ }
    }

    fun expired(now: Long) = first?.let { now - it >= 2 * second } ?: false

    fun delay(now: Long): Long {
        val previous = last ?: return 0
        val regular = previous + second
        val due = if (loss != null && !normal && first == null) {
            val fast = previous + second / 2
            minOf(regular, maxOf(fast, lastEarly?.plus(2 * second) ?: fast))
        } else regular
        return (due - now).coerceAtLeast(0L)
    }

    fun localWake(now: Long): Long? =
        if (loss != null && first == null && posted == null && inFlight == null) delay(now) else null

    fun reserve(now: Long): Long? {
        if (posted != null || inFlight != null || demand == null || expired(now) || delay(now) > 0) return null
        posted = generation
        return generation
    }

    fun claim(ticket: Long, now: Long): Boolean {
        if (ticket != posted) return false
        posted = null
        if (ticket != generation || demand == null || expired(now) || delay(now) > 0) return false
        inFlight = ticket
        return true
    }

    // setParameters and frame delivery share the same codec Handler.
    fun success(ticket: Long, now: Long) {
        if (ticket != inFlight || ticket != generation) return
        inFlight = null
        if (first == null) {
            if (last?.let { now - it < second } == true) { early++; lastEarly = now }
            first = now
            wait.add(now - checkNotNull(demand))
        } else retry++
        last = now
    }

    fun idr(now: Long): Long? {
        check(!expired(now))
        val elapsed = first?.let { now - it }
        if (elapsed != null) response.add(elapsed) else if (demand != null) auto++
        loss?.let { recover.add(now - it) }
        demand = null; first = null; loss = null; normal = false
        generation++
        return elapsed
    }
}
