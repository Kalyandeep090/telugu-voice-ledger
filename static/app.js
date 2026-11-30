let currentState = { customer_ledger: [] };
let lastRawText = "";
let lastSpokenAnswer = "";

const micBtn = document.getElementById("micBtn");
const micLabel = document.getElementById("micLabel");
const statusText = document.getElementById("statusText");
const textInput = document.getElementById("textInput");
const confirmCard = document.getElementById("confirmCard");
const queryCard = document.getElementById("queryCard");

function speakText(msg) {
  if (!("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const utter = new SpeechSynthesisUtterance(msg);
  utter.lang = "en-IN";
  utter.rate = 0.98;
  window.speechSynthesis.speak(utter);
}

function formatTypeBadge(type) {
  const map = {
    sale: '<span class="tag sale">Sale</span>',
    credit_sale: '<span class="tag credit">Credit</span>',
    repayment: '<span class="tag repay">Repaid</span>',
    expense: '<span class="tag expense">Expense</span>',
  };
  return map[type] || type;
}

function renderState(state) {
  currentState = state;
  document.getElementById("engineBadge").textContent = state.ai_mode;
  document.getElementById("kpiSales").textContent = `₹${state.summary.total_sales}`;
  document.getElementById("kpiCredit").textContent = `₹${state.summary.outstanding_credit}`;
  document.getElementById("kpiExpense").textContent = `₹${state.summary.expenses}`;

  const txBody = document.getElementById("txBody");
  txBody.innerHTML = state.transactions
    .map(
      (tx) => `
      <tr>
        <td>${formatTypeBadge(tx.tx_type)}</td>
        <td><strong>${tx.customer}</strong></td>
        <td>${tx.item}</td>
        <td><strong>₹${tx.amount}</strong></td>
      </tr>`
    )
    .join("");

  renderCustomerTable("");
}

function renderCustomerTable(filter) {
  const custBody = document.getElementById("custBody");
  const list = (currentState.customer_ledger || []).filter((c) =>
    c.customer.toLowerCase().includes(filter.toLowerCase())
  );
  custBody.innerHTML = list
    .map(
      (c) => `
      <tr>
        <td><strong>${c.customer}</strong></td>
        <td class="${c.balance > 0 ? "due-red" : "clear-green"}">
          ${c.balance > 0 ? `₹${c.balance} due` : "₹0 (Settled)"}
        </td>
      </tr>`
    )
    .join("");
}

async function loadInitialState() {
  const res = await fetch("/api/state");
  const data = await res.json();
  renderState(data);
}

async function processUtterance(phrase) {
  const cleaned = phrase.trim();
  if (!cleaned) return;
  lastRawText = cleaned;
  textInput.value = cleaned;
  statusText.textContent = `Heard: "${cleaned}"`;

  const res = await fetch("/api/parse", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: cleaned }),
  });
  const parsed = await res.json();

  if (parsed.intent === "query") {
    confirmCard.classList.add("hidden");
    queryCard.classList.remove("hidden");
    lastSpokenAnswer = parsed.answer;
    document.getElementById("queryAnswerText").textContent = parsed.answer;
    speakText(parsed.answer);
    return;
  }

  if (parsed.intent === "transaction") {
    queryCard.classList.add("hidden");
    confirmCard.classList.remove("hidden");
    document.getElementById("heardPreview").textContent = `Interpreted from: "${cleaned}"`;
    document.getElementById("editType").value = parsed.tx_type;
    document.getElementById("editCustomer").value = parsed.customer;
    document.getElementById("editItem").value = parsed.item;
    document.getElementById("editAmount").value = parsed.amount || "";

    const warn = document.getElementById("missingWarning");
    if (parsed.missing_fields && parsed.missing_fields.length > 0) {
      warn.textContent = `Please fill missing ${parsed.missing_fields.join(" and ")} before saving.`;
      warn.classList.remove("hidden");
    } else {
      warn.classList.add("hidden");
    }
    speakText(`Should I save ${parsed.tx_type.replace("_", " ")} of rupees ${parsed.amount} for ${parsed.customer}?`);
  }
}

// Browser Web Speech API Setup
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
if (SpeechRecognition) {
  const recognition = new SpeechRecognition();
  recognition.continuous = false;
  recognition.interimResults = false;

  micBtn.addEventListener("click", () => {
    recognition.lang = document.getElementById("langSelect").value;
    micBtn.classList.add("listening");
    micLabel.textContent = "Listening... Speak now";
    statusText.textContent = "Namaskaram! What transaction would you like to record?";
    recognition.start();
  });

  recognition.onresult = (event) => {
    const transcript = event.results[0][0].transcript;
    processUtterance(transcript);
  };

  recognition.onerror = () => {
    statusText.textContent = "Could not hear clearly. Please move closer to the mic or type below.";
  };

  recognition.onend = () => {
    micBtn.classList.remove("listening");
    micLabel.textContent = "Tap & Speak Transaction";
  };
} else {
  micBtn.addEventListener("click", () => {
    statusText.textContent = "Browser speech mic unavailable here — use the text box or quick chips below!";
    textInput.focus();
  });
}

document.getElementById("parseBtn").addEventListener("click", () => processUtterance(textInput.value));
textInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") processUtterance(textInput.value);
});

document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => processUtterance(chip.dataset.phrase));
});

document.getElementById("speakAnswerBtn").addEventListener("click", () => speakText(lastSpokenAnswer));

document.getElementById("saveTxBtn").addEventListener("click", async () => {
  const payload = {
    tx_type: document.getElementById("editType").value,
    customer: document.getElementById("editCustomer").value,
    item: document.getElementById("editItem").value,
    amount: parseFloat(document.getElementById("editAmount").value || "0"),
    raw_text: lastRawText,
  };

  const res = await fetch("/api/transactions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) {
    alert(data.error || "Please check all fields.");
    return;
  }
  confirmCard.classList.add("hidden");
  statusText.textContent = "✓ Transaction saved successfully!";
  speakText("Transaction saved successfully.");
  renderState(data.state);
});

document.getElementById("cancelTxBtn").addEventListener("click", () => {
  confirmCard.classList.add("hidden");
  statusText.textContent = "Cancelled. Tap the microphone to speak again.";
});

document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.add("hidden"));
    btn.classList.add("active");
    document.getElementById(btn.dataset.tab).classList.remove("hidden");
  });
});

document.getElementById("custSearch").addEventListener("input", (e) => renderCustomerTable(e.target.value));

document.getElementById("resetBtn").addEventListener("click", async () => {
  const res = await fetch("/api/reset", { method: "POST" });
  renderState(await res.json());
  statusText.textContent = "Demo data reset to defaults.";
});

loadInitialState();