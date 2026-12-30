class Web:
    """The companion page and its JSON on one TCP port, in the Server's select loop. Connection: close throughout."""

    def __init__(self, companion, sel, host="auto", port=WEB_PORT, clock=time.monotonic, udp_host="0.0.0.0",
                 listen=True):
        self.C, self.sel, self.spec, self.port, self.clock = companion, sel, host, port, clock
        self.udp_host = udp_host
        self.lsock, self.addr, self.conns = None, None, {}
        self.next_bind = 0.0
        self.said = None
        self.next_check = 0.0
        self.theme = None               # --page-theme NAME; None: the theme named like our Saturn's menu, if there is one
        self.themes_dir = THEMES_DIR
        self.theme_said = set()         # the theme problems logged (once each)
        if listen:
            self.bind()
        else:
            self.next_bind = float("inf")

    def _want(self):
        if self.spec != "auto":
            return self.spec if web_host_ok(self.spec) else None
        if self.udp_host not in ("", "0.0.0.0"):
            return self.udp_host if web_host_ok(self.udp_host) else None
        return lan_address()

    def bind(self):
        now = self.clock()
        self.next_bind = now + WEB_BIND_S
        want = self._want()
        if self.lsock is not None and want == self.addr[0]:
            return
        if want is None:
            if self.said != "none":
                log.info("companion page off for now: no private address to serve it on (looking again every %.0f s)",
                         WEB_BIND_S)
                self.said = "none"
            return
        s = socket.socket()
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((want, self.port))
            s.listen(8)
        except OSError as e:
            s.close()
            if self.said != ("err", want, str(e)):
                log.warning("companion page: cannot listen on %s:%d: %s", want, self.port, e)
                self.said = ("err", want, str(e))
            return
        self.close_listen()
        s.setblocking(False)
        self.lsock, self.addr = s, s.getsockname()
        self.sel.register(s, selectors.EVENT_READ, ("web", None))
        self.said = None
        log.info("companion page on http://%s:%d/ (anyone on this home network can open it; it is not reachable from "
                 "the internet)", self.addr[0], self.addr[1])

    def close_listen(self):
        if self.lsock is not None:
            self.sel.unregister(self.lsock)
            self.lsock.close()
            self.lsock = None

    def close(self):
        for sock in list(self.conns):
            self._drop(sock)
        self.close_listen()

    def next_due(self):
        due = [self.next_bind] + [c["until"] for c in self.conns.values()]
        if any("parked" in c for c in self.conns.values()):
            due.append(self.next_check)
        return max(0.0, min(due) - self.clock())

    def on_event(self, key, mask):
        if key.fileobj is self.lsock:
            try:
                sock, peer = self.lsock.accept()
            except OSError:
                return
            if not web_client_ok(peer[0]) or len(self.conns) >= WEB_MAX_CONNS:
                sock.close()
                return
            sock.setblocking(False)
            self.conns[sock] = {"peer": peer, "buf": b"", "out": b"", "until": self.clock() + WEB_IDLE_S}
            self.sel.register(sock, selectors.EVENT_READ, ("web", sock))
            return
        sock = key.fileobj
        c = self.conns.get(sock)
        if c is None:
            return
        if mask & selectors.EVENT_WRITE and c["out"]:
            self._flush(sock, c)
            return
        if mask & selectors.EVENT_READ:
            try:
                data = sock.recv(4096)
            except OSError:
                data = b""
            if not data:
                self._drop(sock)
                return
            if c["out"] or "parked" in c:
                return
            c["buf"] += data
            if len(c["buf"]) > WEB_MAX_REQ:
                return self._reply(sock, 413, {"error": "too big"})
            req = self._parse(c["buf"])
            if req is not None:
                self._serve(sock, c, *req)

    @staticmethod
    def _parse(buf):
        """(method, path, query, headers, body) once a whole request is in, else None; a bad one is ("BAD", ...)."""
        end = buf.find(b"\r\n\r\n")
        if end < 0:
            return None
        try:
            lines = buf[:end].decode("latin-1").split("\r\n")
            method, target, _ = lines[0].split(" ", 2)
            headers = {}
            for ln in lines[1:]:
                k, _, v = ln.partition(":")
                headers[k.strip().lower()] = v.strip()
            n = int(headers.get("content-length", "0"))
        except ValueError:
            return "BAD", "", "", {}, b""
        if len(buf) < end + 4 + n:
            return None
        path, _, query = target.partition("?")
        return method, path, query, headers, buf[end + 4:end + 4 + n]

    def handle(self, method, path, query, headers, body, client):
        """(status, content type, body, park): park is the version a long-poll waits to change from, else None."""
        if not web_client_ok(client):
            return 403, "application/json", b'{"error":"not on this network"}', None
        if not web_hostname_ok(headers.get("host", "")):
            return 403, "application/json", b'{"error":"bad Host"}', None
        if method == "GET" and path in ("/", "/index.html"):
            return 200, "text/html; charset=utf-8", self.page_for(self.page_theme()), None
        if method == "GET" and path == "/api/state":
            q = dict(kv.partition("=")[::2] for kv in query.split("&") if kv)
            ver, data = self._state()
            if q.get("v") == ver:
                return 200, "application/json", None, ver
            return 200, "application/json", data, None
        if method == "POST" and path == "/api/do":
            # a custom header and a JSON type make a browser preflight any cross-site POST, which is never answered
            if headers.get("x-switchboard") != "1" or not headers.get("content-type", "").startswith(
                    "application/json"):
                return 403, "application/json", b'{"error":"missing X-Switchboard"}', None
            try:
                req = json.loads(body.decode("utf-8"))
            except ValueError:
                return 400, "application/json", b'{"error":"bad JSON"}', None
            status, reply = self.C.act(req)
            self.next_check = 0.0           # parked polls see the change at once
            return status, "application/json", json.dumps(reply).encode(), None
        if path == "/favicon.ico":
            return 204, "text/plain", b"", None
        return 404, "application/json", b'{"error":"not found"}', None

    @property
    def page(self):
        """The page in switchboard's own look."""
        return COMPANION_HTML.encode()

    def page_theme(self):
        """The theme the page is asked for: --page-theme when given, else the one named like our Saturn's menu (its HELLO
        title, e.g. AETHER: themes/aether.json), or None."""
        if self.theme:
            return self.theme
        H = self.C.H if self.C is not None else None
        title = H.menu_title if H is not None else None
        return theme_name(AETHER_TITLE if title == LOBBY_TITLE else title) if title else None

    def page_for(self, name):
        """The page in that theme's look; switchboard's own when it is None, missing or bad (a given one is logged)."""
        if not name:
            return self.page
        theme, why = load_theme(name, self.themes_dir)
        if theme is None:
            if self.theme and (name, why) not in self.theme_said:
                self.theme_said.add((name, why))
                log.warning("page theme %r: %s; the page keeps switchboard's look", name, why)
            return self.page
        return companion_html(theme).encode()

    def _state(self):
        st, live = self.C.state()
        raw = json.dumps(st, sort_keys=True)
        ver = hashlib.sha1(raw.encode()).hexdigest()[:16]
        return ver, ('{"v":"%s","live":%s,"state":%s}' % (ver, json.dumps(live), raw)).encode()

    def _serve(self, sock, c, method, path, query, headers, body):
        if method == "BAD":
            return self._reply(sock, 400, {"error": "bad request"})
        status, ctype, data, park = self.handle(method, path, query, headers, body, c["peer"][0])
        if park is not None:
            now = self.clock()
            c.update(parked=park, until=now + WEB_WAIT_S)
            if self.next_check < now:
                self.next_check = now + WEB_POLL_S
            return
        self._send(sock, c, status, ctype, data)

    def _reply(self, sock, status, obj):
        self._send(sock, self.conns[sock], status, "application/json", json.dumps(obj).encode())

    def _send(self, sock, c, status, ctype, data):
        reason = {200: "OK", 204: "No Content", 400: "Bad Request", 403: "Forbidden", 404: "Not Found",
                  409: "Conflict", 413: "Payload Too Large"}.get(status, "OK")
        head = ("HTTP/1.1 %d %s\r\nContent-Type: %s\r\nContent-Length: %d\r\nCache-Control: no-store\r\n"
                "Connection: close\r\nX-Content-Type-Options: nosniff\r\nX-Frame-Options: DENY\r\n"
                "Content-Security-Policy: default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                "frame-ancestors 'none'\r\n\r\n" % (status, reason, ctype, len(data)))
        c.pop("parked", None)
        c["out"] = head.encode() + data
        c["until"] = self.clock() + WEB_IDLE_S
        self.sel.modify(sock, selectors.EVENT_READ | selectors.EVENT_WRITE, ("web", sock))
        self._flush(sock, c)

    def _flush(self, sock, c):
        try:
            n = sock.send(c["out"])
        except (BlockingIOError, InterruptedError):
            return
        except OSError:
            return self._drop(sock)
        c["out"] = c["out"][n:]
        if not c["out"]:
            self._drop(sock)

    def _drop(self, sock):
        if self.conns.pop(sock, None) is not None:
            self.sel.unregister(sock)
        sock.close()

    def tick(self):
        now = self.clock()
        if now >= self.next_bind:
            self.bind()
        parked = [(s, c) for s, c in self.conns.items() if "parked" in c]
        if parked and now >= self.next_check:
            self.next_check = now + WEB_POLL_S
            ver, data = self._state()
            for s, c in parked:
                if c["parked"] != ver or now >= c["until"]:
                    self._send(s, c, 200, "application/json", data)
        for s, c in list(self.conns.items()):
            if "parked" not in c and now >= c["until"]:
                self._drop(s)


