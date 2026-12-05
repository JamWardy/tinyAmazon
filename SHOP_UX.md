# The shop's UX

How the shop's pages in `shop/web/` look and behave. `DESIGN.md` covers
the system behind them; this file covers what a shopper or seller sees.
Every rule here was agreed with the user.

## Visual system

All in `shop/web/shop.css` as custom properties on `:root`.

| Token | Value | Used for |
|---|---|---|
| `--accent` | `#084a3c`, dark green | Buttons, links, focus, current nav item, chart bars |
| `--accent-soft` | `#e7f1ee` | Hover rows, drop zone |
| `--background`, `--card` | white | Page and cards |
| `--warning`, `--warning-soft` | `#b45309` amber, `#fdf3e3` | Low stock, "Only N left", "Sold out", the Low stock panel |
| `--ok` | `#2563a8`, blue | Paid orders, finished checkout steps |
| `--error` | `#c1121f` | Errors only; a saved item's heart uses `--accent` |
| `--control-line` | `#85938e`, green-grey | Input, select and textarea edges, 3.2:1 on white |

- Fonts are served from `shop/web/fonts/`, not a third party: Fraunces
  for `h1`–`h3`, Source Serif 4 for everything else. Both are Latin
  variable-weight `woff2` files from Fontsource.
- Native controls (checkboxes) take the accent through `accent-color`.
- Inputs, buttons and selects share one height, 2.5rem, and one focus
  style: the accent border with a soft ring.

## Search

- Filters sit in a side panel on the left: price as two boxes, Min and
  Max, in whole pounds, and "In stock only". There are no sliders. An
  empty or invalid box means no limit.
- Sort and Grid/List sit in a bar above the results.
- The default sort is newest first. The URL carries `sort=oldest` only
  when the shopper picks it.

## Nav

- A logged-in user is shown by the email they logged in with, saved
  when they log in, not by their numeric id.
- The link to a user's own listings is "Your listings", for every
  logged-in user. With nothing listed, the page says so and links to
  Sell.

## Cart and checkout

- Each cart line keeps the item's stock as last seen, and its quantity
  can't go above it.
- The checkout Cart step fetches every item again (`GET /items/<id>`) and
  marks, on the line itself, any item that is no longer listed or has
  less stock than the line asks for. Review still checks again before
  Pay.
- Checkout keeps its five steps: Cart, Address, Review, Pay, Done. From
  Address on, an order summary of the items and total sits in a column
  beside the step, and below it on narrow screens.
- The postcode is required but not checked against a pattern, so
  addresses outside the UK work.

## Items and listings

- Item pages and reviews show no seller or reviewer id.
- A price is at least 1p: listing or editing an item at £0 is refused,
  as tinypay can't charge 0.
- A seller can add photos to an existing listing from its Photos row on
  "Your listings", through `POST /listings/<id>/images`, as on Sell.

## Errors

- A shopper never sees an id. The API's error `detail` names them ("Item
  5 has 1 left"), so the pages never show it.
- Each kind of error a shopper can meet, by its `title`, has the shop's
  own words in `PROBLEMS` in `shop/web/shop.js`, such as "Only people
  who've bought this item can review it." Any other error shows its
  title alone.
- An order line whose item is gone says "An item no longer listed", not
  its id.
