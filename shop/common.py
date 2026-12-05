"""What the shop's services share: the database, the user, and errors."""

import sys
import traceback

import tinysqlclient
from tinyweb import abort, jsonify
from tinyweb.response import REASONS

from shop.errors import InvalidPage, NotLoggedIn

PRIMARY_PORT = 5480
REPLICA_PORT = 5481


def connect(port):
    """One connection for the process, opened as it starts, as
    tinysqlclient's DESIGN.md says. It reopens itself if it drops."""
    try:
        return tinysqlclient.connect(port=port)
    except tinysqlclient.OperationalError as error:
        sys.exit(f"shop: {error}; is `just run` running?")


def add_health(app, db=None, table=None):
    """GET /livez, and with a database, GET /readyz, which runs one query
    on the table, as "Health endpoints" in DESIGN.md says."""

    @app.route("/livez")
    def livez(request):
        return health({"status": "pass"}, 200)

    if db is None:
        return

    @app.route("/readyz")
    def readyz(request):
        try:
            db.cursor().execute(f"SELECT id FROM {table} LIMIT 1;")
        except tinysqlclient.Error as error:
            check = {"componentType": "datastore", "status": "fail",
                     "output": str(error)}
            return health({"status": "fail",
                           "checks": {"tinysql:connection": [check]}}, 503)
        return health({"status": "pass"}, 200)


def health(body, status):
    response = jsonify(body, status)
    response.headers["Content-Type"] = "application/health+json"
    return response


def handle_errors(app):
    """Answer every error with a Problem Details body, as DESIGN.md says."""
    for status in REASONS:
        if status >= 400:
            app.error(status)(problem)


def problem(request, error):
    if error.status == 500:
        # The client gets nothing of it, so the log is the only trace.
        traceback.print_exception(error.__cause__)
        detail = "Something went wrong on our side."
    else:
        detail = error.detail
    # The shop's own errors have their own titles; the rest, such as
    # tinyweb's 404, have the status's words.
    title = getattr(error, "title", REASONS[error.status])
    response = jsonify({"title": title,
                        "status": error.status, "detail": detail},
                       error.status)
    response.headers["Content-Type"] = "application/problem+json"
    return response


def json_object(request):
    """The body as a JSON object, with 400 for any other JSON."""
    body = request.json()
    if not isinstance(body, dict):
        abort(400, "The body must be a JSON object.")
    return body


def user_id(request):
    """The user the gateway says sent this, or 401."""
    value = request.headers.get("X-User-Id", "")
    if not (value.isascii() and value.isdigit()) or int(value) == 0:
        raise NotLoggedIn("Log in first.")
    return int(value)


def whole_number(value):
    """Whether value is a JSON whole number that fits TinySQL's INT, from 0
    up. bool is excluded, as True is an int in Python."""
    return (isinstance(value, int) and not isinstance(value, bool)
            and 0 <= value < 2**63)


def page_args(request, first_cursor):
    """The query's limit (20 if left out, 1 to 100) and cursor
    (first_cursor if left out), or 400."""
    limit = number_arg(request, "limit", 20)
    if not 1 <= limit <= 100:
        raise InvalidPage("limit must be from 1 to 100.")
    return limit, number_arg(request, "cursor", first_cursor)


def number_arg(request, name, default):
    """A whole number from the query, from 0 up, or 400."""
    if name not in request.args:
        return default
    value = request.args[name]
    if not (value.isascii() and value.isdigit()) or int(value) >= 2**63:
        raise InvalidPage(f"{name} must be a whole number, from 0 up.")
    return int(value)


# Prices stay below this so search can sort by price * 2**32 + id, one
# INT, as TinySQL's ORDER BY takes one expression.
MAX_PRICE = 2**31 - 1


def image_url(filename):
    return f"/images/{filename}"


def main_images(cursor, item_ids):
    """{item id: its main image's URL}, for the items that have one, in
    one query over the ids' range."""
    if not item_ids:
        return {}
    cursor.execute("SELECT item_id, filename FROM item_images "
                   "WHERE position = 0 AND item_id >= ? AND item_id <= ?;",
                   (min(item_ids), max(item_ids)))
    wanted = set(item_ids)
    return {item_id: image_url(filename)
            for item_id, filename in cursor.fetchall() if item_id in wanted}


def item_summaries(cursor, item_ids):
    """{item id: {id, title, price, stock, image}} for the ids that exist;
    one query each until TinySQL has JOIN."""
    found = {}
    for item_id in set(item_ids):
        cursor.execute("SELECT id, title, price, stock FROM items "
                       "WHERE id = ?;", (item_id,))
        row = cursor.fetchone()
        if row:
            id, title, price, stock = row
            found[id] = {"id": id, "title": title, "price": price,
                         "stock": stock, "image": None}
    for item_id, url in main_images(cursor, list(found)).items():
        found[item_id]["image"] = url
    return found
