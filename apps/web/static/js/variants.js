/* Drink packaging selector.
 *
 * A product whose options name a packaging (Bottle, Plastic, Can) gets chips above the size
 * picker. Choosing a packaging narrows the sizes to that packaging, shows that packaging's own
 * photo (its slot on the chip) and keeps
 * the price and the size label in step. The photo only changes when that variant has its own
 * approved picture: a variant without one keeps the product photo rather than pretending.
 *
 * No framework, no reload: the existing cart code watches the <select> for changes, so the
 * chosen option (and therefore the cart line) follows automatically.
 */
(function () {
  "use strict";

  function mediaImage(media) {
    if (!media) return null;
    var img = media.querySelector("img");
    if (img) return img;
    var thumb = media.querySelector(".thumb") || media;
    img = document.createElement("img");
    img.className = "art photo";
    img.alt = "";
    img.setAttribute("width", "220");
    img.setAttribute("height", "220");
    img.setAttribute("decoding", "async");
    thumb.replaceChildren(img);
    return img;
  }

  function optionsOf(select) {
    return select ? Array.prototype.slice.call(select.options) : [];
  }

  /* The photo for a packaging: its own slot first, then a size's own photo, then the product. */
  function packPhoto(group, pack) {
    if (!group || !pack) return "";
    var chips = group.querySelectorAll("[data-pack]");
    for (var i = 0; i < chips.length; i++) {
      if (chips[i].getAttribute("data-pack") === pack) {
        return chips[i].getAttribute("data-pack-image") || "";
      }
    }
    return "";
  }

  function selectedPack(select, group) {
    if (select) {
      var chosen = select.options[select.selectedIndex];
      var fromOption = chosen && chosen.getAttribute("data-pack");
      if (fromOption) return fromOption;
    }
    if (group) {
      var on = group.querySelector('[data-pack][aria-checked="true"]');
      if (on) return on.getAttribute("data-pack");
    }
    return "";
  }

  function paint(select, media, group, pack) {
    if (!select) return;
    var option = select.options[select.selectedIndex];
    if (!option) return;
    // The packaging just chosen wins, so its photo appears the moment the chip is clicked.
    var image = packPhoto(group, pack || selectedPack(select, group)) || option.getAttribute("data-image") || "";
    var base = media ? media.getAttribute("data-base-photo") || "" : "";
    var src = image || base;
    if (media && src) {
      var img = mediaImage(media);
      if (img && img.getAttribute("src") !== src) img.setAttribute("src", src);
    }
    var unit = document.getElementById("pdpUnit");
    if (unit && !unit.hidden) unit.textContent = option.textContent;
    var price = option.getAttribute("data-price");
    var priceEl = document.querySelector(".pdp-price-row .price");
    if (priceEl && price) priceEl.textContent = "\u20a6" + Number(price).toLocaleString("en-NG");
  }

  function onSale(chip) {
    return !chip || chip.getAttribute("data-available") !== "false";
  }

  function applyPack(group, select, media, pack) {
    var chips = group.querySelectorAll("[data-pack]");
    for (var k = 0; k < chips.length; k++) {
      if (chips[k].getAttribute("data-pack") === pack && !onSale(chips[k])) return; // coming soon
    }
    for (var i = 0; i < chips.length; i++) {
      var chip = chips[i];
      var on = chip.getAttribute("data-pack") === pack;
      chip.setAttribute("aria-checked", on ? "true" : "false");
      chip.classList.toggle("on", on);
    }
    if (!select) {
      paint(select, media, group);
      return;
    }
    var first = -1;
    var opts = optionsOf(select);
    for (var j = 0; j < opts.length; j++) {
      var matches = (opts[j].getAttribute("data-pack") || "") === pack;
      opts[j].hidden = !matches;
      opts[j].disabled = !matches;
      if (matches && first < 0) first = j;
    }
    if (first >= 0) {
      select.selectedIndex = first;
      if (typeof select.dispatchEvent === "function" && typeof Event === "function") {
        select.dispatchEvent(new Event("change", { bubbles: true }));
      }
    }
    paint(select, media, group, pack);
  }

  function initVariants(root) {
    var scope = root || document;
    var groups = scope.querySelectorAll("[data-pack-group]");
    for (var i = 0; i < groups.length; i++) {
      (function (group) {
        var card = group.closest(".pdp-card") || scope;
        var select = card.querySelector("[data-pack-select]");
        var media = card.querySelector("#pdpMedia");
        var chips = group.querySelectorAll("[data-pack]");
        for (var c = 0; c < chips.length; c++) {
          (function (chip) {
            chip.addEventListener("click", function () {
              applyPack(group, select, media, chip.getAttribute("data-pack"));
            });
          })(chips[c]);
        }
        if (select) {
          select.addEventListener("change", function () {
            paint(select, media, group);
          });
          var startPack = "";
          for (var s2 = 0; s2 < chips.length; s2++) {
            if (onSale(chips[s2])) {
              startPack = chips[s2].getAttribute("data-pack");
              break;
            }
          }
          if (startPack) applyPack(group, select, media, startPack);
          else paint(select, media, group);
        }
      })(groups[i]);
    }
  }

  if (typeof document !== "undefined" && document.addEventListener) {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", function () {
        initVariants(document);
      });
    } else {
      initVariants(document);
    }
  }

  if (typeof globalThis !== "undefined") {
    globalThis.FreshmartVariants = { initVariants: initVariants, applyPack: applyPack, paint: paint };
  }
})();
