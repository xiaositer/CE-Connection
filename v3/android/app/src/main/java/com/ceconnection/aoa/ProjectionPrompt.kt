package com.ceconnection.aoa

/** Main-thread state. A refusal consumes the automatic attempt, never user retries. */
internal class ProjectionPrompt<T : Any> {
    private var attempted: T? = null
    private var owner: T? = null
    var requestCode = 100
        private set
    fun restoreCode(saved: Int) { requestCode = maxOf(requestCode, saved) }
    val active get() = owner != null

    fun begin(client: T, eligible: Boolean, manual: Boolean): Boolean {
        if (!eligible || active || requestCode >= 65535 || (!manual && attempted === client)) return false
        requestCode++
        attempted = client
        owner = client
        return true
    }

    fun cancel() { owner = null }

    fun finish(current: T?, code: Int): Boolean {
        if (code != requestCode) return false
        val original = owner
        owner = null
        return original != null && original === current
    }
}
