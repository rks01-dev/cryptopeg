"""Provider adapters and short-lived cache for reference exchange rates."""
from datetime import datetime, timezone
from decimal import Decimal, localcontext
import logging
import time

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)
FIAT_URL = "https://api.frankfurter.dev/v1"
CRYPTO_URL = "https://api.coingecko.com/api/v3"
CRYPTO_IDS = {
    "BTC": "bitcoin", "ETH": "ethereum", "USDT": "tether", "USDC": "usd-coin",
    "BNB": "binancecoin", "SOL": "solana", "XRP": "ripple",
}
DIGITAL = {"EINR": "INR"}
_cache: dict[str, tuple[float, dict]] = {}
_currency_cache: tuple[float, list[dict]] | None = None


class RateUnavailable(Exception):
    pass


async def _get_json(url: str, params: dict | None = None, headers: dict | None = None) -> dict:
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(url, params=params, headers=headers)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError("Malformed provider response")
        return data


async def currencies() -> list[dict]:
    global _currency_cache
    now = time.monotonic()
    if _currency_cache and now - _currency_cache[0] < 86400:
        return _currency_cache[1]
    fiat_available = False
    try:
        fiat = await _get_json(f"{FIAT_URL}/currencies")
        fiat_available = True
        items = [{"code": code, "name": name, "symbol": code, "category": "fiat", "provider": "Frankfurter"}
                 for code, name in fiat.items()]
    except Exception as exc:
        logger.warning("Fiat currency list unavailable: %s", exc)
        items = []
    for code, coin_id in CRYPTO_IDS.items():
        labels = {"BTC":"Bitcoin", "ETH":"Ethereum", "USDT":"Tether", "USDC":"USD Coin", "BNB":"BNB", "SOL":"Solana", "XRP":"XRP"}
        items.append({"code": code, "name": labels[code], "symbol": code, "category": "crypto", "provider": "CoinGecko", "provider_id": coin_id})
    items.append({"code":"EINR", "name":"Digital Rupee (e₹)", "symbol":"e₹", "category":"digital", "provider":"INR peg"})
    if fiat_available:
        _currency_cache = (now, items)
    return items


async def _fiat_rates(base: str) -> dict:
    key = f"fiat:{base}"
    now = time.monotonic()
    if key in _cache and now - _cache[key][0] < settings.rate_cache_ttl_seconds:
        return {**_cache[key][1], "status": "cached"}
    data = await _get_json(f"{FIAT_URL}/latest", {"base": base})
    rates = data.get("rates")
    if not isinstance(rates, dict) or not rates:
        raise RateUnavailable("Fiat provider returned no rates")
    result = {code: Decimal(str(rate)) for code, rate in rates.items()}
    result[base] = Decimal(1)
    payload = {"rates": result, "updated": data.get("date", ""), "source": "Frankfurter", "status": "updated"}
    _cache[key] = (now, payload)
    return payload


async def _crypto_prices(ids: list[str], vs: list[str]) -> dict:
    key = "crypto:" + ",".join(sorted(ids)) + ":" + ",".join(sorted(vs))
    now = time.monotonic()
    if key in _cache and now - _cache[key][0] < settings.rate_cache_ttl_seconds:
        return {**_cache[key][1], "status": "cached"}
    headers = {"x-cg-demo-api-key": settings.coingecko_api_key} if settings.coingecko_api_key else None
    params = {"ids": ",".join(sorted(set(ids))), "vs_currencies": ",".join(sorted(set(vs))), "include_last_updated_at": "true"}
    try:
        data = await _get_json(f"{CRYPTO_URL}/simple/price", params, headers)
    except Exception as exc:
        logger.warning("Crypto provider request failed: %s", exc)
        raise RateUnavailable("Cryptocurrency rates are temporarily unavailable; configure a CoinGecko Demo key in .env") from exc
    if not isinstance(data, dict) or not data:
        raise RateUnavailable("Crypto provider returned no rates")
    observed = [entry.get("last_updated_at") for entry in data.values() if isinstance(entry, dict) and entry.get("last_updated_at")]
    timestamp = datetime.fromtimestamp(min(observed), timezone.utc).isoformat() if observed else datetime.now(timezone.utc).isoformat()
    payload = {"data": data, "updated": timestamp, "source": "CoinGecko", "status": "updated"}
    _cache[key] = (now, payload)
    return payload


