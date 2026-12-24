package com.ceconnection.aoa

/** Pure JVM synthetic stream. Emits just one numeric JSON fixture for the desktop parser. */
fun main() {
    val q = PhoneQuality()
    val first = q.snapshot(0,0,0)
    check(first["outputs"] == 0L && first["send_p95_ms"] == 0L)
    q.configured()
    q.configured()
    q.pressure(true)
    q.pressure(false)
    q.configSent()
    q.queued(3, 3145728)
    q.queued(1, 100)
    var callbackNs = 1_000_000_000L
    var ptsUs = 10000L
    q.output(ptsUs,callbackNs)
    for (i in 1L..100L) {
        ptsUs += i*1000
        callbackNs += i*2_000_000
        q.output(ptsUs,callbackNs)
        q.written(callbackNs,callbackNs+2_000_000,callbackNs+5_000_000)
    }
    val row = q.snapshot(3,2,1)
    check(row.size==37 && row["seq"]==2L)
    check(row["pts_p95_ms"]==95L && row["pts_p99_ms"]==99L && row["pts_over100"]==0L)
    check(row["output_p95_ms"]==190L && row["output_over100"]==50L)
    check(row["send_sum_us"]==300000L && row["wait_max_us"]==2000L)
    check(row["peak_au"]==3L && row["peak_bytes"]==3145728L)
    check(listOf("initial","format","frames","bytes","sent").all { row["cfg_$it"]==1L })
    val fixture = row.entries.joinToString(",", "{", "}") { "\"${it.key}\":${it.value}" }
    check(fixture.length < 2048)
    println(fixture)
}
