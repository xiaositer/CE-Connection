package com.ceconnection.aoa

fun main() {
    val test = HidAuto()
    test.challenge(5) // A challenge before local consent has no effect.
    check(runCatching { test.pulse(1) }.isFailure)
    var previous = 0
    for (step in 0..4) {
        check(test.pulse(step) == previous)
        check(test.seq == 1 + 3 * step)
        check(runCatching { test.pulse(step + 1) }.isFailure)
        test.challenge(previous) // Replayed challenge cannot arm the next step.
        check(test.pulse(step) == previous)
        val fresh = 5 + step
        test.challenge(fresh)
        test.challenge(42)
        check(test.pulse(step) == fresh)
        previous = fresh
        if (step > 0) check(runCatching { test.pulse(step - 1) }.isFailure)
    }
    check(test.seq == 15)
    check(HidAuto().pulse(0) == 0)
    println("HID automatic challenge sequence checks passed")
}