async def conversion_rate(source: str, target: str) -> dict:
    source, target = source.upper(), target.upper()
    source_crypto, target_crypto = source in CRYPTO_IDS, target in CRYPTO_IDS
    source_fiat = source == "EINR" or not source_crypto
    target_fiat = target == "EINR" or not target_crypto
    source_effective = DIGITAL.get(source, source)
    target_effective = DIGITAL.get(target, target)
    known_codes = {item["code"] for item in await currencies()}
    if source not in known_codes:
        raise ValueError(f"Unsupported currency: {source}")
    if target not in known_codes:
        raise ValueError(f"Unsupported currency: {target}")
    if source == target:
        return {"rate": Decimal(1), "source": "identity", "updated": datetime.now(timezone.utc).isoformat(), "status":"updated"}
    if source_fiat and target_fiat:
        base = await _fiat_rates(source_effective)
        if target_effective not in base["rates"]:
            raise ValueError(f"Unsupported fiat currency: {target}")
        return {"rate": base["rates"][target_effective], "source": base["source"], "updated": base["updated"], "status":base["status"]}

    # Use USD as the shared quote currency. Fiat conversion to/from USD is supplied by Frankfurter.
    fiat_codes = [x for x in (source_effective, target_effective) if x not in CRYPTO_IDS]
    fiat_values: dict[str, Decimal] = {"USD": Decimal(1)}
    fiat_updated = ""
    if any(code != "USD" for code in fiat_codes):
        # Frankfurter gives arbitrary fiat relative to one base. USD base makes a shared USD bridge.
        fx = await _fiat_rates("USD")
        fiat_values.update(fx["rates"])
        fiat_updated = fx["updated"]
    ids = [CRYPTO_IDS[x] for x in (source, target) if x in CRYPTO_IDS]
    quotes = ["usd"]
    crypto = await _crypto_prices(ids, quotes)
    prices: dict[str, Decimal] = {}
    for code in (source, target):
        if code in CRYPTO_IDS:
            coin = crypto["data"].get(CRYPTO_IDS[code], {}).get("usd")
            if coin is None:
                raise ValueError(f"Unsupported cryptocurrency: {code}")
            prices[code] = Decimal(str(coin))
    source_usd = prices[source] if source_crypto else Decimal(1) / fiat_values.get(source_effective, Decimal(0))
    target_usd = prices[target] if target_crypto else Decimal(1) / fiat_values.get(target_effective, Decimal(0))
    if source_usd == 0 or target_usd == 0:
        raise ValueError("Unsupported currency pair")
    latest = crypto["updated"] if source_crypto or target_crypto else fiat_updated
    sources = "CoinGecko + Frankfurter" if (source_crypto or target_crypto) and fiat_codes else "CoinGecko" if source_crypto or target_crypto else "Frankfurter"
    if (source_crypto or target_crypto) and fiat_codes and fiat_updated:
        latest = f"CoinGecko: {crypto['updated']}; Frankfurter: {fiat_updated}"
    status = "cached" if crypto.get("status") == "cached" or (fiat_codes and 'fx' in locals() and fx.get("status") == "cached") else "updated"
    with localcontext() as context:
        context.prec = 50
        rate = source_usd / target_usd
    return {"rate": rate, "source": sources, "updated":latest, "status":status}


async def rates_for(base: str) -> dict:
    base = base.upper()
    known_codes = {item["code"] for item in await currencies()}
    if base not in known_codes:
        raise ValueError(f"Unsupported currency: {base}")
    if base in CRYPTO_IDS:
        data = await _crypto_prices(list(CRYPTO_IDS.values()), ["usd"])
        fx = await _fiat_rates("USD")
        base_price = Decimal(str(data["data"][CRYPTO_IDS[base]]["usd"]))
        result: dict[str, str] = {"USD": str(base_price)}
        for code, coin_id in CRYPTO_IDS.items():
            if code == base:
                result[code] = "1"
            elif data["data"].get(coin_id, {}).get("usd") is not None:
                result[code] = str(base_price / Decimal(str(data["data"][coin_id]["usd"])))
        for code, per_usd in fx["rates"].items():
            result[code] = str(base_price * per_usd)
        return {"base_currency":base, "rates":result, "rate_source":"CoinGecko + Frankfurter", "last_updated":f"CoinGecko: {data['updated']}; Frankfurter: {fx['updated']}", "rate_status":"cached" if data['status'] == 'cached' or fx['status'] == 'cached' else 'updated'}
    fx = await _fiat_rates(DIGITAL.get(base, base))
    return {"base_currency":base, "rates":{k:str(v) for k,v in fx["rates"].items()}, "rate_source":fx["source"], "last_updated":fx["updated"], "rate_status":fx["status"]}
