# TODO

A toy online marketplace, built from scratch to learn how each part
works, in the same layers a real deployment has, each in its own
process.

`DESIGN.md` is the one place that says how the system works. This file
lists the work, in order, and points there rather than repeating it.

```
client ─► API gateway ─► HTTP server ──WSGI──► framework + service ─► TinySQL server
          (Kong's job)    (gunicorn's job)       (Flask's job)          (Postgres's job)
```

## Layout

One folder per part, as each is its own project in the real world:

```
tinyAmazon/
  tinysql/     the database        (Postgres's job)
  tinysqlclient/ its Python client (psycopg's job)    ← step 4
  tinyrequests/ an HTTP client     (requests' job)    ← step 4
  tinyhttp/    the HTTP server     (gunicorn's job)   ← step 1
  tinyweb/     the framework       (Flask's job)      ← step 2, once WSGI goes in
  shop/        the shop itself: its services, its database, and
               tinypay, the fake payment provider        ← step 4
  tinyproxy/   the reverse proxy, in C (nginx's job)  ← step 4
  tinygateway/ the API gateway, in Python, run by tinyproxy
               (Kong's job)                        ← step 4
  tinybrowser/ a web browser, in C++, with its own JavaScript
               engine (Chrome's and V8's jobs)     ← step 6
```

- `tinysql/` is in C, with its own `TODO.md` for what the database
  needs for the shop. It gets a server in step 4.
- `tinyproxy/` is in C too, as nginx is, with its own `DESIGN.md` and
  `TODO.md`, and so has `tinygateway/`.
- `tinybrowser/` is in C++, as Chrome is, with its own `DESIGN.md` and
  `TODO.md`.
- `shop/` is our app: the auth, search, items and orders services, and
  `shop/db/`, the shop's own database, run on TinySQL's server, as an
  app keeps its schema in its own repo, never in Postgres's. Everything
  outside `shop/` is the technology it runs on:

  ```
  shop/db/
    schema.sql    the CREATE TABLEs and the index, from DESIGN.md
    seed.sql      sample rows
    primary.db    the data files, git-ignored
    replica.db
  ```
- The rest is in Python, with no libraries beyond Python's own, so
  `socket`, not `http.server`.
- The imports show where one part ends and the next begins:
  `tinyhttp` never imports `shop`; it's given each service's WSGI app
  to run. `shop` never imports `tinyhttp`; they meet only through WSGI.
  `tinyweb` sits between them, as Flask does. The services run only on
  tinyhttp: Flask and gunicorn are used nowhere but `tinyAmazonTest/`,
  to check that tinyhttp and tinyweb keep to WSGI.
- Later parts get folders of their own in the same way, such as
  `tinydns/`.

For step 1, before WSGI, `tinyhttp/` is just:

```
tinyhttp/
  __init__.py
  __main__.py   # so `python -m tinyhttp` starts it
  server.py     # socket, bind, listen, accept, read, respond
```

`request.py` (parsing) and `response.py` can be split out once
`server.py` gets long.

## Plan

TinySQL is paused until step 4. Steps 1 and 2 need no database.

### 1. The web server, up and running

- [x] Accept a connection, read a request, send a response, one
      connection at a time
- [x] Parse the request line and headers; answer with a status line,
      `Content-Type` and `Content-Length`
- [x] Bad requests get `400`
- [x] Break it on purpose: `nc localhost 8000` and type nothing, and
      every other request waits (see "Requests at once" below, and
      `tinyhttp/PRE_FORK.md`)

### 2. Static files and a hello-world page

- [x] Serve files under `/static/`, with a `Content-Type` from the
      extension, and never a path outside the folder (`/static/../`)
- [x] `Cache-Control`, `ETag`, `Last-Modified` and `304 Not Modified`
- [x] A hello-world page with some CSS
- [x] WSGI between the server and the app (PEP 3333), then check it
      both ways: a real Flask app on our server, and our app on real
      gunicorn
- [x] Routing: send `GET /products/5` to the code for a product page,
      answer `GET /health` with `200 OK`, and unknown paths with `404`

### 3. System design

All in `DESIGN.md`, except the last, which is in `tinysql/TODO.md`.

