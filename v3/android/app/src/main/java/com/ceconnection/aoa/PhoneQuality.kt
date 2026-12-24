package com.ceconnection.aoa

/** Per-connection counters only. No payloads or wall-clock timestamps leave this object. */
internal class PhoneQuality {
    private class Series {
        private val bins = LongArray(2002)
        private var count = 0L
        private var sum = 0L
        private var maxUs = 0L
        private var stalls = 0L
        fun add(us: Long) {
            if (us < 0) return
            count++
            sum += us
            maxUs = maxOf(maxUs, us)
            if (us > 100000) stalls++
            bins[((minOf(us, 2000001L) + 999) / 1000).toInt()]++
        }
        fun export(out: MutableMap<String,Long>, key: String) {
            var seen = 0L
            var p95 = -1
            var p99 = 0
            for (i in bins.indices) {
                seen += bins[i]
                if (p95 < 0 && seen * 100 >= count * 95) p95 = i
                if (seen * 100 >= count * 99) { p99 = i; break }
            }
            out[key + "_n"] = count
            out[key + "_sum_us"] = sum
            out[key + "_max_us"] = maxUs
            out[key + "_over100"] = stalls
            out[key + "_p95_ms"] = p95.toLong()
            out[key + "_p99_ms"] = p99.toLong()
        }
    }
    private val pts = Series()
    private val output = Series()
    private val waitTime = Series()
    private val send = Series()
    private var lastPts = 0L
    private var lastOutput = 0L
    private var outputs = 0L
    private var seq = 0L
    private var peakAu = 0
    private var peakBytes = 0
    private var initial = 0L
    private var format = 0L
    private var frames = 0L
    private var bytes = 0L
    private var sent = 0L

    @Synchronized fun output(ptsUs: Long, callbackNs: Long) {
        if (outputs > 0) {
            pts.add(ptsUs - lastPts)
            output.add((callbackNs - lastOutput) / 1000)
        }
        outputs++
        lastPts = ptsUs
        lastOutput = callbackNs
    }
    @Synchronized fun queued(au: Int, size: Int) {
        peakAu = maxOf(peakAu, au)
        peakBytes = maxOf(peakBytes, size)
    }
    @Synchronized fun written(queuedNs: Long, startNs: Long, endNs: Long) {
        waitTime.add((startNs - queuedNs) / 1000)
        send.add((endNs - startNs) / 1000)
    }
    @Synchronized fun configured() { if (initial == 0L) initial++ else format++ }
    @Synchronized fun pressure(frameLimit: Boolean) { if (frameLimit) frames++ else bytes++ }
    @Synchronized fun configSent() { sent++ }
    @Synchronized fun snapshot(superseded: Long, overflow: Long, skipped: Long): Map<String,Long> {
        val data = mutableMapOf("v" to 1L, "seq" to ++seq, "outputs" to outputs,
            "peak_au" to peakAu.toLong(), "peak_bytes" to peakBytes.toLong(),
            "cfg_initial" to initial, "cfg_format" to format, "cfg_frames" to frames,
            "cfg_bytes" to bytes, "cfg_sent" to sent, "drop_superseded" to superseded,
            "drop_overflow" to overflow, "drop_wait" to skipped)
        pts.export(data, "pts")
        output.export(data, "output")
        waitTime.export(data, "wait")
        send.export(data, "send")
        return data
    }
}
