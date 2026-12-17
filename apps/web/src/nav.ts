/** Mobile navigation shell: the drawer, the bottom bar and the department groups.
 *
 * The server renders every link and department, so this only handles opening and
 * closing, keyboard focus and keeping the cart badges in step. No product data and
 * no prices live here. */

const OPEN_CLASS = "ogs-menu-open";

let lastFocused: HTMLElement | null = null;

function drawer(): HTMLElement | null {
  return document.getElementById("ogsDrawer");
}

function focusables(root: HTMLElement): HTMLElement[] {
  return Array.from(
    root.querySelectorAll<HTMLElement>(
      'a[href], button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])',
    ),
  ).filter((el) => el.offsetParent !== null);
}

export function openMenu(): void {
  const el = drawer();
  if (!el) return;
  lastFocused = document.activeElement as HTMLElement | null;
  document.body.classList.add(OPEN_CLASS);
  el.setAttribute("aria-hidden", "false");
  document.getElementById("ogsMenuBtn")?.setAttribute("aria-expanded", "true");
  const first = focusables(el)[0];
  first?.focus();
}

export function closeMenu(): void {
  const el = drawer();
  if (!el || !document.body.classList.contains(OPEN_CLASS)) return;
  document.body.classList.remove(OPEN_CLASS);
  el.setAttribute("aria-hidden", "true");
  document.getElementById("ogsMenuBtn")?.setAttribute("aria-expanded", "false");
  lastFocused?.focus();
}

function onKeydown(event: KeyboardEvent): void {
  if (!document.body.classList.contains(OPEN_CLASS)) return;
  if (event.key === "Escape") {
    event.preventDefault();
    closeMenu();
    return;
  }
  if (event.key !== "Tab") return;
  const el = drawer();
  if (!el) return;
  const items = focusables(el);
  const first = items[0];
  const last = items[items.length - 1];
  if (!first || !last) return;
  const active = document.activeElement;
  if (event.shiftKey && active === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && active === last) {
    event.preventDefault();
    first.focus();
  }
}

/** Mirror the header cart count into the bottom bar and the floating button. */
function mirrorCounts(): void {
  const source = document.getElementById("cartCount");
  if (!source) return;
  const write = (): void => {
    const text = (source.textContent || "0").trim();
    for (const id of ["tabCartCount", "fabCartCount"]) {
      const target = document.getElementById(id);
      if (target && target.textContent !== text) target.textContent = text;
    }
  };
  write();
  new MutationObserver(write).observe(source, { childList: true, characterData: true, subtree: true });
}

export function initNav(): void {
  const menuBtn = document.getElementById("ogsMenuBtn");
  menuBtn?.addEventListener("click", openMenu);
  drawer()?.addEventListener("click", (event) => {
    const target = event.target as HTMLElement;
    if (target.closest("[data-ogs-close]")) {
      closeMenu();
      return;
    }
    if (target.closest("a[href]")) closeMenu();
  });
  document.addEventListener("keydown", onKeydown);

  // Department groups expand in place; no navigation, no page reload.
  document.querySelectorAll<HTMLButtonElement>(".ogs-dept-toggle").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.getAttribute("aria-controls");
      const list = id ? document.getElementById(id) : null;
      const open = btn.getAttribute("aria-expanded") === "true";
      btn.setAttribute("aria-expanded", String(!open));
      if (list) list.hidden = open;
    });
  });

  // The bottom bar's cart opens the real cart drawer through the existing button.
  document.getElementById("tabCart")?.addEventListener("click", () => {
    closeMenu();
    document.getElementById("cartBtn")?.click();
  });

  mirrorCounts();
}
