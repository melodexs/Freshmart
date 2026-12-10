/** Decisions about when the storefront offers 3D, kept pure so they can be tested without a browser. */

export interface ModelEntry {
  product: string;
  productName: string;
  category: string;
  src: string;
  accent?: string;
  spin?: number;
}

export interface CatalogueManifest {
  version: number;
  models: ModelEntry[];
}

export interface DeviceFacts {
  /** A WebGL context could be created. */
  webgl: boolean;
  /** The browser is asking to save data. */
  saveData: boolean;
  /** The connection reports itself as slow. */
  slowNetwork?: boolean;
}

/**
 * 3D is an enhancement: it is offered only where the device can render it without costing the
 * customer their data plan. Everything else keeps the product photographs.
 */
export function shouldOffer3D(facts: DeviceFacts): boolean {
  if (!facts.webgl) return false;
  if (facts.saveData) return false;
  if (facts.slowNetwork) return false;
  return true;
}

export function modelFor(manifest: CatalogueManifest | null, productId: string): ModelEntry | null {
  if (!manifest || !Array.isArray(manifest.models)) return null;
  return manifest.models.find((entry) => entry.product === productId) ?? null;
}

/**
 * The homepage shelf shows one product per category, so the storefront reads as a supermarket rather
 * than a pile of one kind of item.
 */
export function pickShelfItems(manifest: CatalogueManifest | null, limit = 6): ModelEntry[] {
  if (!manifest || !Array.isArray(manifest.models)) return [];
  const seen = new Set<string>();
  const picked: ModelEntry[] = [];
  for (const entry of manifest.models) {
    if (seen.has(entry.category)) continue;
    seen.add(entry.category);
    picked.push(entry);
    if (picked.length >= limit) break;
  }
  return picked;
}

/** A model is only ever shown for the product it was built for: the names must agree. */
export function isModelForProduct(entry: ModelEntry, productName: string): boolean {
  const norm = (value: string): string => value.trim().toLowerCase().replace(/\s+/g, " ");
  return norm(entry.productName) === norm(productName);
}