- [x] Requirements
- [x] Entities
- [x] API and status codes
- [x] Schema and queries
- [x] Architecture
- [x] The ordering flow
- [x] What TinySQL is missing for it

### 4. The marketplace, as designed

Each part is built as `DESIGN.md` describes it, in this order.

1. The database server:
   - [x] In `tinysql/`: the server, the file lock and replication, in
         `tinysql/TODO.md`
2. Its client:
   - [x] `tinysqlclient/`, a TinySQL client in Python, so the services
         can send queries, in `tinysqlclient/TODO.md`
3. Our database, in `shop/db/`:
   - [x] `shop/db/schema.sql`, from the schema in `DESIGN.md`, and
         `shop/db/seed.sql`, the sample rows for it, by hand: three
         users (two sellers and a buyer, each with the password
         `password`), about 30 items, some sold out and some with `%`
         or `_` in the title for search's escaping, and no orders;
         delete `tinysql/seed/retail.sql` and `tinysql/shop.db`
   - [x] `shop/db/reset.sh`: deletes both data files and loads
         `schema.sql` and `seed.sql` into a fresh `primary.db` through
         the REPL
   - [x] `just run`, in `justfile`: starts the primary and the read
         replica, on the ports in `DESIGN.md`, then every service; the
         replica fills `replica.db` from the primary's snapshot, and
         Ctrl-C stops them all
4. The web server and the framework:
   - [x] tinyhttp's step 4, in `tinyhttp/TODO.md`
   - [x] tinyweb's step 4, in `tinyweb/TODO.md`
5. The services that need no other service, one module each in
   `shop/`, with what they share in `shop/common.py`, each started
   by `just run`:
   - [x] The auth service, `shop/auth.py`
   - [x] The item CRUD service, `shop/items.py`
   - [x] The search service, `shop/search.py`
6. Paying:
   - [x] `tinyrequests/`, an HTTP client in Python, so the order
         service can call tinypay, in `tinyrequests/TODO.md`
   - [x] tinypay, the fake payment provider, `shop/tinypay.py`
7. The order service:
   - [x] `shop/payments.py`: charging and refunding through tinypay,
         on `tinyrequests/`, as `DESIGN.md` describes under
         "`POST /orders`" and "The payment provider"
   - [x] The order service, `shop/orders.py`
8. The reverse proxy and the API gateway, in stages, as
   `tinyproxy/DESIGN.md` and "High-level architecture" in `DESIGN.md`
   describe. tinyproxy's stages are in `tinyproxy/TODO.md`:
   - [x] 1. HTTP forwarding (tinyproxy)
   - [x] 2. Path-based routing (tinyproxy)
   - [x] 3. Host-based routing (tinyproxy)
   - [x] 4. Upstream pools (tinyproxy)
   - [x] 5. Keep-alive, with clients and to the services (tinyproxy)
   - [x] 6. Load balancing: round robin, least connections, hashing
         (tinyproxy)
   - [x] 7. Health checks:
     - [x] Passive (tinyproxy)
     - [x] Active (tinygateway), with Kong's load balancer and
           passive checks, as "The load balancer" and "Health checks"
           in `tinygateway/DESIGN.md` describe: tinyproxy's part
           first, in `tinyproxy/TODO.md`, then the gateway's, in
           `tinygateway/TODO.md`, after the health endpoints in step 5
   - [x] 8. Middleware: phases with Python embedded, in
         `tinyproxy/TODO.md`, and the plugins run at them, in
         `tinygateway/TODO.md`
   - [x] 9. Authentication: the JWT check and `X-User-Id`
         (tinygateway)
   - [x] 10. Rate limiting (tinygateway)
   - [x] 11. Caching (tinyproxy), in `tinyproxy/TODO.md`, then for the
         shop, as `DESIGN.md` describes under "`GET /search`" and
         "High-level architecture":
     - [x] `Cache-Control` on `/search`'s replies, in `shop/search.py`
     - [x] The cache zone and `proxy_cache` on `/search`, in
           `shop/gateway.conf`
   - [x] 12. Retries (tinyproxy), in `tinyproxy/TODO.md`, then Kong's
         `retries` (tinygateway), in `tinygateway/TODO.md`
   - [x] 13. Observability: logs and `stub_status` (tinyproxy), in
         `tinyproxy/TODO.md`, then metrics and tracing (tinygateway),
         in `tinygateway/TODO.md`
   - [x] `shop/gateway.conf`, started by `just run` on port 8000,
         once stage 9 is done, as "High-level architecture" in
         `DESIGN.md` describes
   - [x] Two search services behind one pool in `shop/gateway.conf`,
         so stage 7's passive health checks have something to do

