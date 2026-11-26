import type { FilaGrafico, ResultadoMetodo } from "./types";

/** Tolerancia exigida para considerar reproducible una simulación. */
export const TOLERANCIA_REPLAY = 1e-9;

export function fmtNum(n: unknown, cifras = 6): string {
  if (typeof n !== "number") return "—";
  if (Number.isNaN(n)) return "NaN";
  if (!Number.isFinite(n)) return n > 0 ? "∞" : "−∞";
  if (n === 0) return "0";
  const a = Math.abs(n);
  if (a >= 1e6 || a < 1e-4) return n.toExponential(3);
  return String(Number(n.toPrecision(cifras)));
}

export function fmtVal(v: unknown): string {
  if (Array.isArray(v)) return `[${v.map((x) => fmtNum(x, 5)).join(", ")}]`;
  if (typeof v === "number") return fmtNum(v);
  if (v === null || v === undefined) return "—";
  return String(v);
}

export const COLORES = ["#2563eb", "#dc2626", "#16a34a", "#9333ea", "#ea580c", "#0891b2"];
export const colorMetodo = (i: number) => COLORES[i % COLORES.length];

export type Metrica = "error" | "residual";

/** Filas { iteracion, "<Método>__error", "<Método>__residual" } a partir del historial. */
export function construirConvergencia(res: ResultadoMetodo[]): FilaGrafico[] {
  const max = Math.max(0, ...res.map((r) => r.historial.length));
  return Array.from({ length: max }, (_, i) => {
    const fila: FilaGrafico = { iteracion: i + 1 };
    for (const r of res) {
      const h = r.historial[i];
      fila[`${r.metodo}__error`] = h && Number.isFinite(h.error_abs) ? h.error_abs : null;
      fila[`${r.metodo}__residual`] = h && Number.isFinite(h.residual) ? h.residual : null;
    }
    return fila;
  });
}
