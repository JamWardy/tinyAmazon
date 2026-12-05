"""The item service: sellers' listings: create, edit and list them.

From tinyAmazon/: python -m tinyhttp --host 127.0.0.1 --port 8002 shop.items:app
"""

from tinyweb import App, jsonify

from shop import common
from shop.errors import InvalidListing, NoSuchItem, NotYourListing

EDITABLE = ("title", "description", "price", "stock")

app = App(__name__, static_folder=None)
common.handle_errors(app)
db = common.connect(common.PRIMARY_PORT)
common.add_health(app, db, "items")


# Listings

@app.route("/listings", methods=["POST"])
def create_listing(request):
    seller_id = common.user_id(request)
    body = common.json_object(request)
    for field in EDITABLE:
        if field != "description" and field not in body:
            body[field] = None
    fields = listing_fields(body)

    cursor = db.cursor()
    cursor.execute("INSERT INTO items (seller_id, title, description, price, "
                   "stock) VALUES (?, ?, ?, ?, ?) RETURNING *;",
                   (seller_id, fields["title"], fields.get("description"),
                    fields["price"], fields["stock"]))
    return jsonify(item_json(cursor.fetchone()), 201)


@app.route("/listings/<int:id>", methods=["PATCH"])
def edit_listing(request, id):
    seller_id = common.user_id(request)
    body = common.json_object(request)
    unknown = set(body) - set(EDITABLE)
    if unknown:
        raise InvalidListing(f"Only {', '.join(EDITABLE)} can be changed, "
                             f"not {', '.join(sorted(unknown))}.")
    if not body:
        raise InvalidListing("Send at least one field to change.")
    fields = listing_fields(body)

    cursor = db.cursor()
    with db.transaction():
        own_item(cursor, id, seller_id)
        # Column names from EDITABLE only, never from the body.
        sets = ", ".join(f"{name} = ?" for name in fields)
        cursor.execute(f"UPDATE items SET {sets} WHERE id = ?;",
                       (*fields.values(), id))
        cursor.execute("SELECT * FROM items WHERE id = ?;", (id,))
        return jsonify(item_json(cursor.fetchone()))


def listing_fields(body):
    """The editable fields in body, checked, or InvalidListing."""
    fields = {}
    if "title" in body:
        title = body["title"]
        if not isinstance(title, str) or not title.strip():
            raise InvalidListing("Give the item a title.")
        fields["title"] = title
    if "description" in body:
        description = body["description"]
        if description is not None and not isinstance(description, str):
            raise InvalidListing("The description must be text, if given.")
        fields["description"] = description
    if "price" in body:
        price = body["price"]
        if not common.whole_number(price):
            raise InvalidListing("The price must be a whole number of "
                                 "pence, from 0 up.")
        fields["price"] = price
    if "stock" in body:
        if not common.whole_number(body["stock"]):
            raise InvalidListing("The stock must be a whole number, from 0 "
                                 "up.")
        fields["stock"] = body["stock"]
    return fields


def own_item(cursor, id, seller_id):
    """Locks item id, or NoSuchItem, or NotYourListing if another seller's."""
    cursor.execute("SELECT seller_id FROM items WHERE id = ? FOR UPDATE;",
                   (id,))
    row = cursor.fetchone()
    if row is None:
        raise NoSuchItem(f"There's no item {id}.")
    if row[0] != seller_id:
        raise NotYourListing(f"Item {id} is another seller's.")


@app.route("/users/me/listings")
def my_listings(request):
    seller_id = common.user_id(request)
    # Newest first, so the first page starts above every id.
    limit, cursor_id = common.page_args(request, 2**63 - 1)

    cursor = db.cursor()
    cursor.execute("SELECT * FROM items WHERE seller_id = ? AND id < ? "
                   "ORDER BY id DESC LIMIT ?;", (seller_id, cursor_id, limit))
    rows = cursor.fetchall()
    # A short page is the last; a full one may have more after it.
    next_cursor = rows[-1][0] if len(rows) == limit else None
    response = jsonify({"items": [item_json(row) for row in rows],
                        "nextCursor": next_cursor})
    response.headers["Cache-Control"] = "no-store"
    return response


def item_json(row):
    id, seller_id, title, description, price, stock = row
    return {"id": id, "sellerId": seller_id, "title": title,
            "description": description, "price": price, "stock": stock}
