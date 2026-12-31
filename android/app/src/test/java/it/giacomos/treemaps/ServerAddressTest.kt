package it.giacomos.treemaps

import it.giacomos.treemaps.ServerAddress.Parsed
import it.giacomos.treemaps.ServerAddress.Problem
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ServerAddressTest {
    private fun typed(host: String, port: String = "8443", secure: Boolean = true) =
        when (val parsed = ServerAddress.parse(secure, host, port)) {
            is Parsed.Ok -> parsed.address.origin
            is Parsed.Bad -> parsed.problem.name
        }

    @Test fun addressesAndNames() {
        assertEquals("https://192.168.205.245:8443", typed("192.168.205.245"))
        assertEquals("http://192.168.205.245:8000", typed(" 192.168.205.245 ", "8000", secure = false))
        assertEquals("https://dal.local:8443", typed("Dal.Local"))
        assertEquals("https://dal:8443", typed("dal"))
        assertEquals("https://my-server.example.org:8443", typed("my-server.example.org."))
    }

    @Test fun usualPortsAreNotWritten() {
        assertEquals("https://example.org", typed("example.org", "443"))
        assertEquals("https://example.org", typed("example.org", ""))
        assertEquals("http://example.org", typed("example.org", "80", secure = false))
        assertEquals("http://example.org:443", typed("example.org", "443", secure = false))
    }

    @Test fun aWholeAddressInTheHostField() {
        assertEquals("http://10.0.0.2:8000", typed("http://10.0.0.2:8000/", "8443"))
        assertEquals("https://example.org", typed("HTTPS://example.org", "8443", secure = false))
        assertEquals("https://10.0.0.2:9000", typed("10.0.0.2:9000", "8443"))
    }

    @Test fun badHosts() {
        for (host in listOf("", " ", "192.168.1", "192.168.1.256", "192.168.1.1.1", "192.168.01.1", "1234", "0x7f.1", "a b", "a_b", "-a", "a-", "a..b", ".a",
            "ftp://10.0.0.2", "user@10.0.0.2", "10.0.0.2/map", "https://", "https://a/b", "a?b", "a\\b", "x".repeat(64), "perché.it")) {
            assertEquals(host, Problem.HOST.name, typed(host))
        }
    }

    @Test fun badPorts() {
        for (port in listOf("0", "65536", "99999999999", "-1", "+80", "80a", "8 0", "٣")) assertEquals(port, Problem.PORT.name, typed("10.0.0.2", port))
        assertEquals(Problem.PORT.name, typed("10.0.0.2:"))
        assertEquals(Problem.PORT.name, typed("10.0.0.2:80:80"))
    }

    @Test fun serverOfAPage() {
        val home = ServerAddress.DEFAULT
        assertEquals(home, ServerAddress.of("https://192.168.205.245:8443"))
        assertEquals(home, ServerAddress.of("https://192.168.205.245:8443/?genus=Larix&area=IT#x"))
        assertEquals(home, ServerAddress.of("HTTPS://192.168.205.245:8443/a\nb"))
        assertEquals(ServerAddress(true, "doi.org", 443), ServerAddress.of("https://doi.org/10.15468/abc"))
        for (other in listOf("http://192.168.205.245:8443/", "https://192.168.205.245/", "https://192.168.205.245:8000/", "https://192.168.205.245.evil.org:8443/")) {
            assertTrue(other, ServerAddress.of(other) != home)
        }
        for (odd in listOf(null, "", "about:blank", "javascript:alert(1)", "blob:https://192.168.205.245:8443/1", "file:///sdcard/x", "intent://x",
            "https://192.168.205.245:8443@evil.org/", "https://evil.org\\@192.168.205.245:8443/", "https:///x", "https://[::1]:8443/")) {
            assertNull(odd, ServerAddress.of(odd))
        }
    }

    @Test fun defaultIsSecure() = assertTrue(ServerAddress.DEFAULT.secure)
}
