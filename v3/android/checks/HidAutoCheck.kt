package com.ceconnection.aoa

fun main() {
    val diag = TouchDiag(true)
    diag.motion("down", 5, 10)
    diag.motion("move", 20, 32)
    diag.motion("up", 505, 510)
    diag.motion("down", 600, 600)
    diag.motion("cancel", 601, 601)
    diag.motion("up", 1600, 1600)
    check(diag["hold"] == 1 && diag["drag"] == 1 && diag["lag_ms"] == 12)
    diag.peak("span_x", 99999)
    check(diag["span_x"] == 65535 && diag.summary(90)["max_bp"] == -1)
    check(TouchDiag(false).summary(90)["max_bp"] == 90 && diag.summary(-1).size == 21)
    for ((i, target) in targets.withIndex()) {
        check(touchError(i, target.first, target.second) == 0)
        check(touchError(i, target.first + .03f, target.second) == 300)
        check(touchError(i, target.first, target.second - .04f) == 400)
        check(touchError(i, Float.NaN, target.second) == 10000)
    }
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
    val skipped = HidAuto()
    check(runCatching { skipped.pulse(0, 14) }.isFailure)
    for (i in 0..4) {
        val reason = if (i >= 2) 14 else 0
        skipped.pulse(i, reason)
        if (reason != 0) check(runCatching { skipped.pulse(i, 0) }.isFailure)
        skipped.challenge(i + 10)
        check(skipped.pulse(i, reason) == i + 10)
    }
    check(pointerRisk(1, 0f, 0f, -1) == 0)
    for (step in 2..4) {
        check(pointerRisk(step, 0.5f, 0.5f, -1) == 14)
        check(pointerRisk(step, 0.5f, 0.5f, 1201) == 14)
        check(pointerRisk(step, 0.5f, 0.5f, 100) == 0)
        check(pointerRisk(step, 0.5f, 0.05f, 0) == 15)
        check(pointerRisk(step, 0.99f, 0.5f, 0) == 15)
        check(pointerRisk(step, Float.NaN, 0.5f, 0) == 15)
    }
    check(pointerRisk(2, 0.7f, 0.5f, 10) == 0)
    check(pointerRisk(3, 0.7f, 0.5f, 10) == 15)
    val partial = HidReport()
    check(partial.items.all { it == 13 } && partial.result(2) == 2)
    listOf(0, 6, 14, 14, 14).forEachIndexed { i, code -> partial.record(i, code, 200) }
    check(partial.passed == 1 && partial.firstFailure == 6 && partial.result(6) == 3)
    check(runCatching { partial.record(1, 0, 0) }.isFailure)
    val full = HidReport()
    repeat(5) { full.record(it, 0, 70000) }
    check(full.passed == 5 && full.ms.all { it == 60000 } && full.result(0) == 1)
    println("HID automatic challenge, pointer safety and report checks passed")
}
