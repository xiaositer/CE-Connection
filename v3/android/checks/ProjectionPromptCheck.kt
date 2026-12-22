package com.ceconnection.aoa

fun main() {
    val gate = ProjectionPrompt<Any>()
    val first = Any()
    val second = Any()
    check(!gate.begin(first, false, false))
    check(gate.begin(first, true, false))
    check(!gate.begin(first, true, false))
    check(!gate.begin(first, true, true))
    check(gate.finish(first, gate.requestCode))
    repeat(10) { check(!gate.begin(first, true, false)) }
    check(gate.begin(first, true, true))
    val oldCode = gate.requestCode
    gate.cancel()
    check(gate.begin(second, true, false))
    check(!gate.finish(second, oldCode))
    check(gate.active)
    check(gate.finish(second, gate.requestCode))
    check(!gate.finish(second, gate.requestCode))
    check(gate.begin(second, true, true))
    check(!gate.finish(first, gate.requestCode))
    println("ProjectionPrompt OK")
}
