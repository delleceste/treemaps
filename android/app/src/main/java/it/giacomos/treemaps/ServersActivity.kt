package it.giacomos.treemaps

import android.app.AlertDialog
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.RadioButton
import android.widget.TextView
import androidx.activity.ComponentActivity
import androidx.activity.enableEdgeToEdge
import androidx.core.view.isVisible

/** The list of servers: choose, add, edit, remove. RESULT_OK means that one was chosen. */
class ServersActivity : ComponentActivity() {
    private lateinit var store: ServerStore

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContentView(R.layout.activity_servers)
        findViewById<View>(R.id.root).keepOffSystemBars()
        store = ServerStore(this)
        findViewById<Button>(R.id.add).setOnClickListener { edit(null) }
        show()
    }

    private fun show() {
        val list = findViewById<LinearLayout>(R.id.list)
        list.removeAllViews()
        for (server in store.all) {
            val row = layoutInflater.inflate(R.layout.row_server, list, false) as ViewGroup
            val isDefault = server == ServerAddress.DEFAULT
            row.findViewById<RadioButton>(R.id.choose).apply {
                text = server.origin
                isChecked = server == store.selected
                setOnClickListener {
                    store.selected = server
                    setResult(RESULT_OK)
                    finish()
                }
            }
            row.findViewById<TextView>(R.id.note).apply {
                text = listOfNotNull(
                    if (isDefault) getString(R.string.default_server) else null,
                    if (server.secure) null else getString(R.string.http_note),
                ).joinToString("\n")
                isVisible = text.isNotEmpty()
            }
            row.findViewById<View>(R.id.actions).isVisible = !isDefault
            row.findViewById<Button>(R.id.edit).apply {
                contentDescription = getString(R.string.edit_what, server.origin)
                setOnClickListener { edit(server) }
            }
            row.findViewById<Button>(R.id.remove).apply {
                contentDescription = getString(R.string.remove_what, server.origin)
                setOnClickListener { remove(server) }
            }
            list.addView(row)
        }
    }

    private fun remove(server: ServerAddress) {
        AlertDialog.Builder(this)
            .setTitle(getString(R.string.remove_question, server.origin))
            .setMessage(R.string.remove_note)
            .setNegativeButton(R.string.cancel, null)
            .setPositiveButton(R.string.remove) { _, _ ->
                store.remove(server)
                show()
            }
            .show()
    }

    /** Adds a server, or changes [old]. */
    private fun edit(old: ServerAddress?) {
        val view = View.inflate(this, R.layout.dialog_server, null)
        val host = view.findViewById<EditText>(R.id.host)
        val port = view.findViewById<EditText>(R.id.port)
        val https = view.findViewById<RadioButton>(R.id.https)
        val httpNote = view.findViewById<View>(R.id.http_note)
        host.setText(old?.host)
        port.setText((old?.port ?: HTTPS_PORT).toString())
        (if (old?.secure == false) view.findViewById(R.id.http) else https).isChecked = true
        httpNote.isVisible = !https.isChecked
        https.setOnCheckedChangeListener { _, secure ->
            httpNote.isVisible = !secure
            // The port goes along, unless the user typed another one.
            if (port.text.toString() == (if (secure) HTTP_PORT else HTTPS_PORT).toString()) port.setText((if (secure) HTTPS_PORT else HTTP_PORT).toString())
        }

        val dialog = AlertDialog.Builder(this)
            .setTitle(if (old == null) R.string.add_server else R.string.edit_server)
            .apply { if (old != null) setMessage(R.string.edit_note) }
            .setView(view)
            .setNegativeButton(R.string.cancel, null)
            .setPositiveButton(R.string.save, null)
            .create()
        // Set here and not in the builder, whose buttons always close the dialog.
        dialog.setOnShowListener {
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                host.error = null
                port.error = null
                when (val typed = ServerAddress.parse(https.isChecked, host.text.toString(), port.text.toString())) {
                    is ServerAddress.Parsed.Bad -> {
                        val (field, text) = when (typed.problem) {
                            ServerAddress.Problem.HOST -> host to R.string.error_host
                            ServerAddress.Problem.PORT -> port to R.string.error_port
                        }
                        field.error = getString(text)
                        field.requestFocus()
                    }
                    is ServerAddress.Parsed.Ok -> {
                        val server = typed.address
                        if (server != old && server in store.all) {
                            host.error = getString(R.string.error_known)
                            host.requestFocus()
                        } else {
                            if (old == null) store.add(server) else store.replace(old, server)
                            dialog.dismiss()
                            show()
                        }
                    }
                }
            }
        }
        dialog.show()
    }

    private companion object {
        // The ports in the project's README.
        const val HTTPS_PORT = 8443
        const val HTTP_PORT = 8000
    }
}
