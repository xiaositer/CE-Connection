package com.ceconnection.aoa

import java.nio.ByteBuffer
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger

/** Pure JVM, no Android hardware. Simulate an owner stalled on output, then drain. */
fun main() {
    repeat(20) {
        val calls = AtomicInteger()
        val full = CountDownLatch(16)
        val reader = CipherReader(Object()) { data ->
            data[0] = calls.getAndIncrement().toByte()
            full.countDown()
            data.size
        }
        reader.start()
        try {
            check(full.await(2, TimeUnit.SECONDS))
            val buffer = ByteBuffer.allocate(16384)
            repeat(128) { index ->
                val deadline = System.nanoTime() + 2_000_000_000L
                while (buffer.position() == 0) {
                    check(System.nanoTime() < deadline)
                    reader.transfer(buffer, true)
                }
                check(buffer.get(0) == index.toByte())
                check(calls.get() <= index + 16)
                reader.consumed(buffer.position())
                buffer.clear()
            }
        } finally {
            reader.stop()
            check(reader.awaitStop())
        }
    }
    val entered = CountDownLatch(1)
    val resume = CountDownLatch(1)
    val reader = CipherReader(Object()) { entered.countDown(); resume.await(2, TimeUnit.SECONDS); 0 }
    reader.start()
    check(entered.await(1, TimeUnit.SECONDS))
    reader.stop()
    resume.countDown()
    check(reader.awaitStop())
    println("CipherReader OK")
}
