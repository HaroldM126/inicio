import json
import unittest
from wsgiref.util import setup_testing_defaults
from wsgiref.validate import validator

from web import application, calculator_app


def request(app, path, query="", method="GET", accept="application/json"):
    environ = {}
    setup_testing_defaults(environ)
    environ.update(PATH_INFO=path, QUERY_STRING=query, REQUEST_METHOD=method)
    environ["HTTP_ACCEPT"] = accept
    responses = []

    def start_response(status, headers, exc_info=None):
        responses.append((status, dict(headers)))

    response = validator(app)(environ, start_response)
    try:
        body = b"".join(response)
    finally:
        response.close()
    status, headers = responses[0]
    data = json.loads(body) if headers["Content-Type"] == "application/json" else body
    return int(status.split()[0]), headers, data


class ReleaseTest(unittest.TestCase):
    def test_demo_page_and_json_root(self):
        for path, accept in (("/", "text/html"), ("/demo", "application/json")):
            with self.subTest(path=path):
                status, headers, body = request(application, path, accept=accept)
                self.assertEqual(status, 200)
                self.assertEqual(headers["Content-Type"], "text/html; charset=utf-8")
                self.assertIn(b'id="calculator"', body)
        status, headers, data = request(application, "/")
        self.assertEqual((status, data["service"]), (200, "calculator"))
        self.assertEqual(headers["Vary"], "Accept")

    def test_public_routes_work_with_flag_off(self):
        for path, query, expected in (
            ("/health", "", {"status": "ok"}),
            ("/add", "a=2&b=3", {"result": 5}),
            ("/subtract", "a=5&b=2", {"result": 3}),
        ):
            with self.subTest(path=path):
                status, _, data = request(application, path, query)
                self.assertEqual((status, data), (200, expected))

    def test_invalid_request(self):
        self.assertEqual(request(application, "/multiply", "a=x&b=2")[0], 400)
        status, headers, _ = request(application, "/health", method="POST")
        self.assertEqual((status, headers["Allow"]), (405, "GET"))

    def test_simulated_release_and_rollback(self):
        enabled_ids = set()
        app = calculator_app(lambda demo_id: demo_id in enabled_ids)
        internal_query = "a=6&b=7&demo_id=taller6-interno"
        control_query = "a=6&b=7&demo_id=taller6-control"

        self.assertEqual(request(app, "/multiply", internal_query)[0], 404)
        enabled_ids.add("taller6-interno")
        status, headers, data = request(app, "/multiply", internal_query)
        self.assertEqual((status, data), (200, {"result": 42}))
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(request(app, "/multiply", control_query)[0], 404)
        self.assertEqual(request(app, "/multiply", "a=6&b=7")[0], 404)
        enabled_ids.clear()
        self.assertEqual(request(app, "/multiply", internal_query)[0], 404)


if __name__ == "__main__":
    unittest.main()
