"""Natural-language currency intent parser for CryptoPeg."""

import re

ALIASES = {
    "INR": ["inr", "rupee", "rupees", "indian rupee", "indian rupees",
            "indian currency", "india currency", "india", "indian", "bharat", "rupaya", "rupaye", "rs"],
    "USD": ["usd", "us dollar", "american dollar", "american currency",
            "america currency", "united states currency", "dollar", "dollars", "bucks", "usa", "america"],
    "EUR": ["eur", "euro", "euros", "europe currency", "european currency"],
    "GBP": ["gbp", "pound", "pounds", "british pound", "british currency",
            "uk currency", "britain", "united kingdom"],
    "JPY": ["jpy", "yen", "japanese yen", "japan currency", "japanese currency", "japan"],
    "AED": ["aed", "dirham", "dirhams", "uae currency", "dubai currency", "dubai", "uae"],
    "CAD": ["cad", "canadian dollar", "canada currency", "canada"],
    "AUD": ["aud", "australian dollar", "australia currency", "australia"],
    "CHF": ["chf", "swiss franc", "switzerland currency", "switzerland"],
    "SGD": ["sgd", "singapore dollar", "singapore currency", "singapore"],
    "CNY": ["cny", "yuan", "chinese yuan", "china currency", "china"],
    "NZD": ["nzd", "new zealand dollar", "new zealand currency"],
    "BTC": ["btc", "bitcoin", "bitcoins"],
    "ETH": ["eth", "ethereum", "ether"],
    "USDT": ["usdt", "tether"],
    "USDC": ["usdc", "usd coin"],
    "BNB": ["bnb", "binance coin"],
    "SOL": ["sol", "solana"],
    "XRP": ["xrp", "ripple"],
    "EINR": ["einr", "e rupee", "e-rupee", "digital rupee", "digital indian rupee"],
}
def _extract_amount(text: str):
    match = re.search(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(?!\w)", text)

    if not match:
        return None

    try:
        from decimal import Decimal, InvalidOperation

        amount = Decimal(match.group(0).replace(",", ""))

        if amount <= 0 or not amount.is_finite():
            return None

        return amount

    except InvalidOperation:
        return None
def _clean(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"\b(convert|conversion|exchange|please|show|me|value|of|the|currency)\b", " ", text)
    text = re.sub(r"\b\d+(?:[.,]\d+)?\b", " ", text)
    return re.sub(r"\s+", " ", text).strip(" ?!.,;:")


def _resolve(segment: str, supported: set[str]):
    segment = _clean(segment)
    matches = []

    for code, aliases in ALIASES.items():
        if code not in supported:
            continue
        for alias in aliases:
            pattern = r"(?<!\w)" + re.escape(alias) + r"(?!\w)"
            if re.search(pattern, segment):
                matches.append((len(alias), code, alias))

    if not matches:
        return None, None

    longest = max(item[0] for item in matches)
    best = {(code, alias) for size, code, alias in matches if size == longest}
    codes = {code for code, _ in best}

    if len(codes) != 1:
        return None, "More than one currency found. Please specify one currency."

    return next(iter(codes)), None


async def identify_currencies(text: str, currency_list: list[dict]) -> dict:
    if not text or len(text) > 200:
        return {
            "success": False,
            "message": "Please enter a currency conversion request."
        }

    amount = _extract_amount(text)
    supported = {item["code"].upper() for item in currency_list}
    cleaned = _clean(text)

    separators = [
        r"\s+to\s+", r"\s+into\s+", r"\s+se\s+",
        r"\s+ko\s+", r"\s+in\s+", r"\s+mein\s+"
    ]

    parts = None
    for separator in separators:
        split = re.split(separator, cleaned, maxsplit=1)
        if len(split) == 2:
            parts = split
            break

    if not parts:
        return {
            "success": False,
            "message": "Please specify both currencies, for example: Indian Rupee to Bitcoin."
        }

    source, source_error = _resolve(parts[0], supported)
    target, target_error = _resolve(parts[1], supported)

    if source_error or target_error:
        return {
            "success": False,
            "message": source_error or target_error
        }

    if not source:
        return {
            "success": False,
            "message": "I couldn't identify the source currency. Please try another name."
        }

    if not target:
        return {
            "success": False,
            "message": "I couldn't identify the target currency. Please try another name."
        }

    if source == target:
        return {
            "success": False,
            "message": "Both currencies are the same. Please choose two different currencies."
        }

    return {
        "success": True,
        "from_currency": source,
        "to_currency": target,
        "amount": amount,
        "message": f"Selected {source} to {target}."
    }
