import re


def normalize_text(text: str) -> str:
    text = text.strip()
    replacements = {
        r"\brupayalu\b": "rupees",
        r"\brupayala\b": "rupees",
        r"\brs\.?\b": "rupees",
        r"₹": "rupees ",
        r"\bokka\b": "1",
        r"\brendu\b": "2",
        r"\bmoodu\b": "3",
        r"\bnaalugu\b": "4",
        r"\baidu\b": "5",
        r"\bpadi\b": "10",
        r"\bvanda\b": "100",
        r"\bveyyi\b": "1000",
        # Telugu Unicode keywords -> normalized English tokens
        r"రూపాయలు|రూపాయల|రూ": " rupees ",
        r"క్రెడిట్|అప్పు|బాకీ": " credit ",
        r"ఖర్చు": " expense ",
        r"ఇచ్చాడు|ఇచ్చింది|చెల్లించారు": " paid ",
        r"అమ్మాను|అమ్మకం": " sold ",
        r"ఎంత|బ్యాలెన్స్": " how much ",
        r"సరుకులు|సామాను": " groceries ",
        r"బియ్యం": " rice ",
    }
    lowered = text.lower()
    for pattern, repl in replacements.items():
        lowered = re.sub(pattern, repl, lowered)
    return re.sub(r"\s+", " ", lowered).strip()


def extract_amount(text: str):
    # Match numbers near currency words first, else largest standalone number
    currency_match = re.search(
        r"(?:rupees|amount|for|worth)?\s*(\d+(?:\.\d+)?)\s*(?:rupees|rs|only)?",
        text,
    )
    numbers = [float(n) for n in re.findall(r"\b\d+(?:\.\d+)?\b", text)]
    if not numbers:
        return None
    # Filter out small unit quantities like "5 kg" if a larger price exists
    qty_match = re.search(r"\b(\d+(?:\.\d+)?)\s*(?:kg|kgs|liter|liters|packet|packets|pcs)\b", text)
    if qty_match and len(numbers) > 1:
        qty_val = float(qty_match.group(1))
        remaining = [n for n in numbers if n != qty_val]
        if remaining:
            return max(remaining)
    if currency_match and len(numbers) == 1:
        return float(currency_match.group(1))
    return max(numbers)


def extract_customer(raw_text: str, lowered: str):
    # Pattern 1: "Ravi ki ..." or "Ravi gariki ..."
    ignored_nouns = {
        "today", "eeroju", "shop", "nenu", "naaku", "delivery", "transport",
        "petrol", "rent", "electricity", "water", "stock", "groceries", "saman"
    }
    m1 = re.search(r"\b([a-zA-Z]{2,20})\s+(?:ki|gariki|ku)\b", raw_text, re.IGNORECASE)
    if m1 and m1.group(1).lower() not in ignored_nouns:
        return m1.group(1).capitalize()
    # Pattern 2: "Ravi paid ..." / "Ravi 200 ichadu" / "How much does Ravi owe"
    m2 = re.search(
        r"\b([a-zA-Z]{2,20})\s+(?:paid|gave|ichadu|ichindi|owes?|entha|purchased|bought|took)\b",
        raw_text,
        re.IGNORECASE,
    )
    if m2 and m2.group(1).lower() not in {"i", "today", "eeroju", "he", "she", "customer", "does"}:
        return m2.group(1).capitalize()

    # Pattern 3: "from Ravi" / "to Ravi" / "does Ravi owe"
    m3 = re.search(r"\b(?:from|to|does)\s+([a-zA-Z]{2,20})\b", raw_text, re.IGNORECASE)
    if m3 and m3.group(1).lower() not in {"me", "the", "shop", "credit", "cash", "i"}:
        return m3.group(1).capitalize()

    return ""


def extract_item(lowered: str) -> str:
    common_items = [
        "rice", "biyyam", "sugar", "panchadara", "oil", "nune", "dal", "pappu",
        "milk", "paalu", "tea", "coffee", "soap", "atta", "flour", "salt",
        "groceries", "saman", "vegetables", "eggs", "bread", "biscuits", "transport",
        "delivery", "electricity", "rent", "water", "stock"
    ]
    qty_item = re.search(
        r"(\d+(?:\.\d+)?\s*(?:kg|kgs|l|liter|liters|pack|packets)?\s*(?:" + "|".join(common_items) + r"))",
        lowered,
    )
    if qty_item:
        return qty_item.group(1).strip().title()

    for item in common_items:
        if re.search(rf"\b{item}\b", lowered):
            return "Groceries" if item == "saman" else item.capitalize()

    return "General Items"


def parse_utterance(raw_text: str) -> dict:
    """
    Parses a spoken or typed Telugu/Tanglish/English kirana utterance into either:
    - intent: 'query' (sales summary or customer balance lookup)
    - intent: 'transaction' (sale, credit_sale, repayment, expense)
    """
    if not raw_text or not raw_text.strip():
        return {"intent": "error", "message": "Empty input. Please speak or type a transaction."}

    lowered = normalize_text(raw_text)
    customer = extract_customer(raw_text, lowered)

    # 1. Check if the user is asking a question (Query Intent)
    is_question = (
        "?" in raw_text
        or any(
            kw in lowered
            for kw in [
                "how much", "entha", "total", "balance", "owe", "ivvali",
                "summary", "report", "ledger", "check"
            ]
        )
    )

    if is_question:
        if customer:
            return {
                "intent": "query",
                "query_type": "customer_balance",
                "customer": customer,
                "raw_text": raw_text,
            }
        if any(kw in lowered for kw in ["expense", "kharchu", "spent"]):
            return {"intent": "query", "query_type": "today_expenses", "raw_text": raw_text}
        if any(kw in lowered for kw in ["credit", "udhaar", "pending", "bakayi"]):
            return {"intent": "query", "query_type": "total_credit", "raw_text": raw_text}
        return {"intent": "query", "query_type": "today_sales", "raw_text": raw_text}

    # 2. Otherwise parse as a Transaction Intent
    amount = extract_amount(lowered)
    item = extract_item(lowered)

    # Classify transaction type
    if any(kw in lowered for kw in ["credit", "udhaar", "udhar", "later", "bakayi", "appu"]):
        tx_type = "credit_sale"
    elif any(kw in lowered for kw in ["paid", "repaid", "returned", "ichadu", "ichindi", "jama", "received from"]):
        tx_type = "repayment"
    elif any(kw in lowered for kw in ["expense", "kharchu", "spent", "transport", "bill", "rent", "petrol"]):
        tx_type = "expense"
    else:
        tx_type = "sale"

    # Guardrails for missing mandatory fields
    missing = []
    if amount is None or amount <= 0:
        missing.append("amount")
    if tx_type in ("credit_sale", "repayment") and not customer:
        missing.append("customer name")

    return {
        "intent": "transaction",
        "tx_type": tx_type,
        "customer": customer if customer else ("Walk-in Customer" if tx_type == "sale" else "Shop Expense" if tx_type == "expense" else ""),
        "item": item,
        "amount": amount if amount else 0,
        "missing_fields": missing,
        "raw_text": raw_text,
    }