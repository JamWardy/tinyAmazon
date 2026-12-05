"""The order service: reserve, pay, confirm, as DESIGN.md's ordering
flow, all in one POST /orders, for one or more lines; and each user's
orders, and each seller's sales.

From tinyAmazon/: python -m tinyhttp --host 127.0.0.1 --port 8004 shop.orders:app
"""

import time
from dataclasses import dataclass, field

import tinysqlclient
from tinyweb import App, jsonify

from shop import common, payments
from shop.errors import (CardDeclined, InvalidOrder, InvalidPage, KeyReused,
                         MissingIdempotencyKey, NoSuchItem, NotEnoughStock,
                         OrderClosed)

RESERVE_SECONDS = 600
MAX_KEY_LENGTH = 255
MAX_LINES = 100
ADDRESS_FIELDS = ("name", "line1", "city", "postcode")
DAY = 86400

app = App(__name__, static_folder=None)
common.handle_errors(app)
db = common.connect(common.PRIMARY_PORT)
common.add_health(app, db, "orders")


@dataclass
class Line:
    item_id: int
    quantity: int
    unit_price: int


@dataclass
class Order:
    """A row of orders, in its columns' order, for SELECT * and
    RETURNING *, and its lines."""
    id: int
    user_id: int
    status: str
    expires_at: int
    idempotency_key: str
    charge_id: str | None
    created_at: int
    ship_name: str
    ship_line1: str
    ship_city: str
    ship_postcode: str
    lines: list = field(default_factory=list)

    def address(self):
        return dict(zip(ADDRESS_FIELDS, (self.ship_name, self.ship_line1,
                                         self.ship_city, self.ship_postcode)))

    def total(self):
        return sum(line.quantity * line.unit_price for line in self.lines)

    def to_json(self, items=None):
        """With items, {id: summary}, each line also has its item's title
        and image."""
        lines = []
        for line in self.lines:
            shown = {"itemId": line.item_id, "quantity": line.quantity,
                     "unitPrice": line.unit_price}
            if items is not None:
                item = items.get(line.item_id, {})
                shown["title"] = item.get("title")
                shown["image"] = item.get("image")
            lines.append(shown)
        return {"id": self.id, "userId": self.user_id, "status": self.status,
                "expiresAt": self.expires_at,
                "idempotencyKey": self.idempotency_key,
                "chargeId": self.charge_id, "createdAt": self.created_at,
                "address": self.address(), "lines": lines,
                "total": self.total()}


@app.route("/orders", methods=["POST"])
def place_order(request):
    """Body: {lines: [{itemId, quantity}], address: {name, line1, city,
    postcode}}."""
    user_id = common.user_id(request)
    key = request.headers.get("Idempotency-Key", "")
    if not key:
        raise MissingIdempotencyKey("Send an Idempotency-Key header, the "
                                    "same on every retry.")
    if len(key) > MAX_KEY_LENGTH:
        raise InvalidOrder(f"The Idempotency-Key must be at most "
                           f"{MAX_KEY_LENGTH} characters.")
    body = common.json_object(request)
    wanted = order_lines(body.get("lines"))
    address = order_address(body.get("address"))

    order = find_or_reserve(user_id, key, wanted, address)
    if order.status == "PENDING":
        order = pay_and_confirm(order)
    if order.status == "PAID":
        return jsonify(order.to_json(), 201)
    if order.status == "CANCELLED":
        # Again, in case the refund failed the first time; its key makes
        # this a no-op if it didn't.
        payments.refund(order.id, order.charge_id)
    raise OrderClosed(f"Order {order.id} is {order.status}; start again "
                      f"with a new Idempotency-Key.")


def order_lines(lines):
    """{item id: quantity} from the body's lines, or InvalidOrder."""
    if not isinstance(lines, list) or not 1 <= len(lines) <= MAX_LINES:
        raise InvalidOrder(f"lines must be a list of 1 to {MAX_LINES} "
                           f"{{itemId, quantity}}.")
    wanted = {}
    for line in lines:
        if not isinstance(line, dict):
            raise InvalidOrder("Each line must be {itemId, quantity}.")
        item_id, quantity = line.get("itemId"), line.get("quantity")
        if not common.whole_number(item_id):
            raise InvalidOrder("itemId must be an item's id.")
        if not common.whole_number(quantity) or quantity == 0:
            raise InvalidOrder("quantity must be a whole number, from 1 up.")
        if item_id in wanted:
            raise InvalidOrder(f"Item {item_id} is on two lines; send it "
                               f"once.")
        wanted[item_id] = quantity
    return wanted


