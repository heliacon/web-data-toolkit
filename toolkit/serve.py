"""Serves the dashboard on this machine only."""
import datetime
import errno
import http.server
import re
import secrets
import threading
import time
import traceback
import urllib.parse

from .charts import esc
from .dashboard import CSS
from .files import read_text


KEEP = 40                                               # views and their pages held in memory
OLD_TAB = (b"<!doctype html><meta charset=utf-8><title>Dashboard</title><body><p>This tab is from an earlier dashboard or has been open for too long, so its filters are gone.</p>"
           b"<p><a href='/'>Open the start page</a></p></body>")
FIELDS = ("period", "start", "end", "compare", "device", "country", "brand", "group", "page", "query")


def changed(view, fields):
    """The view after somebody used a form on it. What the form doesn't have stays as it was, so filters survive a move to a page or a
    search. A page and a search take each other's place."""
    new = dict(view, **{name: fields[name].strip() for name in FIELDS if name in fields})
    opened = fields.get("open", "").strip()
    if opened:
        new.update({"page": opened, "query": ""} if "://" in opened else {"query": opened, "page": ""})
    elif fields.get("page"):
        new["query"] = ""
    elif fields.get("query"):
        new["page"] = ""
    if fields.get("whole"):
        new.update(page="", query="")
    if new.get("period", "own") != "own":
        new.update(start="", end="")
    return {name: value for name, value in new.items() if value}


def written(fields):
    """(the day, the text) of the event form, or a ValueError that says what is wrong."""
    date, what = fields.get("date", "").strip(), " ".join(fields.get("what", "").split())
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", date):
        raise ValueError("Choose the day it happened.")
    if not "2000" < date < str(datetime.date.today() + datetime.timedelta(days=366)):
        raise ValueError("Choose a day up to a year from now.")
    if not what or len(what) > 120:
        raise ValueError("Say what happened in 1 to 120 characters.")
    return date, what


