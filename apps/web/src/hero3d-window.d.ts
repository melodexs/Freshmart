/* The lazy 3D hero exposes a tiny handle so the loader can change or tear it down. */
import type { HeroMode } from "./hero3d";

declare global {
  interface Window {
    freshmartHero3d?: {
      start?(options: { container: HTMLElement; mode?: HeroMode; quality?: "high" | "low" }): void;
      setMode?(mode: HeroMode): void;
      dispose?(): void;
    };
    freshmartHero3dLoader?: {
      decide(input: LoaderInput): LoaderDecision;
      init(): void;
    };
  }

  interface LoaderInput {
    webgl: boolean;
    reducedMotion: boolean;
    saveData: boolean;
    width: number;
  }

  type LoaderDecision = "off" | "static" | "animate";
}

export {};