def order_address(address):
    if not isinstance(address, dict) or not all(
            isinstance(address.get(name), str) and address[name].strip()
            for name in ADDRESS_FIELDS):
        raise InvalidOrder("address must have a name, line1, city and "
                           "postcode, each text.")
    return {name: address[name].strip() for name in ADDRESS_FIELDS}


def find_or_reserve(user_id, key, wanted, address):
    """The order this key already made, or a new PENDING one."""
    while True:
        order = find(user_id, key)
        if order:
            sent = {line.item_id: line.quantity for line in order.lines}
            if (sent, order.address()) != (wanted, address):
                raise KeyReused(f"Idempotency-Key {key} was used for order "
                                f"{order.id}, with different lines or "
                                f"address.")
            return order
        try:
            return reserve(user_id, key, wanted, address)
        except tinysqlclient.IntegrityError as error:
            if error.sqlstate != "23505":
                raise
            # A retry with the same key got there first: find its order.


def find(user_id, key):
    cursor = db.cursor()
    cursor.execute("SELECT * FROM orders "
                   "WHERE user_id = ? AND idempotency_key = ?;",
                   (user_id, key))
    row = cursor.fetchone()
    return with_lines(cursor, Order(*row)) if row else None


def with_lines(cursor, order):
    cursor.execute("SELECT item_id, quantity, unit_price FROM order_lines "
                   "WHERE order_id = ? ORDER BY id;", (order.id,))
    order.lines = [Line(*row) for row in cursor.fetchall()]
    return order


def lock_items(cursor, item_ids):
    """{item id: (price, stock)}, each row locked, in id order, so two
    orders always lock in the same order. NoSuchItem for a missing one."""
    found = {}
    for item_id in sorted(item_ids):
        cursor.execute("SELECT price, stock FROM items WHERE id = ? "
                       "FOR UPDATE;", (item_id,))
        row = cursor.fetchone()
        if row is None:
            raise NoSuchItem(f"There's no item {item_id}.")
        found[item_id] = row
    return found


def reserve(user_id, key, wanted, address):
    now = int(time.time())
    cursor = db.cursor()
    with db.transaction():
        items = lock_items(cursor, wanted)
        check_available(cursor, wanted,
                        {id: stock for id, (_, stock) in items.items()}, now)
        cursor.execute("INSERT INTO orders (user_id, status, expires_at, "
                       "idempotency_key, created_at, ship_name, ship_line1, "
                       "ship_city, ship_postcode) "
                       "VALUES (?, 'PENDING', ?, ?, ?, ?, ?, ?, ?) "
                       "RETURNING *;",
                       (user_id, now + RESERVE_SECONDS, key, now,
                        *(address[name] for name in ADDRESS_FIELDS)))
        order = Order(*cursor.fetchone())
        for item_id, quantity in wanted.items():
            cursor.execute("INSERT INTO order_lines (order_id, item_id, "
                           "quantity, unit_price) VALUES (?, ?, ?, ?);",
                           (order.id, item_id, quantity, items[item_id][0]))
        return with_lines(cursor, order)


def check_available(cursor, wanted, stock, now):
    """NotEnoughStock, naming every short line, unless each item's stock,
    less what unexpired PENDING orders hold, covers its quantity. Call it
    with the items locked."""
    # Until TinySQL has JOIN: the live reservations' ids, then each item's
    # lines among them.
    cursor.execute("SELECT id FROM orders WHERE status = 'PENDING' "
                   "AND expires_at > ?;", (now,))
    live = {id for (id,) in cursor.fetchall()}
    short = []
    for item_id, quantity in wanted.items():
        cursor.execute("SELECT order_id, quantity FROM order_lines "
                       "WHERE item_id = ?;", (item_id,))
        held = sum(q for order_id, q in cursor.fetchall() if order_id in live)
        available = stock[item_id] - held
        if available < quantity:
            short.append(f"item {item_id} has {max(available, 0)} left, you "
                         f"asked for {quantity}")
    if short:
        raise NotEnoughStock("; ".join(short).capitalize() + ".")


