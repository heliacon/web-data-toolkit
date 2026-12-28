"""Serves the dashboard on this machine only."""
import errno
import http.server
import threading
import time
import traceback

from .charts import esc
from .dashboard import CSS
from .files import read_text


def serve(build, host="127.0.0.1", port=8765, max_age_minutes=60, min_refresh_minutes=0, ready=None):
    """Serve the dashboard on this machine only. GET / rebuilds the page from the data when the last build is older
    than max_age_minutes. The refresh button (a same-origin POST) rebuilds it now, at most once every
    min_refresh_minutes. On BigQuery every rebuild runs billed queries, so both limits stop an open tab, or another web
    page, from running up a bill. Only requests addressed to 127.0.0.1 or localhost are answered, so a page on another
    site cannot read the data through DNS rebinding. `build` returns the path of a new dashboard.html."""
    state = {"page": None, "built": 0.0, "tried": None, "error": None}
    lock = threading.Lock()
    headers = {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
               "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
               "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                                          "form-action 'self'; frame-ancestors 'none'; base-uri 'none'"}

    def rebuild():
        state["tried"] = time.time()
        try:
            path = build()
            state["page"], state["built"], state["error"] = read_text(path), time.time(), None
        except (Exception, SystemExit) as error:   # any failure is shown on the page, never a blank reply
            state["error"] = str(error) or type(error).__name__
            traceback.print_exc()

    def current(force=False):
        """The page text, the last error and the build time, read under the lock so no request sees a half-made build."""
        with lock:
            now = time.time()
            since = None if state["tried"] is None else now - state["tried"]
            if force:
                if since is None or since >= min_refresh_minutes * 60:
                    rebuild()
            elif since is None or since > max(max_age_minutes * 60, 30):   # at most every 30 seconds, whatever asks
                rebuild()
            return state["page"], state["error"], state["built"]

    class Handler(http.server.BaseHTTPRequestHandler):
        def _names(self):
            port_now = self.server.server_address[1]
            return (f"127.0.0.1:{port_now}", f"localhost:{port_now}")

        def _send(self, status, body, extra=None):
            self.send_response(status)
            for name, value in {**headers, **(extra or {})}.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get("Host", "") not in self._names():
                return self._send(421, b"Open the dashboard at http://127.0.0.1:<port>/")
            if self.path.split("?")[0] not in ("/", "/index.html"):
                return self._send(404, b"Not found")
            page, error, built = current()
            button = (f"built {time.strftime('%H:%M', time.localtime(built))}, refresh" if page else "try again")
            refresh = ("<form method=post action='/refresh' style='position:fixed;right:14px;bottom:12px;margin:0'>"
                       f"<button class=theme type=submit>{button}</button></form>")
            notice = (f"<p class=chip style='margin:0 0 10px;font-weight:700'>The latest rebuild failed: {esc(error)}"
                      + (". This page is the last build that worked." if page else "") + "</p>") if error else ""
            if page is None:
                page = (f"<!doctype html><meta charset=utf-8><title>Dashboard</title><style>{CSS}</style><body><main>{notice}"
                        "<p>The dashboard has not been built.</p></main></body>")
            else:
                page = page.replace("<div class=grid>", notice + "<div class=grid>", 1)
            self._send(200, page.replace("</main>", refresh + "</main>", 1).encode())

        def do_POST(self):
            # A refresh comes only from this page: never from another site's page or through a rebinding name.
            origin = self.headers.get("Origin")
            same_origin = origin is None or origin in (f"http://{name}" for name in self._names())
            same_site = self.headers.get("Sec-Fetch-Site", "same-origin") in ("same-origin", "none")
            if self.headers.get("Host", "") not in self._names() or not (same_origin and same_site) or self.path != "/refresh":
                return self._send(403, b"Forbidden")
            current(force=True)
            self._send(303, b"", {"Location": "/"})

        def send_error(self, code, message=None, explain=None):
            # The standard library's error replies (400, 501 for HEAD, PUT, OPTIONS) get the same headers as every page.
            self.close_connection = True
            self._send(code, f"{code} {message or ''}".encode())

        def log_message(self, *args):
            pass

    try:
        server = http.server.ThreadingHTTPServer((host, port), Handler)
    except OSError as problem:
        if problem.errno != errno.EADDRINUSE:
            raise
        raise SystemExit(f"port {port} is in use, perhaps by another dashboard. Stop that one or add --port 0 to use a free port")
    if ready:
        ready(server)
    every = "every time the page is opened" if not max_age_minutes else f"when the last build is more than {max_age_minutes:g} minutes old"
    print(f"dashboard at http://{host}:{server.server_address[1]}/  (rebuilt {every}; Ctrl+C stops it, or end the process)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
