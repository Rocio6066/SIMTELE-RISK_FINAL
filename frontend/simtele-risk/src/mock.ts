/**
 * Modo de respaldo: reproduce el contrato del backend Flask con cálculos reales
 * hechos en el navegador. Los datos son sintéticos.
 */
import { MODULOS, moduloPorId } from "./modules";
import type {
  Caso,
  EscenarioTipo,
  FilaGrafico,
  Params,
  ReplayResponse,
  ResultadoMetodo,
  SimulacionGuardada,
  SimulacionResultado,
  SimulacionResumen,
} from "./types";
import { TOLERANCIA_REPLAY, construirConvergencia, fmtNum, fmtVal } from "./utils";

/* ───────────── Escenarios precargados ───────────── */

export const PRESETS: Record<number, Record<EscenarioTipo, Params>> = {
  1: {
    NORMAL: { c3: 0.02, c2: 0.4, c1: 3, v0: 20, a: 0, b: 10, tol: 1e-8, max_iter: 100 },
    ESTRES: { c3: 0.05, c2: 0.9, c1: 1.5, v0: 60, a: 0, b: 10, tol: 1e-10, max_iter: 100 },
    MAL_CONDICIONADO: { c3: 1, c2: -6, c1: 12, v0: 8.0001, a: 0, b: 5, tol: 1e-10, max_iter: 60 },
  },
  2: {
    NORMAL: { diag: 4, off: 1, deterioro: 0.1, carga: 100, omega: 1.1, tol: 1e-8, max_iter: 100 },
    ESTRES: { diag: 2.2, off: 1, deterioro: 0.5, carga: 250, omega: 1.2, tol: 1e-8, max_iter: 200 },
    MAL_CONDICIONADO: { diag: 2, off: 1, deterioro: 0.6, carga: 250, omega: 1.5, tol: 1e-10, max_iter: 100 },
  },
  3: {
    NORMAL: { m: 1000, c: 800, k: 40000, F0: 2000, Omega: 2, T: 10, N: 200 },
    ESTRES: { m: 1000, c: 300, k: 40000, F0: 6000, Omega: 6.2, T: 10, N: 400 },
    MAL_CONDICIONADO: { m: 1000, c: 100, k: 40000, F0: 6000, Omega: 6.3, T: 10, N: 40 },
  },
  4: {
    NORMAL: { a: 1, n: 7, ruido: 0.005, xstar: 0.35 },
    ESTRES: { a: 10, n: 9, ruido: 0.02, xstar: 0.9 },
    MAL_CONDICIONADO: { a: 25, n: 15, ruido: 0.01, xstar: 0.95 },
  },
};

export const casos = (): Caso[] =>
  MODULOS.map((m) => ({ id: m.id, nombre: m.titulo, descripcion: m.resumen, escenarios: PRESETS[m.id] }));

/* ───────────── Tipos internos y helpers ───────────── */

type Vec = number | number[];
interface Paso { aprox: Vec; residual: number; ref?: Vec }
interface Corrida { x: Vec; pasos: Paso[]; convergio: boolean; serie?: number[]; curva?: (x: number) => number }
interface Metodo { nombre: string; correr: () => Corrida }
interface Ejecutado extends Corrida { metodo: string; ms: number }
interface Solucion { ref: Vec; metodos: Metodo[]; grafico: (r: Ejecutado[]) => FilaGrafico[] }

const aVec = (v: Vec) => (Array.isArray(v) ? v : [v]);
const norma = (v: Vec) => Math.sqrt(aVec(v).reduce((s, x) => s + x * x, 0));
const resta = (a: Vec, b: Vec) => {
  const A = aVec(a);
  const B = aVec(b);
  return A.map((x, i) => x - B[i]);
};
const fin = (v: number) => (Number.isFinite(v) && Math.abs(v) < 1e12 ? v : null);

/* ───────────── Módulo 1: raíces ───────────── */

