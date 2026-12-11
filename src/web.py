"""HTTP entry point for the calculator and its controlled release."""

import atexit
import json
import logging
import os
from pathlib import Path
from urllib.parse import parse_qs

from main import calculator

FLAG_KEY = "calculatorMultiply"
LOGGER = logging.getLogger("gunicorn.error")
CALCULATOR = calculator()
DEMO_HTML = Path(__file__).with_name("demo.html").read_bytes()


def configcat_evaluator():
    sdk_key = os.getenv("CONFIGCAT_SDK_KEY")
    if not sdk_key:
        return lambda demo_id: False

    import configcatclient
    from configcatclient.user import User

    client = configcatclient.get(sdk_key)
    atexit.register(client.close)

    def enabled(demo_id):
        user = User(demo_id) if demo_id else None
        return client.get_value(FLAG_KEY, False, user)

    return enabled


def calculator_app(is_multiplication_enabled):
    operations = {
        "/add": CALCULATOR.sum,
        "/subtract": CALCULATOR.resta,
        "/multiply": CALCULATOR.multiply,
    }

    def handle(method, path, query):
        if method != "GET":
            return "405 Method Not Allowed", {"error": "use GET"}
        if path == "/health":
            return "200 OK", {"status": "ok"}
        if path == "/":
            return "200 OK", {
                "service": "calculator",
                "examples": ["/add?a=2&b=3", "/subtract?a=5&b=2"],
            }
        if path not in operations:
            return "404 Not Found", {"error": "route not found"}

        try:
            params = parse_qs(query, keep_blank_values=True, max_num_fields=8)
            a = int(params["a"][0])
            b = int(params["b"][0])
        except (KeyError, ValueError):
            return "400 Bad Request", {"error": "a and b must be integers"}

        if path == "/multiply":
            demo_id = params.get("demo_id", [""])[0][:128]
            enabled = is_multiplication_enabled(demo_id)
            LOGGER.info("feature=%s enabled=%s", FLAG_KEY, enabled)
            if not enabled:
                return "404 Not Found", {"error": "route not found"}
        return "200 OK", {"result": operations[path](a, b)}

    def app(environ, start_response):
        method = environ["REQUEST_METHOD"]
        path = environ["PATH_INFO"]
        if method == "GET" and (
            path == "/demo" or (path == "/" and "text/html" in environ.get("HTTP_ACCEPT", ""))
        ):
            status, body, content_type = "200 OK", DEMO_HTML, "text/html; charset=utf-8"
        else:
            status, data = handle(method, path, environ["QUERY_STRING"])
            body = json.dumps(data).encode("utf-8")
            content_type = "application/json"
        headers = [
            ("Content-Type", content_type),
            ("Content-Length", str(len(body))),
            ("Cache-Control", "no-store"),
        ]
        if path == "/":
            headers.append(("Vary", "Accept"))
        if status.startswith("405"):
            headers.append(("Allow", "GET"))
        start_response(status, headers)
        return [body]

    return app


application = calculator_app(configcat_evaluator())
