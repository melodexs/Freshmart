/* Show/hide control for every password field.
 *
 * Plain script, no build step, so the customer pages and the admin page share one implementation.
 * It adds a real <button type="button"> next to each password input, keeps the field masked by
 * default, and never submits or interferes with the form around it.
 *
 * Exposed as window.freshmartPasswordToggle for tests and for pages that add fields later.
 */
(function (global) {
  "use strict";

  var EYE =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" ' +
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">' +
    '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z"/>' +
    '<circle cx="12" cy="12" r="3"/></svg>';
  var EYE_OFF =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" ' +
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">' +
    '<path d="M3 3l18 18"/>' +
    '<path d="M10.6 5.2A10.9 10.9 0 0 1 12 5c6.5 0 10 7 10 7a18 18 0 0 1-3 4"/>' +
    '<path d="M6.3 6.3A18 18 0 0 0 2 12s3.5 7 10 7a10.6 10.6 0 0 0 4.2-.9"/>' +
    '<path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/></svg>';

  function toggle(input, button) {
    var showing = input.type === "password";
    input.type = showing ? "text" : "password";
    button.setAttribute("aria-pressed", showing ? "true" : "false");
    button.setAttribute("aria-label", showing ? "Hide password" : "Show password");
    button.innerHTML = showing ? EYE_OFF : EYE;
    return input.type;
  }

  function createToggle(input, doc) {
    var wrap = doc.createElement("span");
    wrap.className = "fm-pw-wrap";
    var button = doc.createElement("button");
    button.type = "button";
    button.className = "fm-pw-toggle";
    button.setAttribute("aria-label", "Show password");
    button.setAttribute("aria-pressed", "false");
    button.innerHTML = EYE;
    button.addEventListener("click", function (event) {
      if (event && event.preventDefault) event.preventDefault();
      if (event && event.stopPropagation) event.stopPropagation();
      toggle(input, button);
    });
    input.parentNode.insertBefore(wrap, input);
    wrap.appendChild(input);
    wrap.appendChild(button);
    input.setAttribute("data-pw-toggle", "on");
    return button;
  }

  function init(root) {
    var doc = global.document;
    var scope = root || doc;
    if (!scope || !scope.querySelectorAll) return 0;
    var inputs = scope.querySelectorAll('input[type="password"]');
    var added = 0;
    for (var i = 0; i < inputs.length; i++) {
      var input = inputs[i];
      if (input.getAttribute("data-pw-toggle") === "on") continue;
      if (!input.parentNode) continue;
      createToggle(input, doc);
      added += 1;
    }
    return added;
  }

  function watch() {
    if (!global.document) return;
    init(global.document);
    // The sign-in and sign-up forms arrive by HTMX, so re-scan after every swap.
    if (global.document.body && global.document.body.addEventListener) {
      global.document.body.addEventListener("htmx:afterSwap", function (event) {
        var target = event && event.detail && event.detail.target;
        init(target || global.document);
      });
    }
    // The admin page builds some forms after load; a cheap observer covers that too.
    if (global.MutationObserver && global.document.body) {
      try {
        new global.MutationObserver(function () {
          init(global.document);
        }).observe(global.document.body, { childList: true, subtree: true });
      } catch (err) {
        /* an observer is a convenience, never a requirement */
      }
    }
  }

  global.freshmartPasswordToggle = { init: init, toggle: toggle, createToggle: createToggle };

  if (global.document) {
    if (global.document.readyState === "loading") {
      global.document.addEventListener("DOMContentLoaded", watch);
    } else {
      watch();
    }
  }
})(typeof window !== "undefined" ? window : this);
