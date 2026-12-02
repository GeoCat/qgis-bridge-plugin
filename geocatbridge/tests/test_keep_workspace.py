"""
Unit tests: the keepWorkspace option of a GeoServer connection. The REST API of GeoServer is mocked.
Run with the Python interpreter of QGIS:

    python -m unittest geocatbridge.tests.test_keep_workspace
"""
import json
import unittest
from unittest import mock

import requests

from geocatbridge.servers.models import geoserver
from geocatbridge.utils import feedback

URL = "https://geoserver.example.org/geoserver"


def _response(status: int, body=None) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response._content = b"null" if body is None else json.dumps(body).encode()
    response.url = URL
    return response


class KeepWorkspaceTests(unittest.TestCase):

    def setUp(self):
        # No QGIS auth manager runs in a unit test.
        patches = [mock.patch.object(feedback, "iface"),
                   mock.patch.object(geoserver.GeoserverServer, "getCredentials", return_value=("", ""))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.calls = []

    def _server(self, keep: bool) -> geoserver.GeoserverServer:
        server = geoserver.GeoserverServer("test", url=URL, keepWorkspace=keep)
        server.setFixedWorkspace("shared")
        return server

    def _api(self, server, workspaces, post_status=201):
        """ A REST API that lists `workspaces` and answers a POST of a workspace with `post_status`. """

        def request(url, method="get", data=None, **kwargs):
            self.calls.append((method.lower(), url))
            if method.lower() == "get" and url.endswith("/workspaces.json"):
                return _response(200, {"workspaces": {"workspace": [{"name": w} for w in workspaces]}})
            if method.lower() == "post" and url.endswith("/workspaces"):
                result = _response(post_status)
                result.raise_for_status()
                return result
            raise AssertionError(f"unexpected {method} {url}")

        return mock.patch.object(server, "request", side_effect=request)

    def test_default_clears_the_workspace(self):
        server = self._server(keep=False)
        with self._api(server, ["shared"]), mock.patch.object(server, "clearWorkspace") as clear:
            server.prepareForPublishing(only_symbology=False)
        clear.assert_called_once()

    def test_keep_publishes_into_an_existing_workspace_without_changes(self):
        server = self._server(keep=True)
        with self._api(server, ["shared"]):
            server.prepareForPublishing(only_symbology=False)
        self.assertEqual([], [c for c in self.calls if c[0] != "get"])

    def test_keep_creates_a_missing_workspace(self):
        server = self._server(keep=True)
        with self._api(server, []):
            server.prepareForPublishing(only_symbology=False)
        self.assertIn(("post", f"{URL}/rest/workspaces"), self.calls)

    def test_a_forbidden_workspace_names_the_allowed_ones(self):
        server = self._server(keep=True)
        with self._api(server, ["other"], post_status=403), self.assertRaises(Exception) as context:
            server.prepareForPublishing(only_symbology=False)
        self.assertIn("'shared'", str(context.exception))
        self.assertIn("other", str(context.exception))

    def test_keep_skips_the_overwrite_question(self):
        server = self._server(keep=True)
        with self._api(server, ["shared"]), \
                mock.patch.object(server, "showQuestionBox") as question, \
                mock.patch.object(server, "checkMinGeoserverVersion"), \
                mock.patch.object(server, "retrieveImporterVersion"):
            server.validateBeforePublication(set(), [], only_symbology=False)
        question.assert_not_called()


if __name__ == "__main__":
    unittest.main()
