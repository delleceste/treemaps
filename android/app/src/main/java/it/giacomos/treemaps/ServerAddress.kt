package it.giacomos.treemaps

/** Where a Treemaps server is. Two addresses are the same server when their [origin] is the same, as for a browser. */
data class ServerAddress(val secure: Boolean, val host: String, val port: Int) {

    /** As browsers write it: lower case, and without the port when it is the usual one. */
    val origin: String
        get() = (if (secure) "https://" else "http://") + host + if (port == usualPort(secure)) "" else ":$port"

    override fun toString() = origin

    enum class Problem { HOST, PORT }

    sealed interface Parsed {
        data class Ok(val address: ServerAddress) : Parsed
        data class Bad(val problem: Problem) : Parsed
    }

    companion object {
        /** The server the app opens at first. Must be https, or the page cannot use the location. */
        val DEFAULT = ServerAddress(true, "192.168.205.245", 8443)

        private fun usualPort(secure: Boolean) = if (secure) 443 else 80

        private val URL = Regex("""(https?)://([^/?#@\\:\s]+)(?::(\d{1,5}))?(?:[/?#].*)?""", setOf(RegexOption.IGNORE_CASE, RegexOption.DOT_MATCHES_ALL))
        private val LABEL = Regex("[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")

        /**
         * What the user typed. A whole address pasted in the host field is understood too: its scheme and port then
         * win over the other fields. An empty port is the usual one of the scheme.
         */
        fun parse(secure: Boolean, hostText: String, portText: String): Parsed {
            var rest = hostText.trim().lowercase()
            var isSecure = secure
            var port = portText.trim()
            val scheme = rest.substringBefore("://", "")
            if (scheme.isNotEmpty()) {
                if (scheme != "http" && scheme != "https") return Parsed.Bad(Problem.HOST)
                isSecure = scheme == "https"
                rest = rest.substringAfter("://")
                port = ""
            }
            rest = rest.removeSuffix("/")
            if (':' in rest) {
                port = rest.substringAfter(':')
                rest = rest.substringBefore(':')
                if (port.isEmpty()) return Parsed.Bad(Problem.PORT)
            }
            rest = rest.removeSuffix(".")
            if (!isHost(rest)) return Parsed.Bad(Problem.HOST)
            val number = if (port.isEmpty()) usualPort(isSecure) else port.takeIf { p -> p.all { it in '0'..'9' } }?.toIntOrNull()
            if (number == null || number !in 1..65535) return Parsed.Bad(Problem.PORT)
            return Parsed.Ok(ServerAddress(isSecure, rest, number))
        }

        /** The server a page address belongs to, or null if it is not plain http(s) or looks odd. */
        fun of(url: String?): ServerAddress? {
            val (scheme, host, port) = URL.matchEntire(url ?: return null)?.destructured ?: return null
            return (parse(scheme.equals("https", ignoreCase = true), host, port) as? Parsed.Ok)?.address
        }

        /** An IPv4 address, or a name of letters, digits and hyphens. A name cannot end in a number: browsers read that as an address. */
        private fun isHost(host: String): Boolean {
            val labels = host.split('.')
            val last = labels.last()
            if (last.isNotEmpty() && last.all { it in '0'..'9' } || last.startsWith("0x")) {
                return labels.size == 4 && labels.all { l -> l.length in 1..3 && l.all { it in '0'..'9' } && l.toInt() <= 255 && (l == "0" || l[0] != '0') }
            }
            return host.length <= 253 && labels.all(LABEL::matches)
        }
    }
}
