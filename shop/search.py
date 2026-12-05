"""The search service: items whose titles contain the term, from the replica.

From tinyAmazon/: python -m tinyhttp --host 127.0.0.1 --port 8003 shop.search:app
"""

from tinyweb import App, jsonify

from shop import common

app = App(__name__, static_folder=None)
common.handle_errors(app)
# The replica, so searching never slows ordering.
db = common.connect(common.REPLICA_PORT)
common.add_health(app, db, "items")


@app.route("/search")
def search(request):
    term = request.args.get("term", "")
    limit, cursor_id = common.page_args(request, 0)

    cursor = db.cursor()
    cursor.execute("SELECT id, title, price FROM items "
                   "WHERE title ILIKE ? AND stock > 0 AND id > ? "
                   "ORDER BY id LIMIT ?;",
                   (f"%{escape_like(term)}%", cursor_id, limit))
    rows = cursor.fetchall()
    images = common.main_images(cursor, [row[0] for row in rows])
    items = [{"id": id, "title": title, "price": price,
              "image": images.get(id)}
             for id, title, price in rows]
    # A short page is the last; a full one may have more after it.
    next_cursor = rows[-1][0] if len(rows) == limit else None
    response = jsonify({"items": items, "nextCursor": next_cursor})
    # How stale results may be, so the gateway's cache can keep them.
    response.headers["Cache-Control"] = "public, max-age=10"
    return response


def escape_like(term):
    """term with a \\ before each %, _ and \\, so they match only themselves."""
    # \ first, or it would escape the \s put in for the others.
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
