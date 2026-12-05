CREATE TABLE users (
    id            INT PRIMARY KEY AUTOINCREMENT,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL      -- salt and scrypt hash, as hex
);

CREATE TABLE items (
    id          INT PRIMARY KEY AUTOINCREMENT,
    seller_id   INT NOT NULL,
    title       TEXT NOT NULL,
    description TEXT,                -- may be left out
    price       INT NOT NULL,        -- pence, below 2^31 so search can sort by price * 2^32 + id
    stock       INT NOT NULL
);

CREATE TABLE item_images (
    id       INT PRIMARY KEY AUTOINCREMENT,
    item_id  INT NOT NULL,
    position INT NOT NULL,           -- 0 is the main image
    filename TEXT NOT NULL UNIQUE    -- in shop/images/
);

CREATE INDEX item_images_item ON item_images (item_id);

CREATE TABLE orders (
    id              INT PRIMARY KEY AUTOINCREMENT,
    user_id         INT NOT NULL,
    status          TEXT NOT NULL,   -- PENDING, PAID, EXPIRED or CANCELLED
    expires_at      INT NOT NULL,    -- Unix seconds
    idempotency_key TEXT NOT NULL,
    charge_id       TEXT,            -- set once paid
    created_at      INT NOT NULL,    -- Unix seconds
    ship_name       TEXT NOT NULL,
    ship_line1      TEXT NOT NULL,
    ship_city       TEXT NOT NULL,
    ship_postcode   TEXT NOT NULL,
    UNIQUE (user_id, idempotency_key)
);

CREATE INDEX orders_expires ON orders (expires_at);
CREATE INDEX orders_user ON orders (user_id);

CREATE TABLE order_lines (
    id         INT PRIMARY KEY AUTOINCREMENT,
    order_id   INT NOT NULL,
    item_id    INT NOT NULL,
    quantity   INT NOT NULL,
    unit_price INT NOT NULL          -- pence, from the item when reserved
);

CREATE INDEX order_lines_order ON order_lines (order_id);
CREATE INDEX order_lines_item ON order_lines (item_id);

CREATE TABLE reviews (
    id         INT PRIMARY KEY AUTOINCREMENT,
    item_id    INT NOT NULL,
    user_id    INT NOT NULL,
    rating     INT NOT NULL,         -- 1 to 5
    body       TEXT NOT NULL,
    created_at INT NOT NULL,         -- Unix seconds
    UNIQUE (item_id, user_id)
);

CREATE INDEX reviews_item ON reviews (item_id);

CREATE TABLE review_votes (
    review_id INT NOT NULL,
    user_id   INT NOT NULL,
    PRIMARY KEY (review_id, user_id)
);

CREATE TABLE wishlist (
    user_id    INT NOT NULL,
    item_id    INT NOT NULL,
    created_at INT NOT NULL,         -- Unix seconds
    PRIMARY KEY (user_id, item_id)
);
