package com.ceconnection.aoa

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle
import android.view.WindowManager
import android.widget.Button
import android.widget.LinearLayout
import com.google.zxing.BarcodeFormat
import com.google.zxing.ResultPoint
import com.journeyapps.barcodescanner.BarcodeCallback
import com.journeyapps.barcodescanner.BarcodeResult
import com.journeyapps.barcodescanner.CameraPreview
import com.journeyapps.barcodescanner.DecoratedBarcodeView
import com.journeyapps.barcodescanner.DefaultDecoderFactory

/** Explicit foreground-only QR scan. No image saving, upload, URL handling or logging. */
class ScanActivity : Activity() {
    private lateinit var scanner: DecoratedBarcodeView
    private var active = false
    private var delivered = false
    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        scanner = DecoratedBarcodeView(this).apply {
            setStatusText("仅扫可信电脑。扫码即同意本次共享期间电脑可用键鼠操作手机")
            barcodeView.decoderFactory = DefaultDecoderFactory(listOf(BarcodeFormat.QR_CODE))
            barcodeView.addStateListener(object : CameraPreview.StateListener {
                override fun previewSized() {}
                override fun previewStarted() {}
                override fun previewStopped() {}
                override fun cameraClosed() {}
                override fun cameraError(error: Exception?) {
                    if (active) {
                        setResult(RESULT_CANCELED, Intent().putExtra("scan_error", true))
                        finish()
                    }
                }
            })
            decodeContinuous(object : BarcodeCallback {
                override fun barcodeResult(result: BarcodeResult?) {
                    if (!active || delivered || result == null) return
                    delivered = true
                    // Only return to our own Activity; its contract parser decides validity.
                    val value = result.text
                    if (value.length > 4096) setResult(RESULT_CANCELED, Intent().putExtra("scan_error", true))
                    else setResult(RESULT_OK, Intent().putExtra("pairing_qr", value))
                    pause()
                    finish()
                }
                override fun possibleResultPoints(points: MutableList<ResultPoint>?) {}
            })
        }
        setContentView(LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(scanner, LinearLayout.LayoutParams(-1, 0, 1f))
            addView(Button(this@ScanActivity).apply { text = "取消扫码"; setOnClickListener { finish() } })
        })
    }
    override fun onResume() {
        super.onResume()
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) { finish(); return }
        active = true
        scanner.resume()
    }
    override fun onPause() {
        active = false
        scanner.pauseAndWait()
        super.onPause()
    }
}
