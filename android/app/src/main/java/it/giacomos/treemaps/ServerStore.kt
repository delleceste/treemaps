package it.giacomos.treemaps

import android.content.Context
import androidx.core.content.edit

/** The servers the user added, the one in use, and the certificate accepted for each. */
class ServerStore(context: Context) {
    private val prefs = context.getSharedPreferences("servers", Context.MODE_PRIVATE)

    private var added: List<ServerAddress>
        get() = prefs.getString("added", null).orEmpty().lines().mapNotNull(ServerAddress::of)
        set(value) = prefs.edit { putString("added", value.joinToString("\n") { it.origin }) }

    /** The default one first. It is always there. */
    val all: List<ServerAddress>
        get() = (listOf(ServerAddress.DEFAULT) + added).distinct()

    /** Kept only when it is not the default, so that a new default in a later version is followed. */
    var selected: ServerAddress
        get() = ServerAddress.of(prefs.getString("selected", null))?.takeIf { it in all } ?: ServerAddress.DEFAULT
        set(value) = prefs.edit { if (value == ServerAddress.DEFAULT) remove("selected") else putString("selected", value.origin) }

    fun add(server: ServerAddress) {
        added = added + server
    }

    fun replace(old: ServerAddress, new: ServerAddress) {
        if (old == new) return
        val wasSelected = selected == old
        added = added.map { if (it == old) new else it }
        accept(old, null)
        if (wasSelected) selected = new
    }

    fun remove(server: ServerAddress) {
        added = added - server
        accept(server, null)
    }

    fun accepted(server: ServerAddress): String? = prefs.getString("certificate ${server.origin}", null)

    fun accept(server: ServerAddress, fingerprint: String?) = prefs.edit { putString("certificate ${server.origin}", fingerprint) }
}
