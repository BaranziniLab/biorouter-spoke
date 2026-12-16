"""Connection settings: no credentials in the package, gateway by default (0.5.3), login required (0.5.5)."""
import ssl
import unittest
from pathlib import Path

from spokeagent import query_backend as backend

SRC = Path(__file__).resolve().parents[1] / 'src' / 'spokeagent'


class ConfigTests(unittest.TestCase):
    def test_no_login_is_refused_with_a_clear_message(self):
        with self.assertRaises(ValueError) as caught:
            backend.from_environment({})
        self.assertIn('KNOWLEDGE_GRAPH_USERNAME', str(caught.exception))
        self.assertFalse(hasattr(backend, 'PUBLIC_PASSWORD'))

    def test_gateway_login_with_pinned_certificate(self):
        values = backend.from_environment({'KNOWLEDGE_GRAPH_USERNAME': 'beta', 'KNOWLEDGE_GRAPH_PASSWORD': 'x'})
        self.assertEqual(values['uri'], backend.GATEWAY_URI)
        self.assertEqual((values['username'], values['password']), ('beta', 'x'))
        self.assertEqual(values['database'], 'spoke')
        self.assertIn('BEGIN CERTIFICATE', values['ca_pem'])
        self.assertIsInstance(backend.driver_options(values)['ssl_context'], ssl.SSLContext)

    def test_legacy_passcode_is_not_a_login(self):
        with self.assertRaises(ValueError):
            backend.from_environment({'SPOKEAGENT_PASSCODE': 'legacy-passcode'})

    def test_username_without_password_is_refused(self):
        with self.assertRaises(ValueError):
            backend.from_environment({'KNOWLEDGE_GRAPH_USERNAME': 'beta'})

    def test_personal_gateway_account(self):
        values = backend.from_environment({'KNOWLEDGE_GRAPH_USERNAME': 'ilan', 'KNOWLEDGE_GRAPH_PASSWORD': 'x'})
        self.assertEqual((values['uri'], values['username'], values['database']), (backend.GATEWAY_URI, 'ilan', 'spoke'))
        self.assertIn('ca_pem', values)

    def test_other_server_needs_its_own_credentials_and_is_not_pinned(self):
        with self.assertRaises(ValueError):
            backend.from_environment({'KNOWLEDGE_GRAPH_URI': 'bolt://localhost:7687'})
        values = backend.from_environment({'KNOWLEDGE_GRAPH_URI': 'bolt://localhost:7687', 'KNOWLEDGE_GRAPH_USERNAME': 'u', 'KNOWLEDGE_GRAPH_PASSWORD': 'p'})
        self.assertEqual(values['database'], 'neo4j')
        self.assertNotIn('ca_pem', values)
        self.assertEqual(backend.driver_options(values), {})

    def test_pinned_certificate_rejects_secure_schemes(self):
        with self.assertRaises(ValueError):
            backend.check_credentials(dict(uri='bolt+s://h:7688', username='u', password='p', database='d', ca_pem='x'))

    def test_no_obscured_strings_in_package(self):
        """The passcode-decoding path is gone for good."""
        for path in SRC.rglob('*.py'):
            text = path.read_text()
            self.assertNotIn('b64decode', text, path.name)


if __name__ == '__main__':
    unittest.main()