function resolverM1(p: Params): Solucion {
  const g = (k: string) => Number(p[k]);
  const [c3, c2, c1, v0, a, b, tol] = ["c3", "c2", "c1", "v0", "a", "b", "tol"].map(g);
  const maxIt = Math.round(g("max_iter"));
  const f = (t: number) => ((c3 * t + c2) * t + c1) * t - v0;
  const df = (t: number) => (3 * c3 * t + 2 * c2) * t + c1;
  if (f(a) * f(b) > 0) throw new Error("El intervalo [a, b] no encierra una raíz: f(a) y f(b) tienen el mismo signo.");

  let lo = a;
  let hi = b;
  for (let i = 0; i < 200; i++) {
    const m = (lo + hi) / 2;
    if (f(lo) * f(m) <= 0) hi = m;
    else lo = m;
  }
  const ref = (lo + hi) / 2;

  const metodos: Metodo[] = [
    {
      nombre: "Bisección",
      correr: () => {
        let l = a;
        let h = b;
        let x = a;
        let ok = false;
        const pasos: Paso[] = [];
        for (let i = 0; i < maxIt; i++) {
          x = (l + h) / 2;
          const fx = f(x);
          pasos.push({ aprox: x, residual: Math.abs(fx) });
          if (Math.abs(fx) < tol || (h - l) / 2 < tol) { ok = true; break; }
          if (f(l) * fx < 0) h = x;
          else l = x;
        }
        return { x, pasos, convergio: ok };
      },
    },
    {
      nombre: "Newton-Raphson",
      correr: () => {
        let x = b;
        let ok = false;
        const pasos: Paso[] = [];
        for (let i = 0; i < maxIt; i++) {
          const d = df(x);
          if (Math.abs(d) < 1e-14) break;
          x = x - f(x) / d;
          const r = Math.abs(f(x));
          pasos.push({ aprox: x, residual: r });
          if (!Number.isFinite(x)) break;
          if (r < tol) { ok = true; break; }
        }
        return { x, pasos, convergio: ok };
      },
    },
    {
      nombre: "Secante",
      correr: () => {
        let x0 = a;
        let x1 = b;
        let ok = false;
        const pasos: Paso[] = [];
        for (let i = 0; i < maxIt; i++) {
          const f0 = f(x0);
          const f1 = f(x1);
          if (Math.abs(f1 - f0) < 1e-300) break;
          const x2 = x1 - (f1 * (x1 - x0)) / (f1 - f0);
          x0 = x1;
          x1 = x2;
          const r = Math.abs(f(x1));
          pasos.push({ aprox: x1, residual: r });
          if (!Number.isFinite(x1)) break;
          if (r < tol) { ok = true; break; }
        }
        return { x: x1, pasos, convergio: ok };
      },
    },
  ];

  const grafico = (runs: Ejecutado[]) => {
    const filas = new Map<number, FilaGrafico>();
    const fila = (x: number) => {
      let r = filas.get(x);
      if (!r) { r = { x, referencia: f(x) }; filas.set(x, r); }
      return r;
    };
    for (let i = 0; i <= 60; i++) fila(a + ((b - a) * i) / 60);
    fila(ref);
    runs.forEach((r) => {
      if (typeof r.x === "number" && Number.isFinite(r.x)) fila(r.x)[r.metodo] = f(r.x);
    });
    return [...filas.values()].sort((u, v) => (u.x as number) - (v.x as number));
  };
  return { ref, metodos, grafico };
}

/* ───────────── Módulo 2: sistemas lineales ───────────── */

function gauss(A: number[][], b: number[]): number[] {
  const n = b.length;
  const M = A.map((r, i) => [...r, b[i]]);
  for (let k = 0; k < n; k++) {
    let p = k;
    for (let i = k + 1; i < n; i++) if (Math.abs(M[i][k]) > Math.abs(M[p][k])) p = i;
    [M[k], M[p]] = [M[p], M[k]];
    for (let i = k + 1; i < n; i++) {
      const f = M[i][k] / M[k][k];
      for (let j = k; j <= n; j++) M[i][j] -= f * M[k][j];
    }
  }
  const x: number[] = Array(n).fill(0);
  for (let i = n - 1; i >= 0; i--) {
    let s = M[i][n];
    for (let j = i + 1; j < n; j++) s -= M[i][j] * x[j];
    x[i] = s / M[i][i];
  }
  return x;
}

