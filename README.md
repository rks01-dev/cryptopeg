# CryptoPeg

Standalone currency conversion website and reusable FastAPI service. It returns indicative reference values; it does not execute trades or guarantee a transaction price.

## Start locally

```bash
cd ~/cryptopeg
cp .env.example .env
# Optional: add your CoinGecko Demo API key to .env to enable crypto quotes.
source venv/bin/activate
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open the website at <http://localhost:8000>, API docs at <http://localhost:8000/docs>, and health at <http://localhost:8000/api/v1/health>. Stop the server with Ctrl+C and leave the environment with `deactivate`.

Dependencies are installed only inside `venv/`. Install or refresh them with `venv/bin/pip install -r requirements.txt`.

## API

`GET /api/v1/currencies` lists available fiat currencies from Frankfurter, the configured crypto set, and e₹ (`EINR`).

`GET /api/v1/rates/{base_currency}` returns available rates for one base currency.

`POST /api/v1/convert` accepts JSON such as:

```json
{"from_currency":"INR","to_currency":"USD","amount":"10000"}
```

The response includes the converted amount, exchange rate, provider, observation timestamp, and `rate_status` (`updated` or `cached`). Invalid requests return 422; temporary provider failures return 503. The API is frontend independent and described by OpenAPI/Swagger.

## Providers and currency behavior

- **Fiat:** Frankfurter v1, which aggregates published reference rates. These are not tick-by-tick executable prices.
- **Crypto:** CoinGecko Simple Price API, using USD as the bridge. Set `COINGECKO_API_KEY` in `.env` to a CoinGecko Demo key. Without a working key/provider response, crypto conversions return 503; no substitute price is shown.
- **Digital Rupee:** `EINR` maps to INR at 1:1. It is labeled as an RBI digital currency and is not treated as a crypto asset.

Rates are cached in process for `RATE_CACHE_TTL_SECONDS` (default 300 seconds). The timestamp is the provider observation date/time when supplied. Cached data is marked `cached`; if refresh fails after cache expiry, CryptoPeg reports the provider error instead of silently presenting stale data as current. Cache is per process and is not shared between multiple workers.

There is no customer API-key, subscription, payment, or quota layer in this initial version. No owner quota is applied. CORS is same-origin by default; set `CORS_ORIGINS` to a comma-separated allowlist only when the frontend is hosted separately.

## Project structure

```text
cryptopeg/
├── app/
│   ├── api/routes.py
│   ├── core/config.py
│   ├── schemas/conversion.py
│   ├── services/rates.py
│   ├── static/{css/site.css,js/app.js}
│   ├── templates/index.html
│   └── main.py
├── tests/
├── venv/
├── .env.example
├── .gitignore
├── README.md
└── requirements.txt
```
