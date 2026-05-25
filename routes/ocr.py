import os
import re
from flask import Blueprint, render_template, request
from werkzeug.utils import secure_filename

ocr_bp = Blueprint("ocr", __name__, url_prefix="/ocr")

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "bmp", "tiff"}

# ---------------------------------------------------------------------------
# Currency knowledge base
# "fragments" = short partial words that OCR commonly extracts from notes
# "keywords"  = full phrases (weighted higher)
# "patterns"  = serial number regexes
# ---------------------------------------------------------------------------
CURRENCY_DB = [
    {
        "code": "INR", "name": "Indian Rupee", "country": "India", "symbol": "₹",
        "keywords": [
            "reserve bank of india", "भारतीय रिज़र्व बैंक", "satyameva jayate",
            "सत्यमेव जयते", "government of india", "भारत सरकार",
            "mahatma gandhi", "ashoka pillar", "i promise to pay the bearer",
            "ten rupees", "twenty rupees", "fifty rupees", "hundred rupees",
            "five hundred", "two thousand",
        ],
        "fragments": [
            "rupee", "rupees", "bharat", "भारत", "gandhi", "ashoka",
            "reserve bank", "india", "governor", "रिज़र्व", "inr",
            "500", "2000", "200", "100", "50", "20", "10",
        ],
        "patterns": [r"\b[0-9][A-Z]{2}\s?\d{6}\b", r"\b\d{6}[A-Z]\b"],
    },
    {
        "code": "USD", "name": "US Dollar", "country": "United States", "symbol": "$",
        "keywords": [
            "federal reserve note", "united states of america",
            "in god we trust", "this note is legal tender",
            "all debts public and private", "secretary of the treasury",
            "one dollar", "five dollars", "ten dollars", "twenty dollars",
            "fifty dollars", "one hundred dollars",
        ],
        "fragments": [
            "federal reserve", "united states", "legal tender", "treasury",
            "washington", "lincoln", "hamilton", "jackson", "grant", "franklin",
            "dollar", "dollars", "usd", "usa",
        ],
        "patterns": [r"\b[A-L]\d{8}[A-Z]\b"],
    },
    {
        "code": "EUR", "name": "Euro", "country": "European Union", "symbol": "€",
        "keywords": [
            "european central bank", "banque centrale europeenne",
            "europäische zentralbank", "banca centrale europea",
        ],
        "fragments": [
            "euro", "euros", "ecb", "ezb", "bce", "european", "europa",
        ],
        "patterns": [r"\b[A-Z]\d{11}\b"],
    },
    {
        "code": "GBP", "name": "British Pound", "country": "United Kingdom", "symbol": "£",
        "keywords": [
            "bank of england", "i promise to pay the bearer on demand",
            "five pounds", "ten pounds", "twenty pounds", "fifty pounds",
        ],
        "fragments": [
            "pound", "pounds", "sterling", "england", "chief cashier",
            "elizabeth", "charles", "newton", "darwin", "gbp",
        ],
        "patterns": [r"\b[A-Z]{2}\d{2}\s?\d{4}\b"],
    },
    {
        "code": "JPY", "name": "Japanese Yen", "country": "Japan", "symbol": "¥",
        "keywords": ["nippon ginko", "日本銀行", "bank of japan"],
        "fragments": ["nihon", "日本", "yen", "jpy", "fukuzawa", "noguchi"],
        "patterns": [r"\b[A-Z]{2}\d{8}[A-Z]\b"],
    },
    {
        "code": "CNY", "name": "Chinese Yuan", "country": "China", "symbol": "¥",
        "keywords": ["zhongguo renmin yinhang", "中国人民银行", "people's bank of china"],
        "fragments": ["renminbi", "yuan", "rmb", "mao", "毛泽东", "中国"],
        "patterns": [],
    },
    {
        "code": "AUD", "name": "Australian Dollar", "country": "Australia", "symbol": "A$",
        "keywords": ["reserve bank of australia"],
        "fragments": [
            "australia", "australian", "paterson", "lawson", "melba",
            "monash", "dollar", "dollars", "aud",
        ],
        "patterns": [r"\b[A-Z]{2}\d{8}\b"],
    },
    {
        "code": "CAD", "name": "Canadian Dollar", "country": "Canada", "symbol": "CA$",
        "keywords": ["bank of canada", "banque du canada"],
        "fragments": ["canada", "canadian", "laurier", "macdonald", "dollar", "cad"],
        "patterns": [],
    },
    {
        "code": "CHF", "name": "Swiss Franc", "country": "Switzerland", "symbol": "CHF",
        "keywords": ["swiss national bank", "schweizerische nationalbank", "banque nationale suisse"],
        "fragments": ["franc", "franken", "franchi", "chf", "switzerland", "helvetia", "swiss"],
        "patterns": [],
    },
    {
        "code": "SGD", "name": "Singapore Dollar", "country": "Singapore", "symbol": "S$",
        "keywords": ["monetary authority of singapore"],
        "fragments": ["singapore", "sgd", "mas", "dollar"],
        "patterns": [],
    },
    {
        "code": "AED", "name": "UAE Dirham", "country": "United Arab Emirates", "symbol": "د.إ",
        "keywords": ["central bank of the uae", "united arab emirates"],
        "fragments": ["dirham", "درهم", "uae", "emirates", "aed"],
        "patterns": [],
    },
    {
        "code": "SAR", "name": "Saudi Riyal", "country": "Saudi Arabia", "symbol": "﷼",
        "keywords": ["saudi arabian monetary authority", "kingdom of saudi arabia"],
        "fragments": ["riyal", "ريال", "saudi", "sama", "sar"],
        "patterns": [],
    },
    {
        "code": "PKR", "name": "Pakistani Rupee", "country": "Pakistan", "symbol": "₨",
        "keywords": ["state bank of pakistan", "quaid-e-azam"],
        "fragments": ["pakistan", "jinnah", "rupee", "rupees", "pkr", "روپيہ"],
        "patterns": [],
    },
    {
        "code": "BDT", "name": "Bangladeshi Taka", "country": "Bangladesh", "symbol": "৳",
        "keywords": ["bangladesh bank", "বাংলাদেশ ব্যাংক"],
        "fragments": ["taka", "টাকা", "bangladesh", "mujibur", "bdt"],
        "patterns": [],
    },
    {
        "code": "NPR", "name": "Nepalese Rupee", "country": "Nepal", "symbol": "रू",
        "keywords": ["nepal rastra bank", "नेपाल राष्ट्र बैंक"],
        "fragments": ["nepal", "नेपाल", "everest", "pashupatinath", "npr"],
        "patterns": [],
    },
    {
        "code": "LKR", "name": "Sri Lankan Rupee", "country": "Sri Lanka", "symbol": "Rs",
        "keywords": ["central bank of sri lanka"],
        "fragments": ["sri lanka", "ceylon", "rupee", "rupees", "lkr", "රුපියල්"],
        "patterns": [],
    },
    {
        "code": "MYR", "name": "Malaysian Ringgit", "country": "Malaysia", "symbol": "RM",
        "keywords": ["bank negara malaysia"],
        "fragments": ["malaysia", "ringgit", "myr", "rm"],
        "patterns": [],
    },
    {
        "code": "THB", "name": "Thai Baht", "country": "Thailand", "symbol": "฿",
        "keywords": ["bank of thailand", "ธนาคารแห่งประเทศไทย"],
        "fragments": ["thailand", "baht", "บาท", "thb", "vajiralongkorn", "bhumibol"],
        "patterns": [],
    },
    {
        "code": "IDR", "name": "Indonesian Rupiah", "country": "Indonesia", "symbol": "Rp",
        "keywords": ["bank indonesia", "republik indonesia"],
        "fragments": ["indonesia", "rupiah", "idr", "soekarno", "hatta"],
        "patterns": [],
    },
    {
        "code": "PHP", "name": "Philippine Peso", "country": "Philippines", "symbol": "₱",
        "keywords": ["bangko sentral ng pilipinas", "republika ng pilipinas"],
        "fragments": ["philippines", "piso", "peso", "php", "pilipinas"],
        "patterns": [],
    },
    {
        "code": "KRW", "name": "South Korean Won", "country": "South Korea", "symbol": "₩",
        "keywords": ["bank of korea", "한국은행"],
        "fragments": ["korea", "won", "원", "krw", "sejong"],
        "patterns": [],
    },
    {
        "code": "ZAR", "name": "South African Rand", "country": "South Africa", "symbol": "R",
        "keywords": ["south african reserve bank", "suid-afrikaanse reserwebank"],
        "fragments": ["south africa", "rand", "mandela", "zar"],
        "patterns": [],
    },
    {
        "code": "BRL", "name": "Brazilian Real", "country": "Brazil", "symbol": "R$",
        "keywords": ["banco central do brasil", "república federativa do brasil"],
        "fragments": ["brazil", "brasil", "real", "reais", "brl"],
        "patterns": [],
    },
    {
        "code": "MXN", "name": "Mexican Peso", "country": "Mexico", "symbol": "MX$",
        "keywords": ["banco de mexico", "estados unidos mexicanos"],
        "fragments": ["mexico", "pesos", "mxn"],
        "patterns": [],
    },
    {
        "code": "RUB", "name": "Russian Ruble", "country": "Russia", "symbol": "₽",
        "keywords": ["банк россии", "центральный банк", "российская федерация"],
        "fragments": ["russia", "ruble", "рублей", "rub"],
        "patterns": [],
    },
    {
        "code": "TRY", "name": "Turkish Lira", "country": "Turkey", "symbol": "₺",
        "keywords": ["türkiye cumhuriyet merkez bankası", "türk lirası"],
        "fragments": ["turkey", "türkiye", "lira", "atatürk", "try"],
        "patterns": [],
    },
    {
        "code": "EGP", "name": "Egyptian Pound", "country": "Egypt", "symbol": "E£",
        "keywords": ["central bank of egypt", "البنك المركزي المصري"],
        "fragments": ["egypt", "pound", "جنيه", "مصر", "egp"],
        "patterns": [],
    },
    {
        "code": "NGN", "name": "Nigerian Naira", "country": "Nigeria", "symbol": "₦",
        "keywords": ["central bank of nigeria", "federal republic of nigeria"],
        "fragments": ["nigeria", "naira", "kobo", "ngn"],
        "patterns": [],
    },
    {
        "code": "KES", "name": "Kenyan Shilling", "country": "Kenya", "symbol": "KSh",
        "keywords": ["central bank of kenya", "benki kuu ya kenya"],
        "fragments": ["kenya", "shilling", "shilingi", "kenyatta", "kes"],
        "patterns": [],
    },
]


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def preprocess_image(image_path):
    """Return multiple preprocessed PIL image variants for better OCR coverage."""
    from PIL import Image, ImageFilter, ImageEnhance, ImageOps

    variants = []
    img = Image.open(image_path).convert("RGB")

    # Scale up small images so Tesseract has more pixels to work with
    w, h = img.size
    scale = max(1, 2000 // max(w, h))
    resized = img.resize((w * scale, h * scale), Image.LANCZOS)
    gray = resized.convert("L")

    variants.append(("original",   gray))
    variants.append(("contrast",   ImageEnhance.Contrast(gray).enhance(2.5)))
    variants.append(("sharpened",  gray.filter(ImageFilter.SHARPEN).filter(ImageFilter.SHARPEN)))
    variants.append(("equalized",  ImageOps.equalize(gray)))
    variants.append(("binary",     gray.point(lambda x: 255 if x > 128 else 0, "1").convert("L")))
    variants.append(("inverted",   ImageOps.invert(gray.point(lambda x: 255 if x > 128 else 0, "1").convert("L"))))

    # Extra: strong denoise pass (helps blurry camera shots)
    denoised = gray.filter(ImageFilter.MedianFilter(size=3))
    variants.append(("denoised",   ImageEnhance.Contrast(denoised).enhance(2.0)))

    return variants


def run_tesseract_multi(image_path):
    """Run Tesseract across all preprocessing variants and configs. Return combined text."""
    import pytesseract

    variants = preprocess_image(image_path)

    configs = [
        "--psm 3",                                          # auto
        "--psm 6",                                          # uniform block
        "--psm 11",                                         # sparse text
        "--psm 4",                                          # single column
        "--psm 6 --oem 1",                                  # LSTM only
        r"--psm 11 -l eng+hin+ara+chi_sim+jpn+kor+tha",    # multilingual sparse
        r"--psm 6 -l eng+hin+ara+chi_sim+jpn+kor+tha",     # multilingual block
    ]

    parts = []
    for _, img in variants:
        for cfg in configs:
            try:
                text = pytesseract.image_to_string(img, config=cfg)
                if text.strip():
                    parts.append(text)
            except Exception:
                continue

    return "\n".join(parts)


def normalize(text):
    """Lowercase + collapse whitespace + keep unicode scripts."""
    text = text.lower()
    text = re.sub(r"[^a-z0-9\u0900-\u097f\u0600-\u06ff\u4e00-\u9fff\u0E00-\u0E7F\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def score_currencies(raw_text):
    """
    Multi-pass scoring:
      1. Full-phrase keywords  → weight = word count × 3  (strong signal)
      2. Fragment / partial    → weight = 1               (weak signal)
      3. Serial patterns       → +5 each                  (very strong)
    Returns sorted list of result dicts.
    """
    norm = normalize(raw_text)

    results = []
    for cur in CURRENCY_DB:
        score = 0
        matched = []

        # Pass 1 — full keywords (high weight)
        for kw in cur.get("keywords", []):
            kw_n = kw.lower()
            if kw_n in norm:
                w = max(3, len(kw_n.split()) * 3)
                score += w
                matched.append(kw)

        # Pass 2 — fragments (low weight, but catches partial OCR reads)
        for frag in cur.get("fragments", []):
            frag_n = frag.lower()
            if frag_n in norm:
                score += 1
                matched.append(frag)

        # Pass 3 — serial number patterns (very strong signal)
        for pat in cur.get("patterns", []):
            if re.search(pat, raw_text):
                score += 5
                matched.append(f"[serial: {pat}]")

        if score > 0:
            results.append({"currency": cur, "score": score, "matched": matched})

    results.sort(key=lambda x: x["score"], reverse=True)
    return results


def detect_currency(image_path):
    """Full detection pipeline. Returns result dict."""
    raw_text = run_tesseract_multi(image_path)

    if not raw_text.strip():
        return {
            "success": False,
            "error": "No text could be read from the image. "
                     "Try a clearer, well-lit photo with the banknote text visible.",
            "raw_text": "",
        }

    scored = score_currencies(raw_text)

    if not scored:
        # Last resort: show the raw OCR so user knows what was read
        snippet = raw_text.strip()[:200].replace("\n", " ")
        return {
            "success": False,
            "error": (
                f"Text was found but no currency matched. "
                f"OCR read: \"{snippet}\" — "
                f"Try a clearer image with more of the banknote visible."
            ),
            "raw_text": raw_text,
        }

    top = scored[0]
    confidence = "High" if top["score"] >= 10 else "Medium" if top["score"] >= 3 else "Low"

    runner_up = None
    if len(scored) > 1:
        second = scored[1]
        if second["score"] >= max(2, top["score"] * 0.35):
            runner_up = {
                "name":    second["currency"]["name"],
                "country": second["currency"]["country"],
                "code":    second["currency"]["code"],
                "symbol":  second["currency"]["symbol"],
            }

    return {
        "success":          True,
        "code":             top["currency"]["code"],
        "name":             top["currency"]["name"],
        "country":          top["currency"]["country"],
        "symbol":           top["currency"]["symbol"],
        "confidence":       confidence,
        "matched_keywords": top["matched"][:10],
        "runner_up":        runner_up,
        "raw_text":         raw_text,
    }


@ocr_bp.route("/", methods=["GET", "POST"])
def detect():
    result = None
    error = None

    if request.method == "POST":
        if "banknote" not in request.files or request.files["banknote"].filename == "":
            error = "Please select or capture an image first."
        else:
            file = request.files["banknote"]
            if not allowed_file(file.filename):
                error = "Unsupported file type. Use JPG, PNG, WEBP, BMP, or TIFF."
            else:
                import tempfile
                suffix = "." + secure_filename(file.filename).rsplit(".", 1)[-1]
                with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                    file.save(tmp.name)
                    tmp_path = tmp.name
                try:
                    result = detect_currency(tmp_path)
                    if not result["success"]:
                        error = result["error"]
                        result = None
                except ImportError:
                    error = (
                        "pytesseract is not installed. "
                        "Run: pip install pytesseract pillow"
                    )
                except Exception as e:
                    error = f"Detection error: {str(e)}"
                finally:
                    try:
                        os.unlink(tmp_path)
                    except Exception:
                        pass

    return render_template("ocr/detect.html", result=result, error=error)