function resolverM2(p: Params): Solucion {
  const g = (k: string) => Number(p[k]);
  const [d, off, det, carga, w, tol] = ["diag", "off", "deterioro", "carga", "omega", "tol"].map(g);
  const maxIt = Math.round(g("max_iter"));
  const n = 4;
  const A = Array.from({ length: n }, (_, i) =>
    Array.from({ length: n }, (_, j) => (i === j ? d * (i === n - 1 ? 1 - det : 1) : Math.abs(i - j) === 1 ? -off : 0)),
  );
  const b: number[] = Array(n).fill(carga);
  const ref = gauss(A, b);
  const residuo = (x: number[]) => norma(b.map((bi, i) => bi - A[i].reduce((s, aij, j) => s + aij * x[j], 0)));
  const suma = (i: number, x: number[]) => A[i].reduce((s, aij, j) => (j === i ? s : s + aij * x[j]), 0);

  const iterar = (paso: (x: number[]) => number[]): Corrida => {
    let x: number[] = Array(n).fill(0);
    const pasos: Paso[] = [];
    let ok = false;
    for (let i = 0; i < maxIt; i++) {
      x = paso(x);
      const r = residuo(x);
      pasos.push({ aprox: [...x], residual: r });
      if (!Number.isFinite(r) || r > 1e12) break;
      if (r < tol) { ok = true; break; }
    }
    return { x, pasos, convergio: ok };
  };

  const metodos: Metodo[] = [
    { nombre: "Jacobi", correr: () => iterar((x) => x.map((_, i) => (b[i] - suma(i, x)) / A[i][i])) },
    {
      nombre: "Gauss-Seidel",
      correr: () =>
        iterar((x) => {
          const y = [...x];
          for (let i = 0; i < n; i++) y[i] = (b[i] - suma(i, y)) / A[i][i];
          return y;
        }),
    },
    {
      nombre: "SOR",
      correr: () =>
        iterar((x) => {
          const y = [...x];
          for (let i = 0; i < n; i++) y[i] = (1 - w) * y[i] + (w * (b[i] - suma(i, y))) / A[i][i];
          return y;
        }),
    },
  ];

  const grafico = (runs: Ejecutado[]) =>
    ref.map((v, i) => {
      const fila: FilaGrafico = { x: i + 1, referencia: v };
      runs.forEach((r) => { fila[r.metodo] = fin(aVec(r.x)[i]); });
      return fila;
    });
  return { ref, metodos, grafico };
}

/* ───────────── Módulo 3: EDO ───────────── */

