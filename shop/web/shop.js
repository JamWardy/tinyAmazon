// What every page shares: calling the API, the token, the nav and cart
// drawer, the wishlist, toasts, and showing errors.

// The gateway. A different origin from the pages, so CORS lets them read
// its replies.
export const API = "http://localhost:8000";

export function token() {
  try {
    return localStorage.getItem("token");
  } catch {
    return null;
  }
}

function setToken(value) {
  localStorage.setItem("token", value);
}

export function logOut() {
  localStorage.removeItem("token");
  localStorage.removeItem("email");
}

// The email the user logged in with, for the nav, as no endpoint gives it.
export function userEmail() {
  try {
    return localStorage.getItem("email");
  } catch {
    return null;
  }
}

// The user's id, from the token's sub, or null. Only for showing; the
// gateway is what checks the token.
export function userId() {
  const value = token();
  if (!value) return null;
  try {
    const payload = value.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    return JSON.parse(atob(payload)).sub;
  } catch {
    return null;
  }
}

export function goToLogin() {
  const next = location.pathname + location.search;
  location.href = "/login?next=" + encodeURIComponent(next);
}

// Calls the API, giving {ok, status, data}, data the JSON body, if any.
// A network failure throws. A Blob body (an image) is sent as itself;
// anything else as JSON. With auth, the token is sent, and a 401 means
// it's missing or bad, so it's dropped and the user sent to log in.
export async function api(path, { method = "GET", body, headers = {}, auth = false } = {}) {
  const sent = { ...headers };
  let payload;
  if (body instanceof Blob) {
    sent["Content-Type"] = body.type || "application/octet-stream";
    payload = body;
  } else if (body !== undefined) {
    sent["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  if (auth && token()) sent["Authorization"] = "Bearer " + token();
  const response = await fetch(API + path, { method, headers: sent, body: payload });
  let data = null;
  try {
    data = await response.json();
  } catch {
    // No body, or not JSON.
  }
  if (auth && response.status === 401) {
    logOut();
    goToLogin();
  }
  return { ok: response.ok, status: response.status, data };
}

export async function logIn(email, password) {
  const reply = await api("/login", { method: "POST", body: { email, password } });
  if (reply.ok) {
    setToken(reply.data.token);
    localStorage.setItem("email", email);
  }
  return reply;
}

// What a shopper is told for each kind of error, by its title. The API's
// detail is written for programs and names ids, so it's never shown.
const PROBLEMS = {
  "Missing email or password": "Enter your email and password.",
  "Wrong email or password": "Wrong email or password. Check them and try again.",
  "Email already registered": "That email already has an account. Log in instead.",
  "Not logged in": "Log in to carry on.",
  "Not a buyer": "Only people who've bought this item can review it.",
  "Already reviewed": "You've already reviewed this item.",
  "No such item": "That item isn't listed any more.",
  "Not your listing": "You can only change your own listings.",
  "Not enough stock": "Some items in your cart don't have enough stock left. Check your cart and try again.",
  "Order closed": "This order timed out before it was paid. Go back to your cart to start again.",
  "Card declined": "The payment was declined.",
  "Payment failed": "The payment didn't go through. Try again.",
  "Too Many Requests": "Too many tries. Wait a minute and try again.",
};

// An error reply as one line for the user: the shop's own words for its
// kind, else its title alone, else the status.
export function problemText(reply) {
  const title = reply.data?.title;
  if (!title) return `Something went wrong (${reply.status}).`;
  return PROBLEMS[title] ?? title;
}

export function pounds(pence) {
  return "£" + (pence / 100).toFixed(2);
}

// An image path from the API, such as /images/ab12.jpg, as a URL.
export function imageUrl(path) {
  return API + path;
}

// Makes an element: el("a", {href: "/", className: "x"}, "text", child).
// Text is always set as text, never as HTML.
export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name in node && !name.startsWith("aria") && name !== "role") node[name] = value;
    else node.setAttribute(name, value);
  }
  node.append(...children.filter((child) => child !== null && child !== undefined));
  return node;
}

