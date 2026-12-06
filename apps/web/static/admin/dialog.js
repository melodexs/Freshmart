/* A Freshmart-styled confirmation dialog for the admin app.
 *
 * Replaces window.confirm for actions that change an order. Kept standalone so it can be tested
 * with node --test against a small fake DOM, the same way the password toggle is tested.
 *
 *   freshmartDialog.confirm({
 *     title, orderRef, message, confirmLabel, cancelLabel, busyLabel,
 *     action: async () => { ... }   // runs on confirm; throwing keeps the dialog open
 *   }) -> Promise<boolean>
 */
(function (global) {
  "use strict";

  function el(doc, tag, className, text) {
    var node = doc.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function confirm(options) {
    var doc = (options && options.doc) || global.document;
    var opts = options || {};
    return new Promise(function (resolve) {
      var busy = false;
      var settled = false;

      var error = el(doc, "p", "fm-dialog-error", "");
      error.setAttribute("role", "alert");
      error.hidden = true;

      var cancelBtn = el(doc, "button", "btn fm-dialog-cancel", opts.cancelLabel || "Keep order");
      cancelBtn.type = "button";
      var confirmBtn = el(doc, "button", "btn primary fm-dialog-confirm", opts.confirmLabel || "Confirm");
      confirmBtn.type = "button";

      var body = el(doc, "div", "fm-dialog");
      body.setAttribute("role", "dialog");
      body.setAttribute("aria-modal", "true");
      var title = el(doc, "h2", "fm-dialog-title", opts.title || "Are you sure?");
      title.id = "fmDialogTitle";
      body.setAttribute("aria-labelledby", "fmDialogTitle");
      body.appendChild(title);
      if (opts.orderRef) {
        var ref = el(doc, "div", "fm-dialog-ref");
        ref.appendChild(el(doc, "span", "fm-dialog-ref-label", "Order"));
        ref.appendChild(el(doc, "strong", "fm-dialog-ref-value", opts.orderRef));
        body.appendChild(ref);
      }
      if (opts.message) body.appendChild(el(doc, "p", "fm-dialog-message", opts.message));
      body.appendChild(error);
      var actions = el(doc, "div", "fm-dialog-actions");
      actions.appendChild(cancelBtn);
      actions.appendChild(confirmBtn);
      body.appendChild(actions);

      var backdrop = el(doc, "div", "fm-dialog-backdrop");
      backdrop.appendChild(body);

      function close(result) {
        if (settled) return;
        settled = true;
        if (backdrop.parentNode) backdrop.parentNode.removeChild(backdrop);
        if (doc.removeEventListener) doc.removeEventListener("keydown", onKey);
        resolve(result);
      }

      function onKey(event) {
        if (event && event.key === "Escape") {
          event.preventDefault();
          close(false);
        }
      }

      cancelBtn.addEventListener("click", function (event) {
        if (event && event.preventDefault) event.preventDefault();
        close(false);
      });

      confirmBtn.addEventListener("click", function (event) {
        if (event && event.preventDefault) event.preventDefault();
        if (busy) return;
        if (typeof opts.action !== "function") {
          close(true);
          return;
        }
        busy = true;
        confirmBtn.disabled = true;
        cancelBtn.disabled = true;
        confirmBtn.textContent = opts.busyLabel || "Working…";
        error.hidden = true;
        Promise.resolve()
          .then(opts.action)
          .then(function () {
            close(true);
          })
          .catch(function (err) {
            busy = false;
            confirmBtn.disabled = false;
            cancelBtn.disabled = false;
            confirmBtn.textContent = opts.confirmLabel || "Confirm";
            error.textContent = (err && err.message) || "That did not work. Please try again.";
            error.hidden = false;
          });
      });

      // A click on the backdrop itself closes; a click inside the dialog does not.
      backdrop.addEventListener("click", function (event) {
        if (event && event.target === backdrop) close(false);
      });
      if (doc.addEventListener) doc.addEventListener("keydown", onKey);
      if (doc.body) doc.body.appendChild(backdrop);
      if (cancelBtn.focus) cancelBtn.focus();
    });
  }

  global.freshmartDialog = { confirm: confirm };
})(typeof window !== "undefined" ? window : globalThis);
