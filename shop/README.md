# Shop

From `tinyAmazon/`:

```sh
make -C tinysql
make -C tinyproxy
shop/db/reset.sh
export SHOP_JWT_SECRET=$(openssl rand -hex 32)
export TINYPAY_SECRET=$(openssl rand -hex 32)
just run
```

Open http://localhost:8080. Ctrl-C stops it.

In tinybrowser, from `tinyAmazon/` in a second terminal:

```sh
make -C tinybrowser
tinybrowser/tinybrowser http://localhost:8080/
```
