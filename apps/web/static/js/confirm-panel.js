/* Order confirmation panel: two separate cards, so the bank account number and the order
 * reference can never be mistaken for each other.
 *
 * Kept as a small standalone script (like password-toggle.js) so it can be tested with plain
 * node --test, without pulling a DOM library into the build.
 *
 * Contract with main.ts:
 *   window.freshmartConfirmPanel.render(data, { copy }) -> { payment, reference }
 *   data = { orderId, amountText, payMethod: "before"|"arrival", bank, payment }
 */
(function (global) {
  "use strict";

  function node(doc, tag, className, text) {
    var el = doc.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined && text !== null) el.textContent = String(text);
    return el;
  }

  function row(doc, label, value, extraClass) {
    var line = node(doc, "div", "confirm-row");
    line.appendChild(node(doc, "dt", "confirm-label", label));
    line.appendChild(node(doc, "dd", "confirm-value" + (extraClass ? " " + extraClass : ""), value));
    return line;
  }

  /** What the panel should say, as plain data. No DOM, so it is easy to test and to reason about. */
  function build(data) {
    var isBefore = data.payMethod === "before";
    var account = null;
    if (isBefore) {
      if (data.payment) {
        account = {
          bank: data.payment.bank || data.payment.bankName || "",
          name: data.payment.accountName || "",
          number: data.payment.accountNumber || "",
        };
      } else if (data.bank) {
        account = {
          bank: data.bank.bank || "",
          name: data.bank.accountName || "",
          number: data.bank.accountNumber || "",
        };
      }
    }
    var showPayment = Boolean(account && account.number);
    var note;
    if (!isBefore) {
      note = "You will pay the rider when your order arrives.";
    } else if (data.payment) {
      note =
        "Transfer " +
        data.amountText +
        " to the one-time account in Payment Details, using your Order Reference as the reference. We confirm it automatically.";
    } else {
      var bankName = (account && account.bank) || "shop";
      note =
        "Transfer " +
        data.amountText +
        " to the " +
        bankName +
        " account in Payment Details. Enter your Order Reference as the transfer narration. We start packing as soon as we confirm the money.";
    }
    return {
      lead: "Order " + data.orderId + " for " + data.amountText + " was placed.",
      showPayment: showPayment,
      payment: account,
      reference: data.orderId,
      note: note,
    };
  }

  function copyButton(doc, id, label, value, deps) {
    var button = doc.getElementById(id);
    if (!button) return null;
    var idle = label;
    button.textContent = idle;
    button.onclick = function (event) {
      if (event && event.preventDefault) event.preventDefault();
      var copy = (deps && deps.copy) || function () { return Promise.resolve(false); };
      Promise.resolve(copy(value)).then(function (ok) {
        button.textContent = ok ? "Copied \u2713" : "Press Ctrl+C to copy";
        if (ok) {
          global.setTimeout(function () {
            button.textContent = idle;
          }, 1600);
        }
      });
    };
    return button;
  }

  function render(data, deps) {
    var doc = (deps && deps.doc) || global.document;
    var content = build(data);
    var lead = doc.getElementById("confirmText");
    if (lead) lead.textContent = content.lead;

    var payCard = doc.getElementById("payCard");
    var payRows = doc.getElementById("payRows");
    var note = doc.getElementById("confirmNote");
    if (payCard) payCard.hidden = !content.showPayment;
    if (payRows && content.showPayment) {
      payRows.replaceChildren(
        row(doc, "Bank", content.payment.bank),
        row(doc, "Account name", content.payment.name),
        row(doc, "Account number", content.payment.number, "confirm-account"),
      );
    }
    if (note) note.textContent = content.note;

    var refValue = doc.getElementById("refValue");
    if (refValue) refValue.textContent = content.reference;

    if (content.showPayment) {
      copyButton(doc, "copyAccount", "Copy account number", content.payment.number, deps);
    }
    copyButton(doc, "copyRef", "Copy order reference", content.reference, deps);
    return content;
  }

  global.freshmartConfirmPanel = { build: build, render: render };
})(typeof window !== "undefined" ? window : globalThis);
