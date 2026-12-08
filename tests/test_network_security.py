from concurrent.futures import ThreadPoolExecutor
import hashlib
import unittest

from ce_connection.network.security import OneTimeToken, certificate_sha256, verify_certificate_pin


class PinTests(unittest.TestCase):
    def test_full_pin_required_and_colon_display_supported(self):
        der = b"test fixture, not an X509 certificate"
        digest = hashlib.sha256(der).hexdigest()
        display = ":".join(digest[i:i+2] for i in range(0, 64, 2)).upper()
        self.assertEqual(certificate_sha256(der), digest)
        self.assertTrue(verify_certificate_pin(der, display))
        self.assertFalse(verify_certificate_pin(b"other", digest))
        self.assertFalse(verify_certificate_pin(der, digest[:16]))
        self.assertFalse(verify_certificate_pin(der, "z" * 64))

    def test_invalid_certificate_size_is_rejected(self):
        for value in (b"", b"x" * 65537, "not bytes"):
            with self.assertRaises(ValueError):
                certificate_sha256(value)


class TokenTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.vault = OneTimeToken(clock=lambda: self.now)

    def test_token_is_hidden_and_consumed_once(self):
        secret = self.vault.issue()
        self.assertRegex(secret.token, r"^[A-Z2-7]{26}$")
        self.assertNotIn(secret.token, repr(secret))
        self.assertTrue(self.vault.consume(secret.token))
        self.assertFalse(self.vault.consume(secret.token))

    def test_deadline_and_new_issue_invalidate_old_token(self):
        first = self.vault.issue()
        second = self.vault.issue()
        self.assertNotEqual(first.token, second.token)
        self.assertFalse(self.vault.consume(first.token))
        self.now += 120
        self.assertFalse(self.vault.consume(second.token))

    def test_failed_guess_limit_requires_explicit_new_issue(self):
        secret = self.vault.issue()
        for _ in range(5):
            self.assertFalse(self.vault.consume("bad"))
        self.assertFalse(self.vault.consume(secret.token))
        self.assertTrue(self.vault.consume(self.vault.issue().token))

    def test_four_bad_guesses_still_allow_correct_token(self):
        secret = self.vault.issue()
        for value in (None, "é" * 26, "x" * 10000, ""):
            self.assertFalse(self.vault.consume(value))
        self.assertTrue(self.vault.consume(secret.token))

    def test_concurrent_consumption_has_one_winner(self):
        secret = self.vault.issue()
        with ThreadPoolExecutor(max_workers=8) as workers:
            outcomes = list(workers.map(self.vault.consume, [secret.token] * 16))
        self.assertEqual(sum(outcomes), 1)

    def test_revoke(self):
        secret = self.vault.issue()
        self.vault.revoke()
        self.assertFalse(self.vault.consume(secret.token))

    def test_invalid_options(self):
        for ttl in (True, 0, -1, float("nan"), float("inf"), 601):
            with self.assertRaises(ValueError):
                OneTimeToken(ttl=ttl)
        for failures in (True, 0, 11):
            with self.assertRaises(ValueError):
                OneTimeToken(max_failures=failures)
