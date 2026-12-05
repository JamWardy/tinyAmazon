"""The search service: items whose titles contain the term, from the replica.

From tinyAmazon/: python -m tinyhttp --host 127.0.0.1 --port 8003 shop.search:app
"""

from tinyweb import App, jsonify

from shop import common
from shop.errors import InvalidSearch

# TinySQL's ORDER BY takes one expression, so a price sort with id as its
# tie-breaker is one INT; common.MAX_PRICE keeps it below 2**63.
PRICE_KEY = "price * 4294967296 + id"
TOP = 2**63 - 1
# sort -> (the key, the cursor's comparison, ORDER BY direction, the first
# cursor). The cursor is the last row's key.
SORTS = {"": ("id", ">", "", -1),
         "newest": ("id", "<", "DESC", TOP),
         "price_asc": (PRICE_KEY, ">", "", -1),
         "price_desc": (PRICE_KEY, "<", "DESC", TOP)}

app = App(__name__, static_folder=None)
common.handle_errors(app)
# The replica, so searching never slows ordering.
db = common.connect(common.REPLICA_PORT)
common.add_health(app, db, "items")


@app.route("/search")
def search(request):
    """?term=&sort=&minPrice=&maxPrice=&inStock=&cursor=&limit="""
    term = request.args.get("term", "")
    sort = request.args.get("sort", "")
    if sort not in SORTS:
        raise InvalidSearch("sort must be one of: newest, price_asc, "
                            "price_desc, or left out.")
    key, compare, direction, first = SORTS[sort]
    limit, cursor_key = common.page_args(request, first)
    min_price = common.number_arg(request, "minPrice", 0)
    max_price = common.number_arg(request, "maxPrice", common.MAX_PRICE)
    in_stock = request.args.get("inStock", "1")
    if in_stock not in ("0", "1"):
        raise InvalidSearch("inStock must be 1 (the default) or 0.")

    # Only fixed pieces of SQL are joined; every value is a parameter.
    where = (f"title ILIKE ? AND price >= ? AND price <= ? "
             f"AND {key} {compare} ?")
    if in_stock == "1":
        where += " AND stock > 0"
    cursor = db.cursor()
    cursor.execute(f"SELECT id, title, price, stock FROM items WHERE {where} "
                   f"ORDER BY {key} {direction} LIMIT ?;",
                   (f"%{escape_like(term)}%", min_price, max_price,
                    cursor_key, limit))
    rows = cursor.fetchall()
    images = common.main_images(cursor, [row[0] for row in rows])
    items = [{"id": id, "title": title, "price": price, "stock": stock,
              "image": images.get(id)}
             for id, title, price, stock in rows]
    # A short page is the last; a full one may have more after it.
    next_cursor = None
    if len(rows) == limit:
        id, _, price, _ = rows[-1]
        next_cursor = id if key == "id" else price * 4294967296 + id
    response = jsonify({"items": items, "nextCursor": next_cursor})
    # How stale results may be, so the gateway's cache can keep them.
    response.headers["Cache-Control"] = "public, max-age=10"
    return response


def escape_like(term):
    """term with a \\ before each %, _ and \\, so they match only themselves."""
    # \ first, or it would escape the \s put in for the others.
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
