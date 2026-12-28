package com.ceconnection.aoa

fun main() {
    val legacy = ChartTimeline(1)
    val starts = listOf(0L,6000L,18000L,30000L,42000L,54000L)
    starts.forEachIndexed { i,ms ->
        check(legacy.step(ms)==i)
        if (ms>0) check(legacy.step(ms-1)==i-1)
        check(legacy.position(ms,1840)==0)
    }
    for (ms in 0L..54000L) {
        val pos = legacy.position(ms,1840)
        check(pos in 0..1840)
        if (legacy.step(ms) !in listOf(2,4)) check(pos==0)
        else check(pos==legacy.position(ms+24000L*(if (ms<30000) 1 else -1),1840))
    }
    check(legacy.position(21000L,1840)==1840)
    val extended = ChartTimeline(2)
    check(extended.end==126000L && extended.step(126000L)==11)
    for ((i,cycles) in listOf(0,2,7,9,19).withIndex()) {
        val start=6000L+i*12000
        var previous=0
        var rises=0
        for (ms in start until start+12000) {
            val y=extended.position(ms,1840)
            check(y in 0..1840 && y==extended.position(ms+60000,1840))
            check(extended.step(ms)==i+1)
            if (previous<920 && y>=920) rises++
            if (i==1) check(y==legacy.position(ms,1840))
            previous=y
        }
        check(rises==cycles)
    }
    println("Chart timeline checks passed")
}
