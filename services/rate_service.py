"""
Live Exchange Rate Service
──────────────────────────
Uses the completely-free open.er-api.com endpoint (no key needed).
If an API key is supplied in .env (EXCHANGE_RATE_API_KEY), it upgrades
to the exchangerate-api.com v6 endpoint which gives 1 500 req/month.

All ~170 world currencies are fetched and upserted into the database.
"""
import os
import requests
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

# ── Currency metadata: name, symbol, flag ────────────────────────────────────
CURRENCY_META = {
    "AED": ("UAE Dirham",              "د.إ", "🇦🇪"),
    "AFN": ("Afghan Afghani",          "؋",   "🇦🇫"),
    "ALL": ("Albanian Lek",            "L",   "🇦🇱"),
    "AMD": ("Armenian Dram",           "֏",   "🇦🇲"),
    "ANG": ("Netherlands Antillean Guilder", "ƒ", "🇳🇱"),
    "AOA": ("Angolan Kwanza",          "Kz",  "🇦🇴"),
    "ARS": ("Argentine Peso",          "$",   "🇦🇷"),
    "AUD": ("Australian Dollar",       "A$",  "🇦🇺"),
    "AWG": ("Aruban Florin",           "ƒ",   "🇦🇼"),
    "AZN": ("Azerbaijani Manat",       "₼",   "🇦🇿"),
    "BAM": ("Bosnia-Herzegovina Mark", "KM",  "🇧🇦"),
    "BBD": ("Barbadian Dollar",        "$",   "🇧🇧"),
    "BDT": ("Bangladeshi Taka",        "৳",   "🇧🇩"),
    "BGN": ("Bulgarian Lev",           "лв",  "🇧🇬"),
    "BHD": ("Bahraini Dinar",          ".د.ب","🇧🇭"),
    "BIF": ("Burundian Franc",         "Fr",  "🇧🇮"),
    "BMD": ("Bermudian Dollar",        "$",   "🇧🇲"),
    "BND": ("Brunei Dollar",           "$",   "🇧🇳"),
    "BOB": ("Bolivian Boliviano",      "Bs.", "🇧🇴"),
    "BRL": ("Brazilian Real",          "R$",  "🇧🇷"),
    "BSD": ("Bahamian Dollar",         "$",   "🇧🇸"),
    "BTN": ("Bhutanese Ngultrum",      "Nu",  "🇧🇹"),
    "BWP": ("Botswana Pula",           "P",   "🇧🇼"),
    "BYN": ("Belarusian Ruble",        "Br",  "🇧🇾"),
    "BZD": ("Belize Dollar",           "$",   "🇧🇿"),
    "CAD": ("Canadian Dollar",         "C$",  "🇨🇦"),
    "CDF": ("Congolese Franc",         "Fr",  "🇨🇩"),
    "CHF": ("Swiss Franc",             "Fr",  "🇨🇭"),
    "CLP": ("Chilean Peso",            "$",   "🇨🇱"),
    "CNY": ("Chinese Yuan",            "¥",   "🇨🇳"),
    "COP": ("Colombian Peso",          "$",   "🇨🇴"),
    "CRC": ("Costa Rican Colón",       "₡",   "🇨🇷"),
    "CUP": ("Cuban Peso",              "$",   "🇨🇺"),
    "CVE": ("Cape Verdean Escudo",     "$",   "🇨🇻"),
    "CZK": ("Czech Koruna",            "Kč",  "🇨🇿"),
    "DJF": ("Djiboutian Franc",        "Fr",  "🇩🇯"),
    "DKK": ("Danish Krone",            "kr",  "🇩🇰"),
    "DOP": ("Dominican Peso",          "$",   "🇩🇴"),
    "DZD": ("Algerian Dinar",          "د.ج", "🇩🇿"),
    "EGP": ("Egyptian Pound",          "£",   "🇪🇬"),
    "ERN": ("Eritrean Nakfa",          "Nfk", "🇪🇷"),
    "ETB": ("Ethiopian Birr",          "Br",  "🇪🇹"),
    "EUR": ("Euro",                    "€",   "🇪🇺"),
    "FJD": ("Fijian Dollar",           "$",   "🇫🇯"),
    "FKP": ("Falkland Islands Pound",  "£",   "🇫🇰"),
    "GBP": ("British Pound",           "£",   "🇬🇧"),
    "GEL": ("Georgian Lari",           "₾",   "🇬🇪"),
    "GHS": ("Ghanaian Cedi",           "₵",   "🇬🇭"),
    "GIP": ("Gibraltar Pound",         "£",   "🇬🇮"),
    "GMD": ("Gambian Dalasi",          "D",   "🇬🇲"),
    "GNF": ("Guinean Franc",           "Fr",  "🇬🇳"),
    "GTQ": ("Guatemalan Quetzal",      "Q",   "🇬🇹"),
    "GYD": ("Guyanese Dollar",         "$",   "🇬🇾"),
    "HKD": ("Hong Kong Dollar",        "HK$", "🇭🇰"),
    "HNL": ("Honduran Lempira",        "L",   "🇭🇳"),
    "HRK": ("Croatian Kuna",           "kn",  "🇭🇷"),
    "HTG": ("Haitian Gourde",          "G",   "🇭🇹"),
    "HUF": ("Hungarian Forint",        "Ft",  "🇭🇺"),
    "IDR": ("Indonesian Rupiah",       "Rp",  "🇮🇩"),
    "ILS": ("Israeli Shekel",          "₪",   "🇮🇱"),
    "INR": ("Indian Rupee",            "₹",   "🇮🇳"),
    "IQD": ("Iraqi Dinar",             "ع.د", "🇮🇶"),
    "IRR": ("Iranian Rial",            "﷼",   "🇮🇷"),
    "ISK": ("Icelandic Króna",         "kr",  "🇮🇸"),
    "JMD": ("Jamaican Dollar",         "$",   "🇯🇲"),
    "JOD": ("Jordanian Dinar",         "د.ا", "🇯🇴"),
    "JPY": ("Japanese Yen",            "¥",   "🇯🇵"),
    "KES": ("Kenyan Shilling",         "Ksh", "🇰🇪"),
    "KGS": ("Kyrgyzstani Som",         "с",   "🇰🇬"),
    "KHR": ("Cambodian Riel",          "៛",   "🇰🇭"),
    "KMF": ("Comorian Franc",          "Fr",  "🇰🇲"),
    "KPW": ("North Korean Won",        "₩",   "🇰🇵"),
    "KRW": ("South Korean Won",        "₩",   "🇰🇷"),
    "KWD": ("Kuwaiti Dinar",           "د.ك", "🇰🇼"),
    "KYD": ("Cayman Islands Dollar",   "$",   "🇰🇾"),
    "KZT": ("Kazakhstani Tenge",       "₸",   "🇰🇿"),
    "LAK": ("Lao Kip",                 "₭",   "🇱🇦"),
    "LBP": ("Lebanese Pound",          "£",   "🇱🇧"),
    "LKR": ("Sri Lankan Rupee",        "₨",   "🇱🇰"),
    "LRD": ("Liberian Dollar",         "$",   "🇱🇷"),
    "LSL": ("Lesotho Loti",            "L",   "🇱🇸"),
    "LYD": ("Libyan Dinar",            "ل.د", "🇱🇾"),
    "MAD": ("Moroccan Dirham",         "MAD", "🇲🇦"),
    "MDL": ("Moldovan Leu",            "L",   "🇲🇩"),
    "MGA": ("Malagasy Ariary",         "Ar",  "🇲🇬"),
    "MKD": ("Macedonian Denar",        "ден", "🇲🇰"),
    "MMK": ("Myanmar Kyat",            "K",   "🇲🇲"),
    "MNT": ("Mongolian Tögrög",        "₮",   "🇲🇳"),
    "MOP": ("Macanese Pataca",         "P",   "🇲🇴"),
    "MRU": ("Mauritanian Ouguiya",     "UM",  "🇲🇷"),
    "MUR": ("Mauritian Rupee",         "₨",   "🇲🇺"),
    "MVR": ("Maldivian Rufiyaa",       "Rf",  "🇲🇻"),
    "MWK": ("Malawian Kwacha",         "MK",  "🇲🇼"),
    "MXN": ("Mexican Peso",            "$",   "🇲🇽"),
    "MYR": ("Malaysian Ringgit",       "RM",  "🇲🇾"),
    "MZN": ("Mozambican Metical",      "MT",  "🇲🇿"),
    "NAD": ("Namibian Dollar",         "$",   "🇳🇦"),
    "NGN": ("Nigerian Naira",          "₦",   "🇳🇬"),
    "NIO": ("Nicaraguan Córdoba",      "C$",  "🇳🇮"),
    "NOK": ("Norwegian Krone",         "kr",  "🇳🇴"),
    "NPR": ("Nepalese Rupee",          "₨",   "🇳🇵"),
    "NZD": ("New Zealand Dollar",      "$",   "🇳🇿"),
    "OMR": ("Omani Rial",              "﷼",   "🇴🇲"),
    "PAB": ("Panamanian Balboa",       "B/.", "🇵🇦"),
    "PEN": ("Peruvian Sol",            "S/.", "🇵🇪"),
    "PGK": ("Papua New Guinean Kina",  "K",   "🇵🇬"),
    "PHP": ("Philippine Peso",         "₱",   "🇵🇭"),
    "PKR": ("Pakistani Rupee",         "₨",   "🇵🇰"),
    "PLN": ("Polish Złoty",            "zł",  "🇵🇱"),
    "PYG": ("Paraguayan Guaraní",      "₲",   "🇵🇾"),
    "QAR": ("Qatari Riyal",            "﷼",   "🇶🇦"),
    "RON": ("Romanian Leu",            "lei", "🇷🇴"),
    "RSD": ("Serbian Dinar",           "din", "🇷🇸"),
    "RUB": ("Russian Ruble",           "₽",   "🇷🇺"),
    "RWF": ("Rwandan Franc",           "Fr",  "🇷🇼"),
    "SAR": ("Saudi Riyal",             "﷼",   "🇸🇦"),
    "SBD": ("Solomon Islands Dollar",  "$",   "🇸🇧"),
    "SCR": ("Seychellois Rupee",       "₨",   "🇸🇨"),
    "SDG": ("Sudanese Pound",          "£",   "🇸🇩"),
    "SEK": ("Swedish Krona",           "kr",  "🇸🇪"),
    "SGD": ("Singapore Dollar",        "S$",  "🇸🇬"),
    "SHP": ("Saint Helena Pound",      "£",   "🇸🇭"),
    "SLL": ("Sierra Leonean Leone",    "Le",  "🇸🇱"),
    "SOS": ("Somali Shilling",         "Sh",  "🇸🇴"),
    "SRD": ("Surinamese Dollar",       "$",   "🇸🇷"),
    "STN": ("São Tomé Dobra",          "Db",  "🇸🇹"),
    "SYP": ("Syrian Pound",            "£",   "🇸🇾"),
    "SZL": ("Swazi Lilangeni",         "L",   "🇸🇿"),
    "THB": ("Thai Baht",               "฿",   "🇹🇭"),
    "TJS": ("Tajikistani Somoni",      "SM",  "🇹🇯"),
    "TMT": ("Turkmenistani Manat",     "T",   "🇹🇲"),
    "TND": ("Tunisian Dinar",          "د.ت", "🇹🇳"),
    "TOP": ("Tongan Paʻanga",          "T$",  "🇹🇴"),
    "TRY": ("Turkish Lira",            "₺",   "🇹🇷"),
    "TTD": ("Trinidad & Tobago Dollar","$",   "🇹🇹"),
    "TVD": ("Tuvaluan Dollar",         "$",   "🇹🇻"),
    "TWD": ("New Taiwan Dollar",       "NT$", "🇹🇼"),
    "TZS": ("Tanzanian Shilling",      "Sh",  "🇹🇿"),
    "UAH": ("Ukrainian Hryvnia",       "₴",   "🇺🇦"),
    "UGX": ("Ugandan Shilling",        "Sh",  "🇺🇬"),
    "USD": ("US Dollar",               "$",   "🇺🇸"),
    "UYU": ("Uruguayan Peso",          "$",   "🇺🇾"),
    "UZS": ("Uzbekistani Som",         "лв",  "🇺🇿"),
    "VES": ("Venezuelan Bolívar",      "Bs.F","🇻🇪"),
    "VND": ("Vietnamese Đồng",         "₫",   "🇻🇳"),
    "VUV": ("Vanuatu Vatu",            "Vt",  "🇻🇺"),
    "WST": ("Samoan Tālā",             "T",   "🇼🇸"),
    "XAF": ("Central African CFA",     "Fr",  "🇨🇲"),
    "XCD": ("East Caribbean Dollar",   "$",   "🇦🇬"),
    "XOF": ("West African CFA",        "Fr",  "🇸🇳"),
    "XPF": ("CFP Franc",               "Fr",  "🇵🇫"),
    "YER": ("Yemeni Rial",             "﷼",   "🇾🇪"),
    "ZAR": ("South African Rand",      "R",   "🇿🇦"),
    "ZMW": ("Zambian Kwacha",          "ZK",  "🇿🇲"),
    "ZWL": ("Zimbabwean Dollar",       "$",   "🇿🇼"),
}


