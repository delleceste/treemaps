package it.giacomos.treemaps

import android.Manifest
import android.annotation.SuppressLint
import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.net.http.SslCertificate
import android.net.http.SslError
import android.os.Bundle
import android.provider.MediaStore
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.style.TypefaceSpan
import android.util.Base64
import android.view.View
import android.view.ViewGroup
import android.webkit.GeolocationPermissions
import android.webkit.RenderProcessGoneDetail
import android.webkit.SslErrorHandler
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.TextView
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import androidx.core.content.pm.ShortcutInfoCompat
import androidx.core.content.pm.ShortcutManagerCompat
import androidx.core.graphics.drawable.IconCompat
import androidx.core.net.toUri
import androidx.core.view.isVisible
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import org.json.JSONObject
import java.io.File
import kotlin.concurrent.thread

/** The page of the chosen server, and what a WebView leaves to the app: certificate, location, photos, downloads, links, Back. */
class MainActivity : ComponentActivity() {
    private lateinit var store: ServerStore
    private lateinit var server: ServerAddress
    private lateinit var page: ViewGroup
    private lateinit var status: View
    private var web: WebView? = null

    private var failed = false                                   // the page now loading did not come
    private val tooLate = Runnable { fail(getString(R.string.no_answer), getString(R.string.check_network)) }
    private var certificateQuestion: CertificateQuestion? = null
    private var askingPage = false                               // whether it has something to close, for Back
    private var locationAnswer: ((Boolean) -> Unit)? = null
    private var filesAnswer: ValueCallback<Array<Uri>>? = null

