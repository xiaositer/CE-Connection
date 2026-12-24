package com.ceconnection.aoa

private const val MS = 1_000_000L

private fun SyncRecovery.dispatchAt(ms: Long) {
    val ticket = checkNotNull(reserve(ms * MS))
    check(reserve(ms * MS) == null)
    check(claim(ticket, ms * MS))
    success(ticket, ms * MS)
}

private fun start() = SyncRecovery().apply {
    request(0)
    dispatchAt(0)
    idr(10 * MS)
}

fun main() {
    val s = start()
    s.request(100 * MS, true)
    check(s.localWake(100 * MS) == 400 * MS)
    check(s.reserve(499 * MS) == null)
    s.dispatchAt(500)
    s.idr(550 * MS)
    s.request(600 * MS, true)
    check(s.reserve(1499 * MS) == null)
    s.dispatchAt(1500)
    s.idr(1520 * MS)
    s.request(1550 * MS)
    check(s.reserve(2499 * MS) == null)
    s.dispatchAt(2500)
    check(s.reserve(3499 * MS) == null)
    s.dispatchAt(3500)
    check(!s.expired(4499 * MS) && s.expired(4500 * MS))
    check(s.reserve(4500 * MS) == null)
    check(runCatching { s.idr(4500 * MS) }.isFailure)
    check(s.snapshot().let { it["early"] == 1L && it["retry"] == 1L &&
        it["wait_n"] == 4L && it["response_n"] == 3L &&
        it["recover_n"] == 2L && it["recover_sum_us"] == 1370000L })

    val queued = start()
    queued.request(100 * MS, true)
    val old = checkNotNull(queued.reserve(500 * MS))
    queued.idr(501 * MS)
    queued.request(520 * MS, true)
    check(queued.reserve(521 * MS) == null)
    check(!queued.claim(old, 522 * MS))
    check(queued.localWake(522 * MS) == 0L)
    val current = checkNotNull(queued.reserve(523 * MS))
    check(!queued.claim(old, 524 * MS))
    queued.request(525 * MS) // remote joins before handler
    check(!queued.claim(current, 526 * MS))
    check(queued.localWake(526 * MS) == 474 * MS)
    queued.dispatchAt(1000)
    check(queued.snapshot()["auto"] == 1L)
    check(queued.snapshot()["early"] == 0L)

    // Independent first local losses after a successful request. No spontaneous IDR during wait.
    val waits = (20L..1500L).map { t ->
        val model = start()
        model.request(t * MS, true)
        val due = checkNotNull(model.localWake(t * MS)) / MS
        model.dispatchAt(t + due)
        val prior = (maxOf(t, 1000L) + 99) / 100 * 100 - t
        check(due <= prior)
        prior to due
    }
    println("Synthetic wait ms avg old/new " + waits.map { it.first }.average() +
        "/" + waits.map { it.second }.average())
}
