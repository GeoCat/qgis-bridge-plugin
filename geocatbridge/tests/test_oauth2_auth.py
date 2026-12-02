"""
Unit tests for the Basic and OAuth2 request authentication of CatalogServerBase.
The QGIS auth manager is mocked. Run with the Python interpreter of QGIS:

    python -m unittest geocatbridge.tests.test_oauth2_auth
"""
import unittest
from unittest import mock

from requests import RequestException
from requests.auth import HTTPBasicAuth

from geocatbridge.servers import bases
from geocatbridge.utils import feedback


class DummyServer(bases.CatalogServerBase):
    """ Minimal concrete server, because CatalogServerBase is abstract. """

    @staticmethod
    def getLabel() -> str:
        return "Dummy"

    @staticmethod
    def getWidgetClass():
        return None

    def getSettings(self) -> dict:
        return {}

    def testConnection(self, errors: set) -> bool:
        return True


def _auth_manager(method: str, header: bytes = b"", username: str = "user", password: str = "pwd"):
    """ Returns a mocked QgsAuthManager for an auth config that uses the given method. """

    def load_config(authid, config, full):
        config.setMethod(method)
        config.setConfig("username", username)
        config.setConfig("password", password)
        return True

    def update_request(request, authid):
        if header:
            request.setRawHeader(b"Authorization", header)
        return True

    manager = mock.Mock()
    manager.loadAuthenticationConfig.side_effect = load_config
    manager.updateNetworkRequest.side_effect = update_request
    return manager


class AuthHeaderTests(unittest.TestCase):

    def _request(self, manager):
        """ Sends a request with a mocked auth manager and returns the keyword arguments of the HTTP call. """
        with mock.patch.object(bases.QgsApplication, "authManager", return_value=manager), \
                mock.patch.object(feedback, "iface"), \
                mock.patch.object(bases.BridgeSession, "get") as get:
            server = DummyServer("test", "cfg1234", "https://geoserver.example.org/geoserver")
            server.request("https://geoserver.example.org/geoserver/rest/about/version.json")
        return get.call_args.kwargs

    def test_basic_config_uses_basic_auth(self):
        kwargs = self._request(_auth_manager("Basic"))
        self.assertEqual(HTTPBasicAuth("user", "pwd"), kwargs["auth"])
        self.assertNotIn("Authorization", kwargs["headers"])

    def test_oauth2_config_uses_bearer_header(self):
        manager = _auth_manager("OAuth2", b"Bearer abc123")
        kwargs = self._request(manager)
        self.assertEqual("Bearer abc123", kwargs["headers"]["Authorization"])
        self.assertIsNone(kwargs["auth"])
        manager.updateNetworkRequest.assert_called_once()
        self.assertEqual("cfg1234", manager.updateNetworkRequest.call_args.args[1])

    def test_oauth2_config_without_header_fails(self):
        with self.assertRaises(RequestException):
            self._request(_auth_manager("OAuth2"))

    def test_basic_config_is_not_sent_to_oauth2_path(self):
        manager = _auth_manager("Basic", b"Basic should-be-ignored")
        self._request(manager)
        manager.updateNetworkRequest.assert_not_called()


if __name__ == "__main__":
    unittest.main()