// The item's main image, or a grey box in its place.
export function thumbnail(path, alt = "") {
  if (!path) return el("div", { className: "thumb placeholder", "aria-hidden": "true" });
  return el("img", { className: "thumb", src: imageUrl(path), alt, loading: "lazy" });
}

// Five stars, filled to rating, rounded to the nearest whole star.
export function stars(rating) {
  const whole = Math.round(rating ?? 0);
  return el("span", { className: "stars", role: "img", "aria-label": `${rating ?? 0} out of 5 stars` },
            "★".repeat(whole) + "☆".repeat(5 - whole));
}

// Shows text in el, as an error or not.
export function say(target, text, isError = false) {
  target.textContent = text;
  target.classList.toggle("error", isError);
}

// A message that shows for a few seconds at the bottom of the page. An
// action, {label, run}, adds a button, and the toast stays longer.
export function toast(text, isError = false, action = null) {
  let box = document.querySelector("#toasts");
  if (!box) {
    box = el("div", { id: "toasts", "aria-live": "polite" });
    document.body.append(box);
  }
  const note = el("div", { className: isError ? "toast error" : "toast" }, text);
  if (action) {
    note.append(el("button", { type: "button", className: "toast-action", onclick: () => {
      note.remove();
      action.run();
    } }, action.label));
  }
  box.append(note);
  const shown = action ? 6000 : 3000;
  setTimeout(() => note.classList.add("leaving"), shown);
  setTimeout(() => note.remove(), shown + 400);
}

// Redraws a list of lines, each with data-item, putting focus back on the
// same control of the same line, by its name, if it had it.
export function keepingFocus(container, draw) {
  const active = document.activeElement;
  const line = container.contains(active) ? active.closest("[data-item]") : null;
  const name = active?.getAttribute("name");
  draw();
  if (!line || !name) return;
  const same = container.querySelector(`[data-item="${line.dataset.item}"] [name="${name}"]`);
  (same ?? container.closest("[tabindex]") ?? container).focus();
}

// Grey placeholders shaped like the content, while it loads.
export function skeletons(count, className = "card") {
  return Array.from({ length: count }, () =>
    el("li", { className: `${className} skeleton`, "aria-hidden": "true" },
       el("div", { className: "thumb" }), el("div", { className: "line" }),
       el("div", { className: "line short" })));
}

// The cart, kept in localStorage so it survives a reload: lines of
// {itemId, title, price, image, quantity, stock}. Prices and stock are as
// last seen; checkout fetches them again. stock is missing on lines from
// Buy again, so those aren't capped until checkout.

const CART = "cart";

export function cart() {
  try {
    const lines = JSON.parse(localStorage.getItem(CART));
    return Array.isArray(lines) ? lines : [];
  } catch {
    return [];
  }
}

function saveCart(lines) {
  localStorage.setItem(CART, JSON.stringify(lines));
  drawCart();
}

export function addToCart(item, quantity = 1) {
  const lines = cart();
  let line = lines.find((l) => l.itemId === item.id);
  if (!line) {
    line = { itemId: item.id, title: item.title, price: item.price,
             image: item.image ?? item.images?.[0] ?? null, quantity: 0 };
    lines.push(line);
  }
  if (item.stock !== undefined) line.stock = item.stock;
  const before = line.quantity;
  line.quantity = Math.min(before + quantity, line.stock ?? Infinity);
  const added = line.quantity - before;
  if (!added) {
    toast(`You already have all ${line.stock} of ${item.title} in your cart.`, true);
    return;
  }
  saveCart(lines);
  toast(added < quantity ? `Only ${line.stock} available: added ${added} × ${item.title}.`
                         : `Added ${added} × ${item.title} to your cart.`,
        false, { label: "View cart", run: openCart });
}

export function setQuantity(itemId, quantity) {
  const lines = cart();
  const line = lines.find((l) => l.itemId === itemId);
  if (!line) return;
  line.quantity = quantity;
  saveCart(lines.filter((l) => l.quantity > 0));
}

// Replaces the lines' prices, titles, images and stock with fresh ones.
export function refreshCart(items) {
  saveCart(cart().map((line) => {
    const item = items[line.itemId];
    return item ? { ...line, title: item.title, price: item.price,
                    image: item.images?.[0] ?? null, stock: item.stock } : line;
  }));
}

