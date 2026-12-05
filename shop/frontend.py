"""The shop's pages, from shop/web/, as "The frontend" in DESIGN.md says.

From tinyAmazon/: python -m tinyhttp --host 127.0.0.1 --port 8080 shop.frontend:app
"""

from tinyweb import App
from tinyweb.static import send_file

from shop import common

# Its CSS and JavaScript are at /static/.
app = App(__name__, static_folder="web")
common.add_health(app)


@app.route("/")
def search(request):
    return send_file(request, app.static_folder, "index.html")


@app.route("/login")
def login(request):
    return send_file(request, app.static_folder, "login.html")


@app.route("/sell")
def sell(request):
    return send_file(request, app.static_folder, "sell.html")


@app.route("/listings")
def listings(request):
    return send_file(request, app.static_folder, "listings.html")


@app.route("/items/<int:id>")
def item(request, id):
    # The page reads the id from its own URL.
    return send_file(request, app.static_folder, "item.html")


@app.route("/checkout")
def checkout(request):
    return send_file(request, app.static_folder, "checkout.html")


@app.route("/orders")
def orders(request):
    return send_file(request, app.static_folder, "orders.html")


@app.route("/wishlist")
def wishlist(request):
    return send_file(request, app.static_folder, "wishlist.html")
