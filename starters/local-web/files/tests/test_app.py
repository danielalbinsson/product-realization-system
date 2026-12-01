from http.client import HTTPConnection
import json
import threading
import unittest

from app import make_server, PROJECT_NAME


class StarterHTTPTests(unittest.TestCase):
    def setUp(self):
        self.server = make_server()
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.cleanup_server)

    def cleanup_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.assertFalse(self.thread.is_alive(), "Test server must stop")

    def get(self, path):
        connection = HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=3)
        try:
            connection.request("GET", path)
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def test_home_is_html(self):
        status, body = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn(b"<html", body.lower())

    def test_health_names_this_project(self):
        status, body = self.get("/health")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"status": "ok", "project": PROJECT_NAME})

    def test_unknown_path_is_not_a_file_reader(self):
        self.assertEqual(self.get("/../../app.py")[0], 404)


if __name__ == "__main__":
    unittest.main()