### 5. Follow-ups

The docs:

- [ ] A short top-level `README.md`, as each part has: `DESIGN.md`
      files are the agents' reference, and READMEs are for people.

The shop's UX: the fixes from the critique in
`.impeccable/critique/2026-12-03T17-44-03Z__shop-web.md` (F1–F40) and
the spacing problems S1–S6, as `SHOP_UX.md` describes:

- [x] Cart and checkout: cart button outside the nav (F1), stock on cart
      lines and a fresh check on the Cart step (F2, F3), focus kept after
      − and + (F5), an order summary beside each step from Address on
      (F15, S6), stepper and line layout on phones (F16, F38, F39, S4),
      a fixed price column (S5)
- [x] Accessibility: the cart drawer as a modal `<dialog>` (F4),
      sold-out contrast (F6), input borders (F7), file chooser focus
      (F8), login errors announced (F27), the saved heart's colour
      (F33), placeholder text contrast (F40)
- [x] Phone layout: item image height (F13), filters folded away (F14),
      dashboard stock labels (F19), menu toggle and closing (F29, F30),
      Saved grid overflow (S3)
- [x] Spacing and weight: outline card buttons (F9), the empty sales
      chart and its labels (F20), dashboard action gaps (F22, S1), Saved
      card buttons (S2)
- [x] Wording and empty states: F11, F17, F18, F23, F24, F28, F31, F32,
      F34, F35, F36
- [x] Newest first by default (F10)
- [x] The logged-in email in the nav, and no seller or reviewer ids
      (F12)
- [x] Add photos from "Your listings" (F21)
- [x] Prices from 1p, in `shop/items.py` and the pages (F25)
- [x] "Your listings" in the nav, and its empty state (F37)

The shop and the database:

- [ ] The rest of `tinysql/TODO.md`: foreign keys, `JOIN`, ...
- [ ] The cleanup job (optional; see `DESIGN.md`)
- [ ] Token expiry and refresh
- [x] Pages that call the API, as "The frontend" in `DESIGN.md`
      describes: `shop/frontend.py` and `shop/web/`, started by `just
      run`, with `cors_origins` in `shop/gateway.conf`
- [ ] A seller's own listings, as `DESIGN.md` describes under
      "`GET /users/me/listings`" and "The frontend":
  - [x] Design it in `DESIGN.md`
  - [x] `GET /users/me/listings` in `shop/items.py`, sharing the
        `limit` and `cursor` checks with `shop/search.py` through
        `shop/common.py`
  - [x] `location = /users/me/listings` in `shop/gateway.conf`
  - [x] The `/listings` page: `shop/web/listings.html`, its route in
        `shop/frontend.py`, and "My listings" in `shop/web/shop.js`'s
        nav
  - [ ] Try it by hand: in Chrome and in `tinybrowser/`, logged in as
        `alice@example.com` and as `carol@example.com` (no listings);
        a new listing showing at once; more than one page; logged out
