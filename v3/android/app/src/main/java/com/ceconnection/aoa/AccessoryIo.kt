package com.ceconnection.aoa

import android.hardware.usb.UsbAccessory
import android.hardware.usb.UsbManager
import android.os.ParcelFileDescriptor
import android.system.Os
import android.system.OsConstants
import android.system.StructPollfd
import java.io.Closeable
import java.io.EOFException
import java.io.InterruptedIOException

/** Owns only the explicitly matched, user-authorized accessory. No device discovery fallback. */
internal class AccessoryIo(manager: UsbManager, accessory: UsbAccessory, channel: String) : Closeable {
    private val descriptor: ParcelFileDescriptor
    @Volatile private var closed = false
    init {
        require(accessory.manufacturer == "CE-Connection" && accessory.model == "CE-Connection-v3" && accessory.version == "3.0")
        require(accessory.serial == channel && manager.hasPermission(accessory))
        descriptor = manager.openAccessory(accessory) ?: error("USB_OPEN")
        try {
            val flags = Os.fcntlInt(descriptor.fileDescriptor, OsConstants.F_GETFL, 0)
            Os.fcntlInt(descriptor.fileDescriptor, OsConstants.F_SETFL, flags or OsConstants.O_NONBLOCK)
        } catch (e: Exception) { descriptor.close(); throw e }
    }
    private fun ready(events: Int, millis: Int): Boolean {
        check(!closed)
        val poll = StructPollfd().apply { fd = descriptor.fileDescriptor; this.events = events.toShort() }
        Os.poll(arrayOf(poll), millis.coerceIn(0, 100))
        if (poll.revents.toInt() and (OsConstants.POLLERR or OsConstants.POLLHUP or OsConstants.POLLNVAL) != 0) throw EOFException()
        return poll.revents.toInt() and events != 0
    }
    val reads = IoStats()
    val writes = IoStats()
    fun read(buffer: ByteArray) = reads.measure { readOnce(buffer) }
    private fun readOnce(buffer: ByteArray): Int {
        require(buffer.size == 16384)
        if (!ready(OsConstants.POLLIN, 10)) return 0
        return try { Os.read(descriptor.fileDescriptor, buffer, 0, buffer.size).also { if (it == 0) throw EOFException() } }
        catch (e: android.system.ErrnoException) { if (e.errno == OsConstants.EAGAIN) 0 else throw e }
    }
    fun write(bytes: ByteArray, length: Int) {
        writes.measure { writeAll(bytes, length); length }
    }
    private fun writeAll(bytes: ByteArray, length: Int) {
        require(length in 1..bytes.size && length <= 16384)
        val deadline = System.nanoTime() + 2_000_000_000L
        var offset = 0
        while (offset < length) {
            if (System.nanoTime() >= deadline || closed) throw InterruptedIOException("USB_WRITE_TIMEOUT")
            if (!ready(OsConstants.POLLOUT, 100)) continue
            val n = try { Os.write(descriptor.fileDescriptor, bytes, offset, length - offset) }
                catch (e: android.system.ErrnoException) { if (e.errno == OsConstants.EAGAIN) continue else throw e }
            if (n <= 0) throw EOFException()
            offset += n
        }
    }
    override fun close() { if (!closed) { closed = true; runCatching { descriptor.close() } } }
}