function resolverM3(p: Params): Solucion {
  const g = (k: string) => Number(p[k]);
  const m = g("m"), c = g("c"), kr = g("k"), F0 = g("F0"), W = g("Omega"), T = g("T");
  const N = Math.round(g("N"));
  const h = T / N;
  type Est = [number, number];
  type Paso1 = (t: number, x: number, v: number, hh: number) => Est;
  const f = (t: number, x: number, v: number): Est => [v, (F0 * Math.sin(W * t) - c * v - kr * x) / m];

  const euler: Paso1 = (t, x, v, hh) => {
    const [dx, dv] = f(t, x, v);
    return [x + hh * dx, v + hh * dv];
  };
  const heun: Paso1 = (t, x, v, hh) => {
    const [a1, b1] = f(t, x, v);
    const [a2, b2] = f(t + hh, x + hh * a1, v + hh * b1);
    return [x + (hh / 2) * (a1 + a2), v + (hh / 2) * (b1 + b2)];
  };
  const rk4: Paso1 = (t, x, v, hh) => {
    const [a1, b1] = f(t, x, v);
    const [a2, b2] = f(t + hh / 2, x + (hh / 2) * a1, v + (hh / 2) * b1);
    const [a3, b3] = f(t + hh / 2, x + (hh / 2) * a2, v + (hh / 2) * b2);
    const [a4, b4] = f(t + hh, x + hh * a3, v + hh * b3);
    return [x + (hh / 6) * (a1 + 2 * a2 + 2 * a3 + a4), v + (hh / 6) * (b1 + 2 * b2 + 2 * b3 + b4)];
  };
  const integrar = (paso: Paso1, hh: number, n: number) => {
    let x = 0;
    let v = 0;
    const out: Est[] = [[x, v]];
    for (let i = 0; i < n; i++) {
      const s = paso(i * hh, x, v, hh);
      x = s[0];
      v = s[1];
      out.push(s);
    }
    return out;
  };

  const SUB = 20;
  const fino = integrar(rk4, h / SUB, N * SUB);
  const refT = Array.from({ length: N + 1 }, (_, i) => fino[i * SUB]);
  const amp = Math.max(...refT.map((r) => Math.abs(r[0])), 1e-12);

  const crear = (nombre: string, paso: Paso1): Metodo => ({
    nombre,
    correr: () => {
      const tr = integrar(paso, h, N);
      const pasos: Paso[] = [];
      let maxErr = 0;
      for (let i = 1; i <= N; i++) {
        // residual = error en la velocidad; error_abs = error en el desplazamiento
        pasos.push({ aprox: tr[i][0], residual: Math.abs(tr[i][1] - refT[i][1]), ref: refT[i][0] });
        maxErr = Math.max(maxErr, Math.abs(tr[i][0] - refT[i][0]));
      }
      const ok = Number.isFinite(maxErr) && maxErr < 0.05 * amp;
      return { x: tr[N][0], pasos, convergio: ok, serie: tr.map((s) => s[0]) };
    },
  });

  const grafico = (runs: Ejecutado[]) =>
    Array.from({ length: N + 1 }, (_, i) => {
      const fila: FilaGrafico = { x: i * h, referencia: refT[i][0] };
      runs.forEach((r) => { fila[r.metodo] = fin(r.serie?.[i] ?? NaN); });
      return fila;
    });

  return {
    ref: refT[N][0],
    metodos: [crear("Euler", euler), crear("Heun (RK2)", heun), crear("Runge-Kutta 4", rk4)],
    grafico,
  };
}

/* ───────────── Módulo 4: interpolación ───────────── */

const ruidoDet = (i: number) => (Math.sin(i * 127.1 + 311.7) * 43758.5453) % 1; // pseudoaleatorio en (−1, 1)

function crearSpline(xs: number[], ys: number[]) {
  const n = xs.length;
  const h = xs.slice(1).map((x, i) => x - xs[i]);
  const alpha: number[] = Array(n).fill(0);
  for (let i = 1; i < n - 1; i++) alpha[i] = 3 * ((ys[i + 1] - ys[i]) / h[i] - (ys[i] - ys[i - 1]) / h[i - 1]);
  const l: number[] = Array(n).fill(1);
  const mu: number[] = Array(n).fill(0);
  const z: number[] = Array(n).fill(0);
  for (let i = 1; i < n - 1; i++) {
    l[i] = 2 * (xs[i + 1] - xs[i - 1]) - h[i - 1] * mu[i - 1];
    mu[i] = h[i] / l[i];
    z[i] = (alpha[i] - h[i - 1] * z[i - 1]) / l[i];
  }
  const c: number[] = Array(n).fill(0);
  const b: number[] = Array(n).fill(0);
  const d: number[] = Array(n).fill(0);
  for (let j = n - 2; j >= 0; j--) {
    c[j] = z[j] - mu[j] * c[j + 1];
    b[j] = (ys[j + 1] - ys[j]) / h[j] - (h[j] * (c[j + 1] + 2 * c[j])) / 3;
    d[j] = (c[j + 1] - c[j]) / (3 * h[j]);
  }
  return (x: number) => {
    let j = n - 2;
    for (let i = 0; i < n - 1; i++) if (x <= xs[i + 1]) { j = i; break; }
    const dx = x - xs[j];
    return ys[j] + b[j] * dx + c[j] * dx * dx + d[j] * dx ** 3;
  };
}

