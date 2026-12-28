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
    check(s.localWake(100 * MS) == 200 * MS)
    check(s.reserve(299 * MS) == null)
    s.dispatchAt(500)
    s.idr(550 * MS)
    s.request(600 * MS, true)
    check(s.reserve(799 * MS) == null)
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
    val obsolete = checkNotNull(queued.reserve(500 * MS))
    queued.idr(501 * MS)
    queued.request(520 * MS, true)
    check(queued.reserve(521 * MS) == null)
    check(!queued.claim(obsolete, 522 * MS))
    check(queued.localWake(522 * MS) == 0L)
    val current = checkNotNull(queued.reserve(523 * MS))
    check(!queued.claim(obsolete, 524 * MS))
    queued.request(525 * MS) // remote joins before handler
    check(!queued.claim(current, 526 * MS))
    check(queued.localWake(526 * MS) == 474 * MS)
    queued.dispatchAt(1000)
    check(queued.snapshot()["auto"] == 1L)
    check(queued.snapshot()["early"] == 0L)

    fun compare(label: String, gaps: List<Long>): List<Long> {
        val model = start()
        var last = 0L
        var old = 0L
        var oldEarly = -2000L
        var oldSum = 0L
        val waits = gaps.map { gap ->
            val oldLoss = old + 10 + gap
            val prior = maxOf(oldLoss, minOf(old + 1000, maxOf(old + 500, oldEarly + 2000)))
            if (prior - old < 1000) oldEarly = prior
            oldSum += prior - oldLoss
            old = prior
            val loss = last + 10 + gap
            model.request(loss * MS, true)
            val wait = checkNotNull(model.localWake(loss * MS)) / MS
            last = loss + wait
            model.dispatchAt(last)
            model.idr((last + 10) * MS)
            wait
        }
        check(model.snapshot()["wait_sum_us"] == waits.sum() * 1000)
        println("$label code10/code11 total wait ms $oldSum/${waits.sum()}, early=${model.snapshot()["early"]}")
        return waits
    }
    check(compare("isolated", listOf(90,4000,4000)) == listOf(200L,0L,0L))
    check(compare("burst", listOf(90,90)) == listOf(200L,200L))
    for (length in listOf(12,60,600)) {
        val waits = compare("overload $length", List(length){90L})
        check(waits.drop(2).withIndex().all { (i,w) -> w == if (i % 3 == 2) 400L else 900L })
    }
    check(compare("quiet", listOf(90,90,2990,90)).last() == 200L)
    check(compare("not quiet", listOf(90,90,2989,90)).last() == 400L)
}