// Each line's item as it is now, by id; a line whose item is gone is
// missing. Throws if the shop can't be reached.
export async function freshItems() {
  const fresh = {};
  for (const line of cart()) {
    const reply = await api(`/items/${line.itemId}`);
    if (reply.ok) fresh[line.itemId] = reply.data;
  }
  return fresh;
}

// Removes the line, with Undo putting it back where it was.
export function removeLine(itemId) {
  const lines = cart();
  const at = lines.findIndex((l) => l.itemId === itemId);
  if (at < 0) return;
  const [line] = lines.splice(at, 1);
  saveCart(lines);
  toast(`Removed ${line.title}.`, false, { label: "Undo", run: () => {
    const now = cart();
    if (now.some((l) => l.itemId === itemId)) return;
    now.splice(at, 0, line);
    saveCart(now);
  } });
}

export function clearCart() {
  saveCart([]);
}

export function cartTotal(lines = cart()) {
  return lines.reduce((sum, l) => sum + l.price * l.quantity, 0);
}

// The cart drawer, made once per page by showNav: a modal <dialog>, so
// focus stays inside it, the page behind is inert, and Escape closes it.

function makeDrawer() {
  const drawer = el("dialog", { id: "cart-drawer", "aria-labelledby": "cart-heading" },
    el("div", { className: "drawer-head" },
       el("h2", { id: "cart-heading" }, "Your cart"),
       el("button", { type: "button", className: "icon", "aria-label": "Close cart",
                      onclick: closeCart }, "✕")),
    el("ul", { id: "cart-lines", tabIndex: -1 }),
    el("div", { className: "drawer-foot" },
       el("p", { id: "cart-total" }),
       el("a", { id: "cart-checkout", className: "button", href: "/checkout" }, "Checkout")));
  // A click on the backdrop lands on the dialog itself.
  drawer.addEventListener("click", (event) => {
    if (event.target === drawer) closeCart();
  });
  drawer.addEventListener("close", () => document.querySelector("#cart-button")?.focus());
  document.body.append(drawer);
  // Another tab changed the cart.
  window.addEventListener("storage", (event) => {
    if (event.key === CART) drawCart();
  });
}

export function openCart() {
  const drawer = document.querySelector("#cart-drawer");
  if (!drawer.open) drawer.showModal();
}

function closeCart() {
  document.querySelector("#cart-drawer").close();
}

function drawCart() {
  const list = document.querySelector("#cart-lines");
  const badge = document.querySelector("#cart-count");
  if (!list) return;
  const lines = cart();
  const count = lines.reduce((sum, l) => sum + l.quantity, 0);
  badge.textContent = count;
  badge.hidden = count === 0;
  keepingFocus(list, () => {
    list.replaceChildren(...lines.map((line) => el("li", { "data-item": line.itemId },
      thumbnail(line.image),
      el("div", {},
         el("a", { href: `/items/${line.itemId}` }, line.title),
         el("p", { className: "muted" }, pounds(line.price * line.quantity))),
      quantityPicker(line.quantity, (q) => setQuantity(line.itemId, q), 1, line.stock),
      el("button", { type: "button", name: "remove", className: "icon",
                     "aria-label": `Remove ${line.title}`,
                     onclick: () => removeLine(line.itemId) }, "✕"))));
    if (!lines.length) list.append(el("li", { className: "muted" }, "Your cart is empty."));
  });
  document.querySelector("#cart-total").textContent = `Total: ${pounds(cartTotal(lines))}`;
  document.querySelector("#cart-checkout").classList.toggle("disabled", !lines.length);
}

// − n + buttons around a number, calling onChange with each new value.
export function quantityPicker(value, onChange, min = 1, max = Infinity) {
  max ??= Infinity;
  const input = el("input", { type: "number", name: "quantity", min: String(min),
                              value: String(value), "aria-label": "Quantity" });
  if (max !== Infinity) input.max = String(max);
  const set = (n) => {
    n = Math.max(min, Math.min(max, Number.isFinite(n) ? Math.floor(n) : min));
    input.value = String(n);
    onChange(n);
  };
  input.addEventListener("change", () => set(Number(input.value)));
  return el("span", { className: "quantity" },
    el("button", { type: "button", name: "fewer", className: "secondary", "aria-label": "One fewer",
                   disabled: value <= min, onclick: () => set(Number(input.value) - 1) }, "−"),
    input,
    el("button", { type: "button", name: "more", className: "secondary", "aria-label": "One more",
                   disabled: value >= max, onclick: () => set(Number(input.value) + 1) }, "+"));
}