const crearLagrange = (xs: number[], ys: number[]) => (x: number) =>
  ys.reduce((s, yi, i) => s + yi * xs.reduce((pr, xj, j) => (j === i ? pr : (pr * (x - xj)) / (xs[i] - xj)), 1), 0);

const crearLineal = (xs: number[], ys: number[]) => (x: number) => {
  let j = xs.length - 2;
  for (let i = 0; i < xs.length - 1; i++) if (x <= xs[i + 1]) { j = i; break; }
  const t = (x - xs[j]) / (xs[j + 1] - xs[j]);
  return ys[j] + t * (ys[j + 1] - ys[j]);
};

function resolverM4(p: Params): Solucion {
  const a = Number(p.a);
  const n = Math.round(Number(p.n));
  const ruido = Number(p.ruido);
  const xs0 = Number(p.xstar);
  const gx = (x: number) => 1 / (1 + a * x * x);
  const xs = Array.from({ length: n }, (_, i) => -1 + (2 * i) / (n - 1));
  const ys = xs.map((x, i) => gx(x) + ruido * ruidoDet(i));
  const ref = gx(xs0);

  const crear = (nombre: string, construir: (xs: number[], ys: number[]) => (x: number) => number): Metodo => ({
    nombre,
    correr: () => {
      const P = construir(xs, ys);
      const x = P(xs0);
      // Historial: evaluación en los puntos medios entre sensores.
      // residual = discrepancia con el promedio de los datos vecinos; error_abs = error vs. señal real.
      const pasos: Paso[] = xs.slice(0, -1).map((xi, i) => {
        const mid = (xi + xs[i + 1]) / 2;
        return { aprox: P(mid), residual: Math.abs(P(mid) - (ys[i] + ys[i + 1]) / 2), ref: gx(mid) };
      });
      const ok = Number.isFinite(x) && Math.abs(x - ref) / Math.max(Math.abs(ref), 1e-12) < 0.05;
      return { x, pasos, convergio: ok, curva: P };
    },
  });

  const grafico = (runs: Ejecutado[]) => {
    const filas = new Map<number, FilaGrafico>();
    const fila = (x: number) => {
      const key = Math.round(x * 1e9) / 1e9;
      let r = filas.get(key);
      if (!r) { r = { x: key, referencia: gx(key) }; filas.set(key, r); }
      return r;
    };
    for (let i = 0; i <= 80; i++) fila(-1 + (2 * i) / 80);
    xs.forEach((x, i) => { fila(x).Sensores = ys[i]; });
    const todas = [...filas.values()].sort((u, v) => (u.x as number) - (v.x as number));
    todas.forEach((fl) => runs.forEach((r) => { fl[r.metodo] = r.curva ? fin(r.curva(fl.x as number)) : null; }));
    return todas;
  };

  return {
    ref,
    metodos: [
      crear("Lagrange", crearLagrange),
      crear("Spline cúbico natural", crearSpline),
      crear("Lineal por tramos", crearLineal),
    ],
    grafico,
  };
}

const RESOLVEDORES: Record<number, (p: Params) => Solucion> = { 1: resolverM1, 2: resolverM2, 3: resolverM3, 4: resolverM4 };

/* ───────────── Interpretaciones ───────────── */