- [ ] A health endpoint on each service, for stage 7's active health
      checks to probe, and for `just run` to wait on, in place of
      `nc -z`'s empty connections:
  - [x] Design it in `DESIGN.md`, after checking how real services
        and gateways do it
  - [x] `/livez` and `/readyz`, shared through `shop/common.py`, on
        each service, as "Health endpoints" in `DESIGN.md` says
  - [x] `just run` waiting on it in place of `nc -z`
  - [ ] Try it by hand: each service's endpoint with `curl`, and `just
        run` with the database stopped

Performance:

- [ ] Measure first: requests a second, and how long each query takes
- [ ] Pre-fork workers, as gunicorn does: a master binds the socket,
      forks several workers that each `accept()`, and restarts any that
      die (see `tinyhttp/PRE_FORK.md`)
- [ ] An event loop (`select` or `kqueue`), as nginx does: many
      connections in one process

In front of the shop:

- [ ] `tinyproxy/` serves `/static/` itself
- [ ] DNS: `shop.local` in `/etc/hosts` first, then a small UDP server
      that answers for it
- [ ] TLS across tinyAmazon, its protocol written by hand on a crypto
      library (see "Decisions"), so the shop is served over HTTPS:
  - [ ] Design it in `DESIGN.md`, after reading the RFCs for it
  - [ ] `tinyproxy/` terminating it, as nginx does
  - [ ] `tinybrowser/`'s network layer (`net/http.cpp`) fetching
        `https:` URLs
  - [ ] Try it by hand: the shop over HTTPS in tinybrowser and in
        `curl`

### 6. The browser

`tinybrowser/`, in stages, as `tinybrowser/DESIGN.md` describes. Its
stages are in `tinybrowser/TODO.md`:

- [ ] Its own repo, `JamWardy/tinybrowser`, as a submodule here
- [x] 1. Fetch and show text
- [x] 2. The DOM, layout and drawing
- [x] 3. CSS
- [x] 4. Grid
- [x] 5. Tables
- [x] 6. Forms
- [x] 7. JavaScript
- [x] 8. Origins
- [x] 9. Bytecode
- [x] 10. Processes
- [x] 11. The URL box
- [x] 12. Blob, File and images
- [x] 13. Incremental style and layout
- [x] 14. Positioning
- [x] 15. Dialogs
- [x] 16. Web fonts
- [x] 17. Media queries and `:has()`
- [x] 18. The pointer
- [x] 19. Generated content and paint effects
- [x] 20. SVG
- [x] 21. Files and drag and drop
- [x] 22. Animations, IntersectionObserver and dates
- [ ] `just browse`, in `justfile`: builds tinybrowser and opens
      `http://localhost:8080` in it:
  - [ ] The recipe: `make -C tinybrowser`, then
        `tinybrowser/tinybrowser http://localhost:8080/`
  - [ ] Try it by hand: with the shop running, and with it stopped

## Decisions

How we build it. Decisions about the system itself are in `DESIGN.md`.

- **The web tier is in Python, from `socket` up.** Python's `socket` and
  `os.fork` are thin wrappers over the same system calls as C, and
  Flask and gunicorn are Python, so we can swap ours for theirs through
  WSGI to check our work. In C, most of the time would go on strings
  and buffers, which `tinysql/` already teaches.
- **Except the proxy, which is in C, as nginx is.** Each part is
  written in its original's language, so tinyproxy's loop, buffers and
  phases are built as nginx's are. tinygateway is Python embedded in
  it, as Kong is Lua embedded in nginx.
- **Requests at once, in stages,** as real servers did:
  1. One at a time. A client that connects and sends nothing blocks
     everyone (the Slowloris attack). That's why gunicorn's docs say to
     put it behind nginx.
  2. Pre-fork workers, gunicorn's model.
  3. An event loop, nginx's model.
- **And the browser, which is in C++, as Chrome is,** drawing with
  macOS's own APIs (Cocoa, CoreGraphics and CoreText) and nothing else
  beyond C++'s standard library, as tinyproxy uses only POSIX. So it
  runs only on macOS.
- **TLS's protocol is written by hand; its cryptography isn't.** The
  handshake, records and key schedule are ours, to learn how TLS is
  put together. The algorithms they use, such as SHA-256, HMAC, the
  ciphers, key exchange and signatures, come from OpenSSL's libcrypto,
  as HTTP is written on `socket`. OpenSSL's own TLS, libssl, is never
  used, as `http.server` isn't:
  - Link `-lcrypto` only, never `-lssl`, so a call into libssl fails
    to build.
  - From `tinyAmazon/`, this finds nothing:

    ```
    grep -rnE "openssl/ssl\.h|\bSSL_[A-Za-z_]+\(|\bTLS_[a-z_]+_method\(" \
        --include='*.c' --include='*.h' --include='*.cpp' --include='*.mm' \
        tinyproxy tinybrowser
    ```
