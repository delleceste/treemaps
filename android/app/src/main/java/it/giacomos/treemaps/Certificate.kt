package it.giacomos.treemaps

import java.security.MessageDigest

/** What to do with a certificate that Android does not trust by itself. */
enum class CertificateDecision { ACCEPT, ASK_FIRST, ASK_CHANGED, REFUSE }

/**
 * Only the configured server may have such a certificate, and only the very one the user accepted for it.
 *
 * @param page the server in use
 * @param asked the server that showed the certificate
 * @param shown fingerprint of that certificate, null if it could not be read
 * @param accepted the fingerprint the user accepted for the server in use, null if none yet
 */
fun decideCertificate(page: ServerAddress, asked: ServerAddress?, shown: String?, accepted: String?): CertificateDecision = when {
    asked != page || !page.secure || shown == null -> CertificateDecision.REFUSE
    accepted == null -> CertificateDecision.ASK_FIRST
    accepted == shown -> CertificateDecision.ACCEPT
    else -> CertificateDecision.ASK_CHANGED
}

/** SHA-256 of a DER certificate, written as `openssl x509 -fingerprint -sha256` does. */
fun fingerprint(der: ByteArray): String =
    MessageDigest.getInstance("SHA-256").digest(der).joinToString(":") { "%02X".format(it) }