def pay_and_confirm(order):
    try:
        charge_id = payments.charge(order.id, order.total())
    except CardDeclined:
        db.cursor().execute("UPDATE orders SET status = 'EXPIRED' "
                            "WHERE id = ? AND status = 'PENDING';",
                            (order.id,))
        raise

    now = int(time.time())
    cursor = db.cursor()
    sold_out = False
    with db.transaction():
        items = lock_items(cursor, [line.item_id for line in order.lines])
        # A retry of the same order may have confirmed it while this one
        # was paying.
        order = find(order.user_id, order.idempotency_key)
        if order.status != "PENDING":
            return order
        if order.expires_at <= now:
            # The reservation ran out while paying, so it no longer counts
            # in the sums; the stock may have gone to someone else.
            try:
                check_available(
                    cursor,
                    {line.item_id: line.quantity for line in order.lines},
                    {id: stock for id, (_, stock) in items.items()}, now)
            except NotEnoughStock:
                sold_out = True
        status = "CANCELLED" if sold_out else "PAID"
        cursor.execute("UPDATE orders SET status = ?, charge_id = ? "
                       "WHERE id = ?;", (status, charge_id, order.id))
        if not sold_out:
            for line in order.lines:
                cursor.execute("UPDATE items SET stock = stock - ? "
                               "WHERE id = ?;", (line.quantity, line.item_id))

    if sold_out:
        payments.refund(order.id, charge_id)
        raise NotEnoughStock("Your reservation ran out while paying, and "
                             "an item sold out; you've been refunded.")
    return find(order.user_id, order.idempotency_key)


@app.route("/users/me/orders")
def my_orders(request):
    user_id = common.user_id(request)
    limit, cursor_id = common.page_args(request, 2**63 - 1)
    cursor = db.cursor()
    cursor.execute("SELECT * FROM orders WHERE user_id = ? AND id < ? "
                   "ORDER BY id DESC LIMIT ?;", (user_id, cursor_id, limit))
    orders = [with_lines(cursor, Order(*row)) for row in cursor.fetchall()]
    items = common.item_summaries(
        cursor, [line.item_id for order in orders for line in order.lines])
    next_cursor = orders[-1].id if len(orders) == limit else None
    response = jsonify({"orders": [order.to_json(items) for order in orders],
                        "nextCursor": next_cursor})
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/users/me/sales")
def my_sales(request):
    """?days= (30 if left out, 1 to 365): the seller's paid sales on each
    UTC day, oldest first, today last."""
    seller_id = common.user_id(request)
    days = common.number_arg(request, "days", 30)
    if not 1 <= days <= 365:
        raise InvalidPage("days must be from 1 to 365.")
    today = int(time.time()) // DAY * DAY
    start = today - (days - 1) * DAY

    cursor = db.cursor()
    # Until TinySQL has JOIN: the seller's items, their lines, and the
    # shop's paid orders in the window, matched up here.
    cursor.execute("SELECT id FROM items WHERE seller_id = ?;", (seller_id,))
    item_ids = [id for (id,) in cursor.fetchall()]
    cursor.execute("SELECT id, created_at FROM orders WHERE status = 'PAID' "
                   "AND created_at >= ?;", (start,))
    paid = dict(cursor.fetchall())
    revenue, units = [0] * days, [0] * days
    for item_id in item_ids:
        cursor.execute("SELECT order_id, quantity, unit_price FROM "
                       "order_lines WHERE item_id = ?;", (item_id,))
        for order_id, quantity, unit_price in cursor.fetchall():
            if order_id in paid:
                day = (paid[order_id] - start) // DAY
                revenue[day] += quantity * unit_price
                units[day] += quantity
    response = jsonify({"days": [
        {"date": time.strftime("%Y-%m-%d", time.gmtime(start + i * DAY)),
         "revenue": revenue[i], "units": units[i]} for i in range(days)]})
    response.headers["Cache-Control"] = "no-store"
    return response
