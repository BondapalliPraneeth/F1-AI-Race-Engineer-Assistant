import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export const cn = (...inputs: ClassValue[]) => twMerge(clsx(inputs));

export function formatLap(s: number | null | undefined): string {
  if (s === null || s === undefined || Number.isNaN(s)) return "n/a";
  const m = Math.floor(s / 60);
  const rest = s - m * 60;
  return m > 0 ? `${m}:${rest.toFixed(3).padStart(6, "0")}` : rest.toFixed(3);
}

export const fmt = (v: number | null | undefined, d = 3, unit = "") =>
  v === null || v === undefined || Number.isNaN(v) ? "n/a" : `${v.toFixed(d)}${unit}`;

export const signed = (v: number | null | undefined, d = 3, unit = " s") =>
  v === null || v === undefined || Number.isNaN(v) ? "n/a" : `${v > 0 ? "+" : ""}${v.toFixed(d)}${unit}`;

export const COMPOUND_COLOR: Record<string, string> = { SOFT: "#ff3b30", MEDIUM: "#ffd60a", HARD: "#f5f5f7", INTERMEDIATE: "#30d158", WET: "#0a84ff" };
export const DRIVER_COLORS = ["#ff3b30", "#5ac8fa"];