function textoNumerico(r: ResultadoMetodo[]): string {
  const ok = r.filter((m) => m.convergio && Number.isFinite(m.error_abs));
  const mejor = ok.length ? ok.reduce((a, b) => (b.error_abs < a.error_abs ? b : a)) : null;
  const finitos = r.filter((m) => Number.isFinite(m.sensibilidad));
  const smax = finitos.length ? finitos.reduce((a, b) => (b.sensibilidad > a.sensibilidad ? b : a)) : null;
  const noConv = r.filter((m) => !m.convergio).map((m) => m.metodo);
  const cond = !smax
    ? "no determinable (el resultado se vuelve inestable al perturbar el dato)"
    : smax.sensibilidad > 10
      ? "deficiente: pequeñas variaciones del 1 % en el dato producen cambios grandes en el resultado (problema mal condicionado)"
      : smax.sensibilidad > 3
        ? "moderado: se amplifica la perturbación, conviene vigilar la precisión"
        : "bueno: el resultado es estable ante perturbaciones del 1 %";
  return [
    `Convergencia: ${ok.length} de ${r.length} métodos cumplieron el criterio${noConv.length ? ` (no convergieron: ${noConv.join(", ")})` : ""}.`,
    mejor
      ? `Precisión: el mejor fue ${mejor.metodo}, con error relativo de ${fmtNum(mejor.error_pct)} % y residual ${fmtNum(mejor.residual)}.`
      : "Precisión: ningún método alcanzó la tolerancia exigida.",
    `Condicionamiento: ${cond}${smax ? ` (sensibilidad máxima ${fmtNum(smax.sensibilidad)} en ${smax.metodo})` : ""}.`,
  ].join("\n");
}

function textoProblema(id: number, r: ResultadoMetodo[]): string {
  const ok = r.filter((m) => m.convergio && Number.isFinite(m.error_abs));
  const m = ok.length ? ok.reduce((a, b) => (b.error_abs < a.error_abs ? b : a)) : r[0];
  const v = fmtVal(m.resultado);
  const ref = fmtVal(m.referencia);
  const textos: Record<number, string> = {
    1: `Tiempo de frenado estimado: t ≈ ${v} s (referencia ${ref} s). Una raíz mal calculada subestima o sobreestima la distancia de detención y reduce el margen de seguridad de la cabina en pendiente.`,
    2: `Tensiones estimadas por cable: ${v} (referencia ${ref}). El cable deteriorado concentra la carga; si un método iterativo no converge no se puede evaluar el factor de seguridad y hay que recurrir a un método directo o a inspección física.`,
    3: `Desplazamiento lateral en t = T: x ≈ ${v} m (referencia ${ref} m). Si el esquema numérico se desestabiliza o el viento excita la resonancia, la amplitud real puede superar a la calculada y el criterio de suspensión de operación por viento sería erróneo.`,
    4: `Valor reconstruido en el punto sin sensor: ${v} (referencia ${ref}). Un interpolante que oscila entre sensores genera lecturas falsas que pueden disparar alarmas innecesarias u ocultar una falla real.`,
  };
  const aviso = ok.length === 0 ? "\nAdvertencia: ningún método es confiable con estos parámetros; no debe usarse el resultado para decisiones de operación." : "";
  return (textos[id] ?? "") + aviso;
}

/* ───────────── Simulación ───────────── */

function construir(casoId: number, p: Params): Omit<SimulacionResultado, "simulacion_id"> {
  const resolver = RESOLVEDORES[casoId];
  const mod = moduloPorId(casoId);
  if (!resolver || !mod) throw new Error(`El caso ${casoId} no existe en el modo respaldo.`);
  const S = resolver(p);
  const runs: Ejecutado[] = S.metodos.map((m) => {
    const t0 = performance.now();
    const c = m.correr();
    return { ...c, metodo: m.nombre, ms: performance.now() - t0 };
  });

  // Sensibilidad (+1 %): se perturba un parámetro clave y se mide el cambio relativo del resultado.
  const base = Number(p[mod.sensParam]);
  const alt = new Map<string, Vec>();
  try {
    resolver({ ...p, [mod.sensParam]: base * 1.01 }).metodos.forEach((m) => alt.set(m.nombre, m.correr().x));
  } catch {
    /* sin sensibilidad */
  }
  const sens = (r: Ejecutado) => {
    const x2 = alt.get(r.metodo);
    if (!x2 || base === 0) return NaN;
    return norma(resta(x2, r.x)) / Math.max(norma(r.x), 1e-12) / 0.01;
  };

  const resultados: ResultadoMetodo[] = runs.map((r) => {
    const ea = norma(resta(r.x, S.ref));
    const er = ea / Math.max(norma(S.ref), 1e-12);
    const ult = r.pasos[r.pasos.length - 1];
    return {
      metodo: r.metodo,
      resultado: r.x,
      referencia: S.ref,
      error_abs: ea,
      error_rel: er,
      error_pct: er * 100,
      residual: ult ? ult.residual : NaN,
      sensibilidad: sens(r),
      convergio: r.convergio,
      tiempo_ms: r.ms,
      historial: r.pasos.map((s, i) => {
        const refp = s.ref ?? S.ref;
        const e = norma(resta(s.aprox, refp));
        return { numero: i + 1, aproximacion: s.aprox, residual: s.residual, error_abs: e, error_rel: e / Math.max(norma(refp), 1e-12) };
      }),
    };
  });

  return {
    resultados_metodos: resultados,
    graficos: { solucion: S.grafico(runs), convergencia: construirConvergencia(resultados) },
    interpretacion_numerica: textoNumerico(resultados),
    interpretacion_problema: textoProblema(casoId, resultados),
  };
}

