package it.giacomos.treemaps

import it.giacomos.treemaps.CertificateDecision.ACCEPT
import it.giacomos.treemaps.CertificateDecision.ASK_CHANGED
import it.giacomos.treemaps.CertificateDecision.ASK_FIRST
import it.giacomos.treemaps.CertificateDecision.REFUSE
import org.junit.Assert.assertEquals
import org.junit.Test

class CertificateTest {
    private val home = ServerAddress.DEFAULT

    @Test fun asksAtFirstThenRemembers() {
        assertEquals(ASK_FIRST, decideCertificate(home, home, "AA", null))
        assertEquals(ACCEPT, decideCertificate(home, home, "AA", "AA"))
    }

    @Test fun asksAgainWhenItChanges() = assertEquals(ASK_CHANGED, decideCertificate(home, home, "BB", "AA"))

    @Test fun refusesEveryOtherServer() {
        for (other in listOf(null, home.copy(host = "192.168.205.246"), home.copy(port = 443), home.copy(secure = false))) {
            assertEquals(REFUSE, decideCertificate(home, other, "AA", "AA"))
            assertEquals(REFUSE, decideCertificate(home, other, "AA", null))
        }
    }

    @Test fun refusesWhatItCannotRead() {
        assertEquals(REFUSE, decideCertificate(home, home, null, null))
        assertEquals(REFUSE, decideCertificate(home, home, null, "AA"))
    }

    @Test fun fingerprintIsWrittenAsOpensslDoes() = assertEquals(
        "BA:78:16:BF:8F:01:CF:EA:41:41:40:DE:5D:AE:22:23:B0:03:61:A3:96:17:7A:9C:B4:10:FF:61:F2:00:15:AD",
        fingerprint("abc".toByteArray()))
}
