"""The item service: listings and their images, item pages, reviews, and
each user's wishlist.

From tinyAmazon/: python -m tinyhttp --host 127.0.0.1 --port 8002 shop.items:app
"""

import os
import secrets
import time

import tinysqlclient
from tinyweb import App, jsonify
from tinyweb.response import Response
from tinyweb.static import send_file

from shop import common
from shop.errors import (AlreadyReviewed, InvalidImage, InvalidListing,
                         InvalidReview, NoSuchItem, NoSuchReview, NotABuyer,
                         NotYourListing, OwnReview)

IMAGES = os.path.realpath(os.path.join(os.path.dirname(__file__), "images"))
os.makedirs(IMAGES, exist_ok=True)
# tinyproxy's default client_max_body_size, so the two agree.
MAX_IMAGE_BYTES = 1024 * 1024
# The formats every browser shows, told apart by their first bytes, never
# by the Content-Type the client claims.
SIGNATURES = [(b"\xff\xd8\xff", "jpg"), (b"\x89PNG\r\n\x1a\n", "png"),
              (b"GIF87a", "gif"), (b"GIF89a", "gif")]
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
        return jsonify(with_images(cursor, item_json(cursor.fetchone())))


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
        # From 1, as tinypay can't charge 0.
        if not common.whole_number(price) or not 1 <= price <= common.MAX_PRICE:
            raise InvalidListing(f"The price must be a whole number of "
                                 f"pence, from 1 to {common.MAX_PRICE}.")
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
    response = jsonify({"items": [with_images(cursor, item_json(row))
                                  for row in rows],
                        "nextCursor": next_cursor})
    response.headers["Cache-Control"] = "no-store"
    return response


def item_json(row):
    id, seller_id, title, description, price, stock = row
    return {"id": id, "sellerId": seller_id, "title": title,
            "description": description, "price": price, "stock": stock}


def with_images(cursor, item):
    """item with its images' URLs, the main one first."""
    cursor.execute("SELECT filename FROM item_images WHERE item_id = ? "
                   "ORDER BY position;", (item["id"],))
    item["images"] = [common.image_url(name) for (name,) in cursor.fetchall()]
    return item


# Images

@app.route("/listings/<int:id>/images", methods=["POST"])
def add_image(request, id):
    """The body is the image itself; it goes after the item's others."""
    seller_id = common.user_id(request)
    if len(request.body) > MAX_IMAGE_BYTES:
        raise InvalidImage(f"Images must be at most {MAX_IMAGE_BYTES} bytes.")
    extension = next((ext for signature, ext in SIGNATURES
                      if request.body.startswith(signature)), None)
    if request.body[:4] == b"RIFF" and request.body[8:12] == b"WEBP":
        extension = "webp"
    if extension is None:
        raise InvalidImage("Send a JPEG, PNG, GIF or WebP image.")

    filename = f"{secrets.token_hex(16)}.{extension}"
    path = os.path.join(IMAGES, filename)
    cursor = db.cursor()
    with open(path, "wb") as file:
        file.write(request.body)
    try:
        with db.transaction():
            own_item(cursor, id, seller_id)
            cursor.execute("SELECT MAX(position) FROM item_images "
                           "WHERE item_id = ?;", (id,))
            (last,) = cursor.fetchone()
            cursor.execute("INSERT INTO item_images (item_id, position, "
                           "filename) VALUES (?, ?, ?);",
                           (id, 0 if last is None else last + 1, filename))
            cursor.execute("SELECT * FROM items WHERE id = ?;", (id,))
            item = with_images(cursor, item_json(cursor.fetchone()))
    except BaseException:
        os.remove(path)
        raise
    return jsonify(item, 201)


@app.route("/listings/<int:id>/images", methods=["PUT"])
def order_images(request, id):
    """Body: {images}, the item's image URLs in their new order, the main
    one first."""
    seller_id = common.user_id(request)
    urls = common.json_object(request).get("images")
    if not (isinstance(urls, list) and all(isinstance(u, str) for u in urls)):
        raise InvalidImage("images must be a list of the item's image URLs.")

    cursor = db.cursor()
    with db.transaction():
        own_item(cursor, id, seller_id)
        cursor.execute("SELECT id, filename FROM item_images "
                       "WHERE item_id = ?;", (id,))
        by_url = {common.image_url(name): image_id
                  for image_id, name in cursor.fetchall()}
        if sorted(urls) != sorted(by_url):
            raise InvalidImage("images must list each of the item's images "
                               "once.")
        for position, url in enumerate(urls):
            cursor.execute("UPDATE item_images SET position = ? WHERE id = ?;",
                           (position, by_url[url]))
        cursor.execute("SELECT * FROM items WHERE id = ?;", (id,))
        return jsonify(with_images(cursor, item_json(cursor.fetchone())))


@app.route("/images/<string:name>")
def image(request, name):
    response = send_file(request, IMAGES, name)
    # Each name is random and never reused, so a copy never goes stale.
    response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return response


# Item pages and reviews