def _fetch_rates_free() -> dict | None:
    """
    Fetches live rates from open.er-api.com — completely free, no key needed.
    Returns {currency_code: rate_to_usd, ...} or None on failure.
    """
    try:
        url = "https://open.er-api.com/v6/latest/USD"
        r = requests.get(url, timeout=10)
        data = r.json()
        if data.get("result") == "success":
            logger.info("Fetched %d rates from open.er-api.com", len(data["rates"]))
            return data["rates"]
    except Exception as e:
        logger.warning("open.er-api.com failed: %s", e)
    return None


def _fetch_rates_with_key(api_key: str) -> dict | None:
    """
    Fetches live rates from exchangerate-api.com v6 (requires free API key).
    """
    try:
        url = f"https://v6.exchangerate-api.com/v6/{api_key}/latest/USD"
        r = requests.get(url, timeout=10)
        data = r.json()
        if data.get("result") == "success":
            logger.info("Fetched %d rates from exchangerate-api.com", len(data["conversion_rates"]))
            return data["conversion_rates"]
    except Exception as e:
        logger.warning("exchangerate-api.com failed: %s", e)
    return None


def fetch_live_rates() -> dict | None:
    """
    Main entry point: tries keyed API first (if key present), falls back to free.
    Returns {currency_code: float(rate_to_usd)} or None.
    """
    api_key = os.getenv("EXCHANGE_RATE_API_KEY", "").strip()
    rates = None
    if api_key:
        rates = _fetch_rates_with_key(api_key)
    if rates is None:
        rates = _fetch_rates_free()
    return rates


