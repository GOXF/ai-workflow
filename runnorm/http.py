"""Optional #199 handler extension. Existing routes and authentication remain in charge."""
import json
from urllib.parse import parse_qs, urlsplit

from .handoff import routes


def adapt_refresh(code):
    """Both #199 force paths must contend with the timer, watcher and callback."""
    original = "['/usr/bin/python3',D+'/gen.py','--force']"
    updated = "['/usr/bin/flock','-n','/run/infra-gen.lock'," + original[1:]
    edits = [(original, updated, 2),
             (".returncode; last[0]=time.time()", ".returncode; last[0]=time.time() if rc==0 else 0", 1),
             ("except Exception: rc=1", "except Exception: rc=1; last[0]=0", 1),
             ("\n            last[0]=time.time()\n", "\n            if r.returncode==0: last[0]=time.time()\n", 1)]
    for old, new, count in edits:
        if code.count(old) != count:
            raise ValueError("unrecognized refresh template")
        code = code.replace(old, new)
    return code


def mount(handler, bind, clock):
    """bind supplies a request-local store and identity from server configuration."""
    class WithTasks(handler):
        def do_GET(self):
            url = urlsplit(self.path)
            if url.path != "/__tasks/brief":
                return super().do_GET()
            if not self.authed():
                return self._j(401, {"error": "login required"})
            try:
                data = fields(url.query)
            except ValueError:
                return self._j(400, {"error": "invalid query"})
            code, response = routes(*bind(self), url.path, "GET", data, clock(), True)
            if code != 200:
                return self._j(code, response)
            if data.get("kind") != "browser":
                return self._j(200, json.loads(response))
            body = response.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'none'; form-action 'self'; frame-ancestors 'none'")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if self.path != "/__tasks/handback":
                return super().do_POST()
            if not self.authed():
                return self._j(401, {"error": "login required"})
            if self.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"):
                return self._j(403, {"error": "same-origin only"})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 65536:
                    return self._j(413, {"error": "invalid size"})
                body = self.rfile.read(size).decode("utf-8")
                mime = self.headers.get_content_type()
                if mime == "application/json":
                    data = json.loads(body)
                elif mime == "application/x-www-form-urlencoded":
                    data = fields(body)
                else:
                    return self._j(415, {"error": "unsupported media"})
                if not isinstance(data, dict):
                    raise ValueError
            except (TypeError, ValueError):
                return self._j(400, {"error": "invalid body"})
            return self._j(*routes(*bind(self), self.path, "POST", data, clock(), True))

    return WithTasks


def fields(data):
    pairs = parse_qs(data, strict_parsing=True, max_num_fields=8)
    if any(len(values) != 1 for values in pairs.values()):
        raise ValueError("duplicate field")
    return {k: vals[0] for k, vals in pairs.items()}