@app.route("/items/<int:id>")
def item_page(request, id):
    cursor = db.cursor()
    cursor.execute("SELECT * FROM items WHERE id = ?;", (id,))
    row = cursor.fetchone()
    if row is None:
        raise NoSuchItem(f"There's no item {id}.")
    item = with_images(cursor, item_json(row))
    cursor.execute("SELECT rating FROM reviews WHERE item_id = ?;", (id,))
    ratings = [rating for (rating,) in cursor.fetchall()]
    # Worked out on each read, so there's no running total to drift.
    item["rating"] = {"count": len(ratings),
                      "average": (round(sum(ratings) / len(ratings), 1)
                                  if ratings else None)}
    response = jsonify(item)
    # The page shows the stock left, so always ask again.
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/items/<int:id>/reviews")
def reviews(request, id):
    limit, cursor_id = common.page_args(request, 2**63 - 1)
    cursor = db.cursor()
    cursor.execute("SELECT id, user_id, rating, body, created_at FROM reviews "
                   "WHERE item_id = ? AND id < ? ORDER BY id DESC LIMIT ?;",
                   (id, cursor_id, limit))
    rows = cursor.fetchall()
    found = []
    for review_id, user_id, rating, body, created_at in rows:
        cursor.execute("SELECT COUNT(*) FROM review_votes "
                       "WHERE review_id = ?;", (review_id,))
        found.append({"id": review_id, "userId": user_id, "rating": rating,
                      "body": body, "createdAt": created_at,
                      "helpful": cursor.fetchone()[0]})
    next_cursor = rows[-1][0] if len(rows) == limit else None
    response = jsonify({"reviews": found, "nextCursor": next_cursor})
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/reviews", methods=["POST"])
def add_review(request):
    """Body: {itemId, rating, body}. Only a buyer of the item, once."""
    user_id = common.user_id(request)
    body = common.json_object(request)
    item_id, rating, text = (body.get("itemId"), body.get("rating"),
                             body.get("body", ""))
    if not common.whole_number(item_id):
        raise InvalidReview("itemId must be an item's id.")
    if not common.whole_number(rating) or not 1 <= rating <= 5:
        raise InvalidReview("rating must be a whole number from 1 to 5.")
    if not isinstance(text, str):
        raise InvalidReview("body must be text.")

    cursor = db.cursor()
    cursor.execute("SELECT order_id FROM order_lines WHERE item_id = ?;",
                   (item_id,))
    orders_with_item = {order_id for (order_id,) in cursor.fetchall()}
    cursor.execute("SELECT id FROM orders WHERE user_id = ? "
                   "AND status = 'PAID';", (user_id,))
    if not orders_with_item & {order_id for (order_id,) in cursor.fetchall()}:
        raise NotABuyer(f"Only buyers of item {item_id} can review it.")
    try:
        cursor.execute("INSERT INTO reviews (item_id, user_id, rating, body, "
                       "created_at) VALUES (?, ?, ?, ?, ?) "
                       "RETURNING id, user_id, rating, body, created_at;",
                       (item_id, user_id, rating, text, int(time.time())))
    except tinysqlclient.IntegrityError as error:
        if error.sqlstate == "23505":
            raise AlreadyReviewed(f"You've already reviewed item {item_id}.")
        raise
    id, user_id, rating, text, created_at = cursor.fetchone()
    return jsonify({"id": id, "userId": user_id, "rating": rating,
                    "body": text, "createdAt": created_at, "helpful": 0}, 201)


@app.route("/reviews/<int:id>/helpful", methods=["PUT"])
def vote_helpful(request, id):
    """One vote per user, so sending it again changes nothing."""
    user_id = common.user_id(request)
    cursor = db.cursor()
    cursor.execute("SELECT user_id FROM reviews WHERE id = ?;", (id,))
    row = cursor.fetchone()
    if row is None:
        raise NoSuchReview(f"There's no review {id}.")
    if row[0] == user_id:
        raise OwnReview("You can't vote for your own review.")
    try:
        cursor.execute("INSERT INTO review_votes (review_id, user_id) "
                       "VALUES (?, ?);", (id, user_id))
    except tinysqlclient.IntegrityError as error:
        if error.sqlstate != "23505":
            raise
    return Response(b"", 204)


# The wishlist

@app.route("/users/me/wishlist")
def wishlist(request):
    user_id = common.user_id(request)
    cursor = db.cursor()
    # shortcut: not paged, as a wishlist is short; page it as
    # /users/me/listings is if they grow.
    cursor.execute("SELECT item_id FROM wishlist WHERE user_id = ? "
                   "ORDER BY created_at DESC;", (user_id,))
    ids = [item_id for (item_id,) in cursor.fetchall()]
    found = common.item_summaries(cursor, ids)
    response = jsonify({"items": [found[id] for id in ids if id in found]})
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/users/me/wishlist/<int:item_id>", methods=["PUT"])
def save_item(request, item_id):
    user_id = common.user_id(request)
    cursor = db.cursor()
    cursor.execute("SELECT id FROM items WHERE id = ?;", (item_id,))
    if cursor.fetchone() is None:
        raise NoSuchItem(f"There's no item {item_id}.")
    try:
        cursor.execute("INSERT INTO wishlist (user_id, item_id, created_at) "
                       "VALUES (?, ?, ?);",
                       (user_id, item_id, int(time.time())))
    except tinysqlclient.IntegrityError as error:
        if error.sqlstate != "23505":
            raise
    return Response(b"", 204)


@app.route("/users/me/wishlist/<int:item_id>", methods=["DELETE"])
def unsave_item(request, item_id):
    user_id = common.user_id(request)
    db.cursor().execute("DELETE FROM wishlist WHERE user_id = ? "
                        "AND item_id = ?;", (user_id, item_id))
    return Response(b"", 204)