def serve(build, host="127.0.0.1", port=8765, max_age_minutes=60, min_refresh_minutes=0, ready=None, first=None, add=None):
    """Serve the dashboard on this machine only. GET / rebuilds the page from the data when the last build is older
    than max_age_minutes. The refresh button (a same-origin POST) rebuilds it now, at most once every
    min_refresh_minutes. On BigQuery every rebuild runs billed queries, so both limits stop an open tab, or another web
    page, from running up a bill. Only requests addressed to 127.0.0.1 or localhost are answered, so a page on another
    site cannot read the data through DNS rebinding. `build(view, token)` returns the path of a new dashboard.html for one
    view, which is a dict of filters. A view gets a number and the address only has that number, so no search or page is ever in an
    address. The numbers stop working when the server stops or after KEEP newer views. Each form also has the name of this session, so a tab
    from an earlier one is told so and never gets the filters of somebody else's view. add(date, what) puts an event in the config, from the
    same kind of form."""
    session = secrets.token_hex(8)
    named = f"<input type=hidden name=session value={session}>"
    fresh = lambda view, came=0: {"view": view, "came": came, "page": None, "built": 0.0, "tried": None, "error": None, "said": ""}
    views, last = {0: fresh(first or {})}, [secrets.randbelow(9 * 10 ** 8)]      # a number from an earlier session means nothing here
    lock = threading.Lock()
    headers = {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
               "Referrer-Policy": "same-origin", "X-Frame-Options": "DENY",
               "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                                          "form-action 'self'; frame-ancestors 'none'; base-uri 'none'"}

    def number_of(view, came):
        """The number of a view, the same one when it's been open before. Call it under the lock."""
        for number, state in views.items():
            if state["view"] == view:
                return number
        last[0] += 1
        views[last[0]] = fresh(view, came)
        for old in [number for number in views if number][:-KEEP]:
            del views[old]
        return last[0]

    def rebuild(token):
        state = views[token]
        state["tried"] = time.time()
        try:
            path = build(state["view"], token)
            state["page"], state["built"], state["error"] = read_text(path), time.time(), None
        except (Exception, SystemExit) as error:   # any failure is shown on the page, never a blank reply
            state["error"] = str(error) or type(error).__name__
            traceback.print_exc()

    def current(token, force=False):
        """The page text, the last error and the build time, read under the lock so no request sees a half-made build."""
        with lock:
            state = views.get(token)
            if state is None:                              # an old number
                return None
            now = time.time()
            since = None if state["tried"] is None else now - state["tried"]
            if force:
                if since is None or since >= min_refresh_minutes * 60:
                    rebuild(token)
            elif since is None or since > max(max_age_minutes * 60, 30):   # at most every 30 seconds, whatever asks
                rebuild(token)
            return state["page"], state["error"], state["built"], state["came"]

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
            path = self.path.split("?")[0]
            view = re.fullmatch(r"/v/(\d{1,9})", path)
            if not view and path not in ("/", "/index.html"):
                return self._send(404, b"Not found")
            token = int(view.group(1)) if view else 0
            found = current(token)
            if found is None:
                return self._send(410, OLD_TAB)
            page, error, built, came = found
            with lock:
                said = views.get(token, {}).pop("said", "")                  # once, on the first page after the form
            button = (f"built {time.strftime('%H:%M', time.localtime(built))}, refresh" if page else "try again")
            refresh = f"<form id=refresh method=post action='/refresh'><input type=hidden name=from value={token}>{named}</form>"
            press = f"<button class=theme type=submit form=refresh>{button}</button>"
            failed = "The latest rebuild failed" if page or not token else "This can't be shown"
            notice = (f"<p class=chip style='margin:0 0 10px;font-weight:700'>{failed}: {esc(error)}"
                      + (". This page is the last build that worked." if page else "") + "</p>") if error else ""
            notice += f"<p class=chip role=status style='margin:0 0 10px'>{esc(said)}</p>" if said else ""
            if page is None:
                page = (f"<!doctype html><meta charset=utf-8><title>Dashboard</title><style>{CSS}</style><body><main>{notice}"
                        "<p>This page has not been built.</p>" + (f"<p><a href='/{f'v/{came}' if came else ''}'>Go back to change it</a></p>" if token else "") + f"{press}</main></body>")
            else:
                page = page.replace("<!--refresh-->", press, 1).replace("<div class=grid>", notice + "<div class=grid>", 1)
            page = page.replace("<!--session-->", named)
            self._send(200, page.replace("</main>", refresh + "</main>", 1).encode())

        def do_POST(self):
            # A refresh comes only from this page: never from another site's page or through a rebinding name.
            origin = self.headers.get("Origin")
            same_origin = origin is None or origin in (f"http://{name}" for name in self._names())
            same_site = self.headers.get("Sec-Fetch-Site", "same-origin") in ("same-origin", "none")
            if self.headers.get("Host", "") not in self._names() or not (same_origin and same_site) or self.path not in ("/refresh", "/view", *(["/event"] if add else [])):
                return self._send(403, b"Forbidden")
            size = self.headers.get("Content-Length") or "0"
            if not re.fullmatch(r"[0-9]{1,6}", size) or int(size) > 20000:
                return self._send(413, b"Too long")
            fields = {name: values[-1] for name, values in urllib.parse.parse_qs(self.rfile.read(int(size)).decode("utf-8", "replace"), keep_blank_values=True).items()}
            token = int(fields["from"]) if re.fullmatch(r"\d{1,9}", fields.get("from", "")) else 0
            with lock:
                known = views.get(token)
                if known is None or fields.get("session") != session:
                    return self._send(410, OLD_TAB)
                if self.path == "/view":
                    token = number_of(changed(known["view"], fields), token)
            if self.path == "/event":
                try:
                    with lock:
                        new = add(*written(fields))
                except (ValueError, SystemExit, OSError) as error:
                    back = f"/v/{token}" if token else "/"
                    return self._send(400, f"<!doctype html><meta charset=utf-8><title>Dashboard</title><style>{CSS}</style><body><main><p>{esc(error)}</p><p><a href='{back}'>Go back</a></p></main></body>".encode())
                with lock:
                    for state in views.values():             # every page shows the timeline, and on BigQuery it waits for the next build
                        state["tried"] = state["tried"] if min_refresh_minutes else None
                    date, what = written(fields)
                    views.get(token, {})["said"] = f"{'Added' if new else 'Already there:'} {date}: {what}. It has a number on the chart when that day is in the dates you're looking at. To change or remove it, edit site_events in your config."
            if self.path in ("/refresh", "/event"):
                current(token, force=True)
            self._send(303, b"", {"Location": f"/v/{token}" if token else "/"})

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
    server.session = session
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
