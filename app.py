import os
import sqlite3
from datetime import datetime
from flask import Flask, jsonify, render_template, request
from parser import parse_utterance

app = Flask(__name__)
DB_PATH = os.environ.get("DB_PATH", "ledger.db")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

@app.route("/api/reset", methods=["POST"])
def api_reset():
    conn = get_db()
    conn.execute("DROP TABLE IF EXISTS transactions")
    conn.commit()
    conn.close()
    init_db()
    return jsonify(compute_dashboard())

def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tx_type TEXT NOT NULL,
            customer TEXT NOT NULL,
            item TEXT NOT NULL,
            amount REAL NOT NULL,
            raw_text TEXT,
            created_at TEXT NOT NULL
        )
        """
    )
    # Seed initial realistic Hyderabad kirana data if empty
    cur.execute("SELECT COUNT(*) FROM transactions")
    if cur.fetchone()[0] == 0:
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        samples = [
            ("sale", "Walk-in Customer", "5 Kg Rice", 250.0, "Sold 5 kg rice for 250 rupees", now),
            ("credit_sale", "Ravi", "Groceries", 500.0, "Ravi ki 500 rupayala saman credit lo ichanu", now),
            ("repayment", "Ravi", "Credit Repayment", 200.0, "Ravi paid 200 rupees today", now),
            ("credit_sale", "Lakshmi", "2L Cooking Oil & Dal", 380.0, "Lakshmi ki 380 credit lo ichanu", now),
            ("expense", "Shop Expense", "Transport", 120.0, "Paid 120 rupees for transport", now),
        ]
        cur.executemany(
            "INSERT INTO transactions (tx_type, customer, item, amount, raw_text, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            samples,
        )
    conn.commit()
    conn.close()


def compute_dashboard():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM transactions ORDER BY id DESC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()

    total_sales = sum(r["amount"] for r in rows if r["tx_type"] in ("sale", "credit_sale"))
    cash_sales = sum(r["amount"] for r in rows if r["tx_type"] == "sale")
    expenses = sum(r["amount"] for r in rows if r["tx_type"] == "expense")

    # Calculate per-customer outstanding credit balance
    balances = {}
    for r in rows:
        if r["tx_type"] == "credit_sale":
            balances[r["customer"]] = balances.get(r["customer"], 0.0) + r["amount"]
        elif r["tx_type"] == "repayment":
            balances[r["customer"]] = balances.get(r["customer"], 0.0) - r["amount"]

    customer_ledger = [
        {"customer": cust, "balance": round(bal, 2)}
        for cust, bal in sorted(balances.items())
    ]
    outstanding_credit = sum(max(0.0, c["balance"]) for c in customer_ledger)

    return {
        "summary": {
            "total_sales": round(total_sales, 2),
            "cash_sales": round(cash_sales, 2),
            "expenses": round(expenses, 2),
            "outstanding_credit": round(outstanding_credit, 2),
        },
        "transactions": rows[:25],
        "customer_ledger": customer_ledger,
        "ai_mode": "LLM-Enhanced" if os.environ.get("GEMINI_API_KEY") or os.environ.get("OPENAI_API_KEY") else "Offline Tanglish NLP Engine (Zero-Key Ready)",
    }


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/state", methods=["GET"])
def api_state():
    return jsonify(compute_dashboard())


@app.route("/api/parse", methods=["POST"])
def api_parse():
    data = request.get_json(force=True)
    utterance = data.get("text", "")
    parsed = parse_utterance(utterance)

    if parsed.get("intent") == "query":
        state = compute_dashboard()
        qtype = parsed.get("query_type")
        if qtype == "customer_balance":
            target = parsed.get("customer", "").lower()
            matched = [
                c for c in state["customer_ledger"] if target in c["customer"].lower()
            ]
            if matched:
                cust = matched[0]["customer"]
                bal = matched[0]["balance"]
                answer = (
                    f"{cust} owes you ₹{bal:.0f}."
                    if bal > 0
                    else f"{cust} has cleared all dues (₹0 balance)."
                )
            else:
                answer = f"No credit record found for {parsed.get('customer')}."
        elif qtype == "today_expenses":
            answer = f"Your total expenses today are ₹{state['summary']['expenses']:.0f}."
        elif qtype == "total_credit":
            answer = f"Total pending customer credit is ₹{state['summary']['outstanding_credit']:.0f}."
        else:
            answer = f"Your total sales today are ₹{state['summary']['total_sales']:.0f}."

        parsed["answer"] = answer

    return jsonify(parsed)


@app.route("/api/transactions", methods=["POST"])
def api_add_transaction():
    data = request.get_json(force=True)
    tx_type = data.get("tx_type", "sale")
    customer = (data.get("customer") or "Walk-in Customer").strip()
    item = (data.get("item") or "General Items").strip()
    amount = float(data.get("amount", 0))
    raw_text = data.get("raw_text", "")

    if amount <= 0:
        return jsonify({"error": "Amount must be greater than zero."}), 400
    if tx_type in ("credit_sale", "repayment") and (not customer or customer == "Walk-in Customer"):
        return jsonify({"error": "Customer name is required for credit or repayment."}), 400

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO transactions (tx_type, customer, item, amount, raw_text, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (tx_type, customer, item, amount, raw_text, now),
    )
    conn.commit()
    conn.close()

    return jsonify({"status": "saved", "message": "Transaction saved successfully.", "state": compute_dashboard()})


init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 3000))
    app.run(host="0.0.0.0", port=port, debug=False)