def sync_rates_to_db(app) -> tuple[int, int]:
    """
    Fetch live rates and upsert into the database.
    Returns (created_count, updated_count).
    """
    from extensions import db
    from models.currency import Currency, ExchangeRateHistory

    rates = fetch_live_rates()
    if not rates:
        logger.error("Could not fetch live rates from any source.")
        return 0, 0

    created = updated = 0
    with app.app_context():
        for code, rate in rates.items():
            meta = CURRENCY_META.get(code)
            name    = meta[0] if meta else code
            symbol  = meta[1] if meta else code
            flag    = meta[2] if meta else "💱"

            existing = Currency.query.filter_by(code=code).first()
            if existing:
                if abs(existing.rate_to_usd - rate) > 1e-8:
                    existing.rate_to_usd = rate
                    existing.updated_at  = datetime.utcnow()
                    existing.source      = "live_api"
                    db.session.add(ExchangeRateHistory(
                        currency_code=code, rate_to_usd=rate, changed_by="live_api"))
                    updated += 1
            else:
                c = Currency(
                    code=code, name=name, symbol=symbol,
                    flag_emoji=flag, rate_to_usd=rate,
                    is_active=True, source="live_api",
                )
                db.session.add(c)
                db.session.add(ExchangeRateHistory(
                    currency_code=code, rate_to_usd=rate, changed_by="system_init"))
                created += 1

        db.session.commit()
        logger.info("Rate sync done — created=%d updated=%d", created, updated)
    return created, updated