/* ───────────── Persistencia local (historial mock) ───────────── */

interface Guardada extends SimulacionGuardada { fecha: string; estado: string; caso_nombre: string }
const KEY = "simtele_mock_sims";
let memoria: Guardada[] | null = null;

const leer = (): Guardada[] => {
  if (memoria) return memoria;
  try {
    memoria = JSON.parse(localStorage.getItem(KEY) ?? "[]") as Guardada[];
  } catch {
    memoria = [];
  }
  return memoria;
};
const escribir = () => {
  try {
    localStorage.setItem(KEY, JSON.stringify(memoria ?? []));
  } catch {
    /* sin almacenamiento disponible */
  }
};

export function simular(b: { caso_id: number; escenario_tipo: string; parametros: Params; usuario_equipo: string }): SimulacionResultado {
  const r = construir(b.caso_id, b.parametros);
  const lista = leer();
  const id = Math.max(0, ...lista.map((s) => s.id)) + 1;
  const resultado: SimulacionResultado = { simulacion_id: id, ...r };
  lista.push({
    id,
    fecha: new Date().toISOString(),
    caso_id: b.caso_id,
    caso_nombre: moduloPorId(b.caso_id)?.titulo ?? `Caso ${b.caso_id}`,
    escenario_tipo: b.escenario_tipo,
    usuario_equipo: b.usuario_equipo,
    estado: "COMPLETADA",
    parametros: b.parametros,
    resultado,
  });
  escribir();
  return resultado;
}

export const listar = (): SimulacionResumen[] =>
  [...leer()]
    .sort((a, b) => b.id - a.id)
    .map(({ id, fecha, caso_nombre, escenario_tipo, usuario_equipo, estado }) => ({ id, fecha, caso_nombre, escenario_tipo, usuario_equipo, estado }));

export function obtener(id: number): SimulacionGuardada {
  const s = leer().find((x) => x.id === id);
  if (!s) throw new Error(`No existe la simulación ${id}.`);
  return s;
}

const aplanar = (v: unknown): (number | null)[] =>
  Array.isArray(v) ? v.map((x) => (typeof x === "number" && Number.isFinite(x) ? x : null)) : [typeof v === "number" && Number.isFinite(v) ? v : null];

export function replay(id: number): ReplayResponse {
  const s = obtener(id);
  const nuevo: SimulacionResultado = { simulacion_id: id, ...construir(s.caso_id, s.parametros) };
  let dif = 0;
  s.resultado.resultados_metodos.forEach((m, i) => {
    const A = aplanar(m.resultado);
    const B = aplanar(nuevo.resultados_metodos[i]?.resultado);
    A.forEach((a, j) => {
      const b = B[j];
      if (a === null && b === null) return;
      dif = Math.max(dif, a === null || b === null ? Infinity : Math.abs(a - b));
    });
  });
  return { coincide: dif <= TOLERANCIA_REPLAY, diferencia_maxima: dif, simulacion: { ...s, resultado: nuevo } };
}