// Fills the page's <nav> with the links and who's logged in, and adds the
// menu button for narrow screens and the cart drawer.
export function showNav() {
  const header = document.querySelector("header");
  const nav = document.querySelector("nav");
  nav.id = "nav";
  nav.replaceChildren();
  const link = (href, text) => {
    const a = el("a", { href }, text);
    if (location.pathname === href) a.setAttribute("aria-current", "page");
    nav.append(a);
    return a;
  };
  link("/", "Search");
  link("/sell", "Sell");
  if (userId()) {
    link("/orders", "Orders");
    link("/wishlist", "Saved");
    link("/listings", "Your listings");
    const email = userEmail();
    if (email) nav.append(el("span", { className: "who" }, email));
    // Not through link(), as its "/" would mark it as the current page.
    nav.append(el("a", { href: "/", onclick: () => logOut() }, "Log out"));
  } else {
    link("/login", "Log in");
  }
  // Outside the nav, so it stays in sight when the nav folds on phones.
  const cartButton = el("button", { type: "button", id: "cart-button", className: "secondary",
                                    onclick: openCart },
                        "Cart ", el("span", { id: "cart-count", className: "badge" }));

  const menu = el("button", { type: "button", className: "menu-toggle secondary",
                              "aria-controls": "nav", "aria-expanded": "false",
                              "aria-label": "Menu" }, "☰");
  const setMenu = (open) => {
    header.classList.toggle("menu-open", open);
    menu.setAttribute("aria-expanded", String(open));
    menu.textContent = open ? "✕" : "☰";
  };
  menu.addEventListener("click", () => setMenu(!header.classList.contains("menu-open")));
  document.addEventListener("click", (event) => {
    if (!header.contains(event.target)) setMenu(false);
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && header.classList.contains("menu-open")) {
      setMenu(false);
      menu.focus();
    }
  });
  nav.after(cartButton, menu);
  makeDrawer();
  drawCart();
}

// The wishlist: the ids of the user's saved items, fetched once a page.

// The promise, not the set, is kept, so every heart on the page waits for
// the one fetch.
let saved = null;

export function savedIds() {
  saved ??= (async () => {
    const ids = new Set();
    if (!token()) return ids;
    try {
      const reply = await api("/users/me/wishlist", { auth: true });
      if (reply.ok) for (const item of reply.data.items) ids.add(item.id);
    } catch {
      // Hearts just show as empty.
    }
    return ids;
  })();
  return saved;
}

// Saves or unsaves the item, showing the change at once and undoing it
// if the server says no. Gives whether it worked.
export async function setSaved(itemId, save) {
  if (!token()) {
    goToLogin();
    return false;
  }
  const ids = await savedIds();
  if (save) ids.add(itemId);
  else ids.delete(itemId);
  let reply;
  try {
    reply = await api(`/users/me/wishlist/${itemId}`, { method: save ? "PUT" : "DELETE", auth: true });
  } catch {
    reply = null;
  }
  if (reply?.ok) return true;
  if (save) ids.delete(itemId);
  else ids.add(itemId);
  toast(reply ? problemText(reply) : "Couldn't reach the shop.", true);
  return false;
}

// A heart button that saves the item to the wishlist.
export function heartButton(itemId) {
  const button = el("button", { type: "button", className: "heart" });
  const show = (on) => {
    button.textContent = on ? "♥" : "♡";
    button.setAttribute("aria-pressed", String(on));
    button.setAttribute("aria-label", on ? "Remove from saved" : "Save for later");
  };
  show(false);
  savedIds().then((ids) => show(ids.has(itemId)));
  button.addEventListener("click", async () => {
    const on = button.getAttribute("aria-pressed") !== "true";
    show(on);
    if (!(await setSaved(itemId, on))) show(!on);
  });
  return button;
}
