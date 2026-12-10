/* Decide whether the homepage gets the 3D hero, and load it only when it does.
 *
 * Kept as a small plain script (like the other storefront helpers) so it can be tested with
 * node --test and a fake document. It never blocks the shop: the heavy scene is a separate
 * bundle, requested only after the hero is near the viewport, and the photo cards stay in the
 * markup as the fallback whenever 3D is off, unsupported or fails.
 *
 *   window.freshmartHero3dLoader = { decide, init }
 */
(function (global) {
  "use strict";

  var SCRIPT = "/static/js/hero3d.js";

  /** "off" keeps the photo hero, "static" renders one frame, "animate" runs the loop. */
  function decide(input) {
    if (!input || !input.webgl) return "off";
    if (input.saveData) return "off";
    // 2GB or less: the still hero is the kinder answer, and nothing is lost.
    if (input.lowMemory) return "off";
    // A narrow phone still gets the scene, but the scene itself drops quality there.
    if (input.reducedMotion) return "static";
    return "animate";
  }

  function webglAvailable(doc) {
    try {
      var canvas = doc.createElement("canvas");
      var ctx =
        canvas.getContext("webgl2") ||
        canvas.getContext("webgl") ||
        canvas.getContext("experimental-webgl");
      if (!ctx) return false;
      var lose = ctx.getExtension && ctx.getExtension("WEBGL_lose_context");
      if (lose) lose.loseContext();
      return true;
    } catch (err) {
      return false;
    }
  }

  function prefersReducedMotion(win) {
    try {
      return !!(win.matchMedia && win.matchMedia("(prefers-reduced-motion: reduce)").matches);
    } catch (err) {
      return false;
    }
  }

  function saveDataOn(win) {
    var nav = win.navigator || {};
    var conn = nav.connection || nav.mozConnection || nav.webkitConnection;
    return !!(conn && conn.saveData);
  }

  function qualityFor(win) {
    var nav = win.navigator || {};
    var cores = nav.hardwareConcurrency || 4;
    var memory = nav.deviceMemory || 4;
    var narrow = (win.innerWidth || 1024) < 720;
    return narrow || cores <= 4 || memory <= 3 ? "low" : "high";
  }

  function loadScene(win, doc, container, mode, quality, done) {
    var existing = doc.querySelector('script[data-hero3d="1"]');
    if (existing) {
      if (done) done();
      return;
    }
    var script = doc.createElement("script");
    script.src = SCRIPT;
    script.async = true;
    // Let the browser schedule the scene around product photos and the grid.
    if ("fetchPriority" in script) script.fetchPriority = "low";
    script.setAttribute("data-hero3d", "1");
    script.onload = function () {
      container.classList.remove("hero3d-pending");
      if (win.freshmartHero3d && win.freshmartHero3d.start) {
        win.freshmartHero3d.start({ container: container, mode: mode, quality: quality });
      }
      if (done) done();
    };
    script.onerror = function () {
      // No scene: leave the photo hero exactly as it was.
      container.classList.remove("hero3d-pending");
      if (done) done(false);
    };
    container.classList.add("hero3d-pending");
    doc.head.appendChild(script);
  }

  function init() {
    var win = global;
    var doc = win.document;
    var container = doc.getElementById("hero3d");
    if (!container || container.getAttribute("data-ready") === "1") return;
    container.setAttribute("data-ready", "1");

    var decision = decide({
      webgl: webglAvailable(doc),
      reducedMotion: prefersReducedMotion(win),
      saveData: saveDataOn(win),
      lowMemory: ((win.navigator || {}).deviceMemory || 8) <= 2,
      width: win.innerWidth || 1024,
    });
    if (decision === "off") {
      container.setAttribute("data-hero3d-state", "off");
      return;
    }

    var quality = qualityFor(win);
    container.setAttribute("data-hero3d-state", decision);

    var begin = function () {
      loadScene(win, doc, container, decision, quality, null);
    };

    // The hero is the first screen on this page, so if it is already in view we start as soon as
    // the browser is idle. IntersectionObserver is only needed when it is not (a short viewport,
    // a deep link further down), and a timer covers browsers or environments where the observer
    // never reports, so the scene cannot be silently skipped.
    var whenVisible = function () {
      var rect = container.getBoundingClientRect();
      var onScreen = rect.top < (win.innerHeight || 800) && rect.bottom > 0;
      if (onScreen || !win.IntersectionObserver) {
        begin();
        return;
      }
      var seen = new win.IntersectionObserver(function (entries) {
        var hit = entries.some(function (entry) {
          return entry.isIntersecting;
        });
        if (!hit) return;
        seen.disconnect();
        begin();
      });
      seen.observe(container);
      win.setTimeout(function () {
        seen.disconnect();
        begin();
      }, 2500);
    };

    // Start only once the page has finished loading, so the scene never competes with the
    // catalogue, the product photos or the customer's first tap. A timer covers a load event
    // that never arrives (a stuck image, an old browser).
    var armed = false;
    var arm = function () {
      if (armed) return;
      armed = true;
      if (win.requestIdleCallback) win.requestIdleCallback(whenVisible, { timeout: 900 });
      else win.setTimeout(whenVisible, 200);
    };
    var later = function (fn, ms) {
      return win.setTimeout ? win.setTimeout(fn, ms) : fn();
    };
    if (doc.readyState === "complete" || !win.addEventListener) later(arm, 350);
    else {
      win.addEventListener("load", function () {
        later(arm, 350);
      });
      later(arm, 2500);
    }

    // Honour a change of the system motion setting without a reload.
    if (win.matchMedia) {
      try {
        var mq = win.matchMedia("(prefers-reduced-motion: reduce)");
        var onChange = function (event) {
          if (win.freshmartHero3d && win.freshmartHero3d.setMode) {
            win.freshmartHero3d.setMode(event.matches ? "static" : "animate");
          }
        };
        if (mq.addEventListener) mq.addEventListener("change", onChange);
        else if (mq.addListener) mq.addListener(onChange);
      } catch (err) {
        /* older browsers simply keep the initial choice */
      }
    }
  }

  global.freshmartHero3dLoader = { decide: decide, init: init };

  if (global.document && global.document.readyState === "loading") {
    global.document.addEventListener("DOMContentLoaded", init, { once: true });
  } else if (global.document && global.document.getElementById) {
    init();
  }
})(typeof window !== "undefined" ? window : this);
