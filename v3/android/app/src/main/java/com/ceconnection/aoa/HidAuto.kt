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

internal val targets = listOf(.5f to .5f, .3f to .3f, .7f to .3f, .3f to .7f, .7f to .7f)

internal fun touchError(step: Int, x: Float, y: Float): Int {
    if (x !in 0f..1f || y !in 0f..1f) return 10000
    val (tx, ty) = targets[step]
    return kotlin.math.round(maxOf(kotlin.math.abs(x - tx), kotlin.math.abs(y - ty)) * 10000).toInt()
}

/** Per-page aggregates only. Never retains coordinates, keys or device identifiers. */
internal class TouchDiag(val manual: Boolean) {
    private val counts = ("screen mouse other down move up cancel external virtual devices hover button " +
        "drag hold lag_ms span_x span_y source_error").split(" ").associateWith { 0 }.toMutableMap()
    private var started = -1L
    private var moved = false

    operator fun get(key: String) = counts.getValue(key)
    fun peak(key: String, value: Long) {
        counts[key] = maxOf(this[key], value.coerceIn(0, 65535).toInt())
    }
    fun count(key: String) = peak(key, this[key] + 1L)
    fun motion(action: String, at: Long, now: Long) {
        peak("lag_ms", now - at)
        count(action)
        when (action) {
            "down" -> { started = at; moved = false }
            "move" -> if (started >= 0) moved = true
            "cancel" -> started = -1
            "up" -> if (started >= 0) {
                if (moved) count("drag")
                if (at - started >= 500) count("hold")
                started = -1
            }
        }
    }
    fun summary(maxError: Int) = counts + mapOf("v" to 1, "manual" to if (manual) 1 else 0,
        "max_bp" to if (manual) -1 else maxError)
}

internal class HidReport {
    val items = IntArray(5) { 13 }
    val ms = IntArray(5)
    val errorBp = IntArray(5) { -1 }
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
