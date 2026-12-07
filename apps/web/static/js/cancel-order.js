/* A Freshmart-styled confirmation for cancelling a customer order.
 *
 * Replaces HTMX's `hx-confirm` on the Cancel order button, which called the browser's own
 * confirm(): a system popup that could not explain the refund rule, could not be styled, and
 * blocked the page. The dialog markup is static (partials/modals.html) and follows the same
 * .modal-overlay conventions as the other customer dialogs, so Escape and a backdrop click close
 * it without cancelling anything.
 *
 *   window.freshmartCancelDialog.wire(document) -> { open, close, isOpen, state }
 *
 * Nothing is sent until the customer presses "Confirm cancellation", and a second press while a
 * request is in flight is ignored, so one order can only be cancelled once from this dialog.
 */
(function (global) {
  "use strict";

  var OVERLAY = "cancelOrderOverlay";
  var BUSY_LABEL = "Cancelling…";

  function byId(doc, id) {
    return doc.getElementById ? doc.getElementById(id) : null;
  }

  /** POST to the existing endpoint and put the server-rendered result back in the list. */
  function submit(doc, orderId) {
    var url = "/ui/orders/" + encodeURIComponent(orderId) + "/cancel";
    return fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "HX-Request": "true" },
    }).then(function (response) {
      if (response.status === 401) {
        throw new Error("Please sign in again to manage your orders.");
      }
      if (!response.ok) {
        throw new Error("The store could not cancel that order just now. Please try again.");
      }
      return response.text().then(function (html) {
        var list = byId(doc, "ordersList");
        if (list) list.innerHTML = html;
      });
    });
  }

  function wire(doc, options) {
    var opts = options || {};
    var overlay = byId(doc, OVERLAY);
    if (!overlay) return null;

    var ref = byId(doc, "cancelOrderRef");
    var total = byId(doc, "cancelOrderTotal");
    var why = byId(doc, "cancelOrderWhy");
    var refund = byId(doc, "cancelOrderRefund");
    var error = byId(doc, "cancelOrderError");
    var keepBtn = byId(doc, "cancelOrderKeep");
    var confirmBtn = byId(doc, "cancelOrderConfirm");
    var closeBtn = byId(doc, "cancelOrderClose");

    var state = { orderId: "", busy: false, opener: null };

    function setError(message) {
      if (!error) return;
      error.textContent = message || "";
      error.hidden = !message;
    }

    function restore() {
      state.busy = false;
      if (confirmBtn) {
        confirmBtn.disabled = false;
        confirmBtn.textContent = "Confirm cancellation";
      }
      if (keepBtn) keepBtn.disabled = false;
    }

    function isOpen() {
      return !!(overlay.classList && overlay.classList.contains("show"));
    }

    function close() {
      if (!isOpen()) return;
      overlay.classList.remove("show");
      restore();
      setError("");
      var opener = state.opener;
      state.opener = null;
      state.orderId = "";
      if (opener && opener.focus) opener.focus();
    }

    function open(button) {
      var data = (button && button.dataset) || {};
      state.orderId = data.orderId || "";
      state.opener = button || null;
      if (ref) ref.textContent = state.orderId;
      if (total) total.textContent = data.orderTotal || "";
      if (refund) refund.hidden = !data.orderRefund;
      if (why) {
        why.textContent =
          "Cancelling puts the items back on the shelf and cannot be undone. " +
          "You can order again at any time.";
      }
      setError("");
      restore();
      overlay.classList.add("show");
      // Start on the safe choice, so Enter never cancels an order by accident.
      if (keepBtn && keepBtn.focus) keepBtn.focus();
    }

    function confirmCancel() {
      if (state.busy || !state.orderId) return;
      state.busy = true;
      setError("");
      if (confirmBtn) {
        confirmBtn.disabled = true;
        confirmBtn.textContent = BUSY_LABEL;
      }
      if (keepBtn) keepBtn.disabled = true;
      var send = typeof opts.submit === "function" ? opts.submit : submit.bind(null, doc);
      Promise.resolve()
        .then(function () {
          return send(state.orderId);
        })
        .then(function () {
          close();
        })
        .catch(function (err) {
          restore();
          setError((err && err.message) || "That did not work. Please try again.");
        });
    }

    if (keepBtn) keepBtn.addEventListener("click", close);
    if (closeBtn) closeBtn.addEventListener("click", close);
    if (confirmBtn) confirmBtn.addEventListener("click", confirmCancel);

    // The backdrop closes; a click inside the dialog does not.
    overlay.addEventListener("click", function (event) {
      if (event && event.target === overlay) close();
    });

    // Escape closes only this dialog. Capture phase with stopPropagation, so the page's own
    // Escape handler cannot also close the order list underneath.
    doc.addEventListener(
      "keydown",
      function (event) {
        if (!event || event.key !== "Escape" || !isOpen()) return;
        if (event.preventDefault) event.preventDefault();
        if (event.stopPropagation) event.stopPropagation();
        close();
      },
      true
    );

    // The Cancel order buttons are re-rendered by HTMX, so listen once on the document.
    doc.addEventListener("click", function (event) {
      var target = event && event.target;
      var button = target && target.closest ? target.closest("[data-fm-cancel]") : null;
      if (!button) return;
      if (event.preventDefault) event.preventDefault();
      open(button);
    });

    return { open: open, close: close, confirm: confirmCancel, isOpen: isOpen, state: state };
  }

  global.freshmartCancelDialog = { wire: wire, submit: submit };

  // In a browser, wire the dialog as soon as this deferred script runs.
  if (typeof global.document !== "undefined" && global.document.getElementById) {
    var api = wire(global.document);
    if (api) global.freshmartCancelDialog.api = api;
  }
})(typeof window !== "undefined" ? window : globalThis);