    private val servers = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        if (it.resultCode == RESULT_OK || store.selected != server) open(store.selected)
    }
    private val askLocation = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { granted ->
        locationAnswer?.invoke(granted.containsValue(true))
        locationAnswer = null
    }
    private val pickFile = registerForActivityResult(ActivityResultContracts.GetContent()) { giveFiles(listOfNotNull(it)) }
    private val pickFiles = registerForActivityResult(ActivityResultContracts.GetMultipleContents()) { giveFiles(it) }
    private val takePhoto = registerForActivityResult(ActivityResultContracts.TakePicture()) { taken ->
        giveFiles(if (taken) listOf(photoUri()) else emptyList())
    }
    private val saveDownload = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        result.data?.data?.let(::writeDownload) ?: download.delete()
    }

    private val download get() = File(cacheDir, "download")
    private var photo: String? = null                            // file name; kept if Android closes the app behind the camera

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContentView(R.layout.activity_main)
        findViewById<View>(R.id.root).keepOffSystemBars()
        page = findViewById(R.id.page)
        status = findViewById(R.id.status)
        findViewById<View>(R.id.retry).setOnClickListener { load(web?.url) }
        findViewById<View>(R.id.change_server).setOnClickListener { chooseServer() }
        onBackPressedDispatcher.addCallback(this, back)
        store = ServerStore(this)
        addShortcut()

        photo = savedInstanceState?.getString("photo")
        if (savedInstanceState == null) File(cacheDir, "camera").deleteRecursively()
        open(store.selected, savedInstanceState?.takeIf { it.getString("server") == store.selected.origin })
        if (savedInstanceState == null) onIntent(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        onIntent(intent)
    }

    private fun onIntent(intent: Intent) {
        if (intent.action == ACTION_SERVERS) chooseServer()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putString("server", server.origin)
        outState.putString("photo", photo)
        web?.saveState(outState)
    }

    // Not in onPause: a permission question pauses the activity too, and the page stops following the position when hidden.
    override fun onStart() {
        super.onStart()
        web?.onResume()
    }

    override fun onStop() {
        web?.onPause()
        super.onStop()
    }

    override fun onDestroy() {
        close()
        super.onDestroy()
    }

    // ---- the servers ------------------------------------------------------

    private fun chooseServer() = servers.launch(Intent(this, ServersActivity::class.java))

    /** Under a long press on the app's icon. Not a static shortcut: Android would close the page to open it. */
    private fun addShortcut() {
        ShortcutManagerCompat.pushDynamicShortcut(this,
            ShortcutInfoCompat.Builder(this, "servers")
                .setShortLabel(getString(R.string.servers))
                .setLongLabel(getString(R.string.change_server))
                .setIcon(IconCompat.createWithResource(this, R.drawable.ic_shortcut_servers))
                .setIntent(Intent(ACTION_SERVERS, null, this, MainActivity::class.java))
                .build())
    }

    // ---- the page ---------------------------------------------------------

    /** A new WebView for each server: its history, and what the page may ask of the app, belong to that server only. */
    @SuppressLint("SetJavaScriptEnabled")                        // the page is the app
    private fun open(address: ServerAddress, saved: Bundle? = null) {
        close()
        server = address
        val view = WebView(this)
        web = view
        view.clearSslPreferences()                               // the store alone remembers certificates
        view.settings.javaScriptEnabled = true
        view.settings.domStorageEnabled = true
        view.settings.setGeolocationEnabled(true)
        view.setBackgroundColor(getColor(R.color.surface))
        view.webViewClient = Client()
        view.webChromeClient = Chrome()
        // Links with a file name are taken by the script. What is left goes to the browser.
        view.setDownloadListener { url, _, _, _, _ -> if (url.startsWith("http")) openOutside(url.toUri()) else say(R.string.no_download) }
        allowDownloads(view)
        page.addView(view, ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
        val restored = saved?.let { view.restoreState(it) }
        if (restored != null && restored.size > 0) waitForPage() else load()
    }

    private fun close() {
        status.removeCallbacks(tooLate)
        certificateQuestion?.drop()
        certificateQuestion = null
        filesAnswer?.onReceiveValue(null)
        filesAnswer = null
        locationAnswer = null
        askingPage = false
        web?.let {
            page.removeView(it)
            it.destroy()
        }
        web = null
    }

    /** Opens [url] if it is of this server, else its first page. */
    private fun load(url: String? = null) {
        val view = web ?: return open(server)
        waitForPage()
        view.loadUrl(url?.takeIf { ServerAddress.of(it) == server } ?: "${server.origin}/")
    }

    private fun waitForPage() {
        failed = false
        showStatus(getString(R.string.connecting), "", busy = true)
        status.removeCallbacks(tooLate)
        status.postDelayed(tooLate, TIMEOUT_MS)
    }

    private fun fail(title: String, detail: String) {
        failed = true
        status.removeCallbacks(tooLate)
        web?.stopLoading()
        showStatus(title, detail, busy = false)
    }

    private fun showStatus(title: String, detail: String, busy: Boolean) {
        findViewById<TextView>(R.id.status_title).text = title
        findViewById<TextView>(R.id.status_address).text = server.origin
        findViewById<TextView>(R.id.status_detail).text = detail
        findViewById<View>(R.id.progress).isVisible = busy
        findViewById<View>(R.id.retry).isVisible = !busy
        status.isVisible = true
    }

    private inner class Client : WebViewClient() {
        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            if (ServerAddress.of(request.url.toString()) == server) return false
            if (request.isForMainFrame) openOutside(request.url)
            return true
        }

        override fun onPageCommitVisible(view: WebView, url: String) {
            if (failed || view !== web) return
            status.removeCallbacks(tooLate)
            status.isVisible = false
        }

        override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
            if (request.isForMainFrame && view === web && !failed) {
                fail(getString(R.string.no_answer), getString(R.string.reason, getString(R.string.check_network), error.description))
            }
        }

        override fun onReceivedHttpError(view: WebView, request: WebResourceRequest, response: WebResourceResponse) {
            if (request.isForMainFrame && view === web) fail(getString(R.string.answered_with, response.statusCode), getString(R.string.not_treemaps))
        }

        // The rule is in decideCertificate. An answer holds for this server's certificate only.
        @SuppressLint("WebViewClientOnReceivedSslError")
        override fun onReceivedSslError(view: WebView, handler: SslErrorHandler, error: SslError) {
            val shown = derOf(error.certificate)?.let(::fingerprint)
            val accepted = store.accepted(server)
            when (if (view === web) decideCertificate(server, ServerAddress.of(error.url), shown, accepted) else CertificateDecision.REFUSE) {
                CertificateDecision.ACCEPT -> handler.proceed()
                CertificateDecision.REFUSE -> handler.cancel()
                CertificateDecision.ASK_FIRST -> askAboutCertificate(handler, error, shown!!, null)
                CertificateDecision.ASK_CHANGED -> askAboutCertificate(handler, error, shown!!, accepted)
            }
        }

        override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
            if (view === web) {
                close()
                fail(getString(R.string.page_stopped), getString(R.string.page_stopped_detail))
            }
            return true
        }
    }

    // ---- certificate ------------------------------------------------------

    /** One question at a time. Other requests that meet the same certificate meanwhile wait for the same answer. */
    private class CertificateQuestion(val fingerprint: String, val dialog: AlertDialog) {
        val waiting = mutableListOf<SslErrorHandler>()

        /** The server is no longer wanted: no answer is needed. */
        fun drop() {
            dialog.setOnDismissListener(null)
            dialog.dismiss()
            waiting.forEach(SslErrorHandler::cancel)
        }
    }

    private fun askAboutCertificate(handler: SslErrorHandler, error: SslError, shown: String, accepted: String?) {
        certificateQuestion?.let {
            if (it.fingerprint == shown) it.waiting += handler else handler.cancel()
            return
        }
        status.removeCallbacks(tooLate)                          // the user may take their time
        val asked = server
        val text = SpannableStringBuilder()
        text.append(getString(if (accepted == null) R.string.certificate_first else R.string.certificate_changed, asked.origin))
        text.appendFingerprint(shown)
        if (accepted != null) text.append(getString(R.string.certificate_before)).appendFingerprint(accepted)
        if (error.hasError(SslError.SSL_IDMISMATCH)) text.append(getString(R.string.certificate_wrong_name)).append('\n')
        if (error.hasError(SslError.SSL_EXPIRED) || error.hasError(SslError.SSL_NOTYETVALID) || error.hasError(SslError.SSL_DATE_INVALID)) {
            text.append(getString(R.string.certificate_expired))
        }
        var trusted = false
        val dialog = AlertDialog.Builder(this)
            .setTitle(if (accepted == null) R.string.certificate_first_title else R.string.certificate_changed_title)
            .setMessage(text.trimEnd())
            .setPositiveButton(if (accepted == null) R.string.trust else R.string.trust_new) { _, _ -> trusted = true }
            .setNegativeButton(R.string.cancel, null)
            .create()
        val question = CertificateQuestion(shown, dialog)
        question.waiting += handler
        certificateQuestion = question
        dialog.setCanceledOnTouchOutside(false)
        dialog.setOnDismissListener {                            // any other way out is a no
            certificateQuestion = null
            if (trusted) {
                store.accept(asked, shown)
                if (status.isVisible) status.postDelayed(tooLate, TIMEOUT_MS)
                question.waiting.forEach(SslErrorHandler::proceed)
            } else {
                question.waiting.forEach(SslErrorHandler::cancel)
                fail(getString(R.string.not_trusted), getString(R.string.certificate_refused))
            }
        }
        dialog.show()
    }

    private fun SpannableStringBuilder.appendFingerprint(fingerprint: String) {
        val lines = fingerprint.split(':').chunked(8).joinToString("\n") { it.joinToString(":") }
        append("\n\n").append(lines, TypefaceSpan("monospace"), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE).append("\n\n")
    }

    /** The certificate itself: a getter for it exists only since Android 10. */
    private fun derOf(certificate: SslCertificate): ByteArray? = SslCertificate.saveState(certificate)?.getByteArray("x509-certificate")

    // ---- location, photos -------------------------------------------------

    private inner class Chrome : WebChromeClient() {
        override fun onGeolocationPermissionsShowPrompt(origin: String, callback: GeolocationPermissions.Callback) {
            // Not remembered by the WebView: Android's own permission is what counts.
            val answer = { allowed: Boolean -> callback.invoke(origin, allowed, false) }
            when {
                ServerAddress.of(origin) != server || !server.secure -> answer(false)
                LOCATION.any { ContextCompat.checkSelfPermission(this@MainActivity, it) == PackageManager.PERMISSION_GRANTED } -> answer(true)
                else -> {
                    locationAnswer?.invoke(false)
                    locationAnswer = answer
                    askLocation.launch(LOCATION)
                }
            }
        }

        override fun onShowFileChooser(view: WebView, answer: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
            filesAnswer?.onReceiveValue(null)
            filesAnswer = answer
            val type = params.acceptTypes.singleOrNull()?.takeIf { '/' in it } ?: "*/*"
            try {
                when {
                    params.isCaptureEnabled && type.startsWith("image/") -> {
                        photo = "${System.currentTimeMillis()}.jpg"
                        takePhoto.launch(photoUri())
                    }
                    params.mode == FileChooserParams.MODE_OPEN_MULTIPLE -> pickFiles.launch(type)
                    else -> pickFile.launch(type)
                }
            } catch (_: ActivityNotFoundException) {
                giveFiles(emptyList())
                say(R.string.no_app)
            }
            return true
        }
    }

    private fun giveFiles(files: List<Uri>) {
        filesAnswer?.onReceiveValue(files.toTypedArray().ifEmpty { null })
        filesAnswer = null
    }

    /** In the cache, and deleted at the next start: the page reads the file when it needs it. */
    private fun photoUri(): Uri {
        val folder = File(cacheDir, "camera").apply { mkdirs() }
        return FileProvider.getUriForFile(this, "$packageName.files", File(folder, photo ?: "photo.jpg"))
    }

    // ---- downloads --------------------------------------------------------

    /** The bridge exists only in pages of this server: the WebView itself sees to that, frame by frame. */
    private fun allowDownloads(view: WebView) {
        val only = setOf(server.origin)
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) return
        WebViewCompat.addWebMessageListener(view, BRIDGE, only) { _, message, _, isMainFrame, _ -> if (isMainFrame) message.data?.let(::receiveDownload) }
        if (WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) WebViewCompat.addDocumentStartJavaScript(view, DOWNLOAD_SCRIPT, only)
    }

    private fun receiveDownload(message: String) {
        try {
            val file = JSONObject(message)
            download.writeBytes(Base64.decode(file.getString("data"), Base64.DEFAULT))
            saveDownload.launch(Intent(Intent.ACTION_CREATE_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE)
                .setType(file.optString("type").substringBefore(';').ifEmpty { "application/octet-stream" })
                .putExtra(Intent.EXTRA_TITLE, file.optString("name")))
        } catch (_: ActivityNotFoundException) {
            say(R.string.no_app)
        } catch (_: Exception) {                                 // no data, or no room for it
            say(R.string.not_saved)
        }
    }

    private fun writeDownload(target: Uri) {
        thread {                                                 // the place may be in the cloud
            val done = runCatching {
                contentResolver.openOutputStream(target, "wt")!!.use { out -> download.inputStream().use { it.copyTo(out) } }
            }.isSuccess
            download.delete()
            runOnUiThread { say(if (done) R.string.saved else R.string.not_saved) }
        }
    }

    // ---- links, Back ------------------------------------------------------

    private fun openOutside(url: Uri) {
        if (url.scheme?.lowercase() !in listOf("http", "https", "mailto", "geo")) return
        try {
            startActivity(Intent(Intent.ACTION_VIEW, url).addCategory(Intent.CATEGORY_BROWSABLE))
        } catch (_: ActivityNotFoundException) {
            say(R.string.no_app)
        }
    }

    /** First what is open over the map, then the page's history, then out of the app. */
    private val back = object : OnBackPressedCallback(true) {
        override fun handleOnBackPressed() {
            val view = web
            if (view == null || status.isVisible || askingPage) return leave()   // askingPage: the page does not answer
            askingPage = true
            view.evaluateJavascript(CLOSE_SCRIPT) { closed ->
                askingPage = false
                when {
                    closed == "true" || view !== web -> Unit
                    view.canGoBack() -> view.goBack()
                    else -> leave()
                }
            }
        }

        private fun leave() {
            isEnabled = false
            onBackPressedDispatcher.onBackPressed()
            isEnabled = true
        }
    }

    private fun say(text: Int) = Toast.makeText(this, text, Toast.LENGTH_LONG).show()

    private companion object {
        const val ACTION_SERVERS = "it.giacomos.treemaps.SERVERS"
        const val TIMEOUT_MS = 20_000L
        val LOCATION = arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION)
    }
}
