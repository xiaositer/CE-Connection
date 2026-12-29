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

    fun challenge(value: Int) {
        if (step >= 0 && challenges.size == step && value > 0) challenges.add(value)
    }

    fun pulse(next: Int): Int {
        require(next in 0..4)
        if (next != step) {
            require(next == step + 1 && (step < 0 || echoed))
            step = next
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
