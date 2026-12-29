package com.ceconnection.aoa

/** One short-lived test per control grant. Mutated under AoaClient's lock. */
internal class HidAuto {
    var step = -1
        private set
    var seq = 0
        private set
    var nonce = 0
        private set
    private val challenges = mutableSetOf<Int>()
    private var echoed = false
    private var skip = 0

    fun challenge(value: Int) {
        if (step >= 0 && challenges.size == step && value > 0) challenges.add(value)
    }

    fun pulse(next: Int, reason: Int = 0): Int {
        require(next in 0..4)
        require(reason == 0 || (next >= 2 && reason in 14..15))
        require(next != step || skip == reason)
        if (next != step) {
            require(next == step + 1 && (step < 0 || echoed))
            step = next
            skip = reason
            echoed = false
        }
        seq++
        if (challenges.size > step) {
            nonce = challenges.last()
            echoed = true
        }
        return nonce
    }
}

internal class HidReport {
    val items = IntArray(5) { 13 }
    val ms = IntArray(5)
    val passed get() = items.count { it == 0 }
    val firstFailure get() = items.firstOrNull { it != 0 && it != 13 } ?: 0

    fun record(index: Int, cause: Int, elapsed: Long) {
        require(items[index] == 13 && cause in 0..15 && cause != 13)
        items[index] = cause
        ms[index] = elapsed.coerceIn(0, 60000).toInt()
    }

    fun result(cause: Int) = when {
        cause in 1..3 -> 2
        cause == 0 && passed == 5 -> 1
        else -> 3
    }
}

/** Content-relative coordinates, excluding system bars. Never persisted. */
internal fun pointerRisk(step: Int, x: Float, y: Float, age: Long): Int = when {
    step < 2 -> 0
    age !in 0L..1200L -> 14
    x !in 0.15f..0.85f || y !in 0.18f..0.82f -> 15
    step == 3 && x > 0.60f -> 15
    else -> 0
}
