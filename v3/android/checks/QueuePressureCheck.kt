package com.ceconnection.aoa

fun main() {
    val queue = QueuePressure()
    check(queue.resetNeeded(3, 300, 100, 0))
    queue.extended = true
    check(!queue.resetNeeded(4, 400, 100, 99_999_999))
    check(queue.resetNeeded(5, 500, 100, 0))
    check(!queue.resetNeeded(5, 500, 0, 99_999_999))
    check(queue.resetNeeded(5, 500, 0, 100_000_000))
    check(queue.resetNeeded(2, 200, 100, 100_000_001))
    check(!queue.resetNeeded(2, 8388508, 100, 0))
    check(queue.resetNeeded(2, 8388508, 101, 0))
    check(queue.snapshot() == mapOf("v" to 1L, "frames" to 2L, "bytes" to 1L, "age" to 2L, "stale" to 7L))
    println("QueuePressure checks passed")
}
