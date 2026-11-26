import * as mock from "./mock";
import type {
  Caso,
  FilaGrafico,
  Params,
  ReplayResponse,
  ResultadoMetodo,
  SimulacionGuardada,
  SimulacionResultado,
  SimulacionResumen,
} from "./types";

const BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? "http://localhost:5000";

/* ───────────── Estado del modo respaldo ───────────── */

let modoMock = false;
const oyentes = new Set<(m: boolean) => void>();
const fijar = (m: boolean) => {
  if (m !== modoMock) {
    modoMock = m;
    oyentes.forEach((f) => f(m));
  }
};
export const onModoChange = (f: (m: boolean) => void) => {
  oyentes.add(f);
  return () => {
    oyentes.delete(f);
  };
};

/* ───────────── HTTP ───────────── */

class ErrorHttp extends Error {}

async function http<T>(ruta: string, init?: RequestInit, ms = 3000): Promise<T> {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), ms);
  try {
    const r = await fetch(BASE + ruta, {
      ...init,
      signal: ctl.signal,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
    if (!r.ok) {
      let msg = `Error HTTP ${r.status}`;
      try {
        const j = await r.json();
        msg = j.error ?? j.message ?? msg;
      } catch {
        /* cuerpo no JSON */
      }
      throw new ErrorHttp(msg);
    }
    return (await r.json()) as T;
  } finally {
    clearTimeout(t);
  }
}

async function conRespaldo<T>(real: () => Promise<T>, respaldo: () => T | Promise<T>): Promise<T> {
  if (modoMock) return respaldo();
  try {
    const r = await real();
    fijar(false);
    return r;
  } catch (e) {
    if (e instanceof ErrorHttp) throw e;
    fijar(true);
    return respaldo();
  }
}

export async function reconectar(): Promise<boolean> {
  try {
    await http("/api/cases", undefined, 2500);
    fijar(false);
    return true;
  } catch {
    return false;
  }
}

/* ───────────── Normalizadores ───────────── */

/* eslint-disable @typescript-eslint/no-explicit-any */
function normalizarCasos(raw: any): Caso[] {
  const arr: any[] = Array.isArray(raw) ? raw : (raw?.casos ?? []);
  return arr.map((c) => {
    let esc = c.escenarios ?? {};
    if (Array.isArray(esc)) {
      esc = Object.fromEntries(
        esc.map((x: any) => [x.tipo ?? x.escenario_tipo ?? x.nombre, x.parametros ?? x.params ?? {}])
      );
    }
    return {
      id: c.id,
      nombre: c.nombre ?? c.titulo ?? `Caso ${c.id}`,
      descripcion: c.descripcion,
      escenarios: esc,
    } as Caso;
  });
}

function construirFilasGrafico(graficosRaw: any[]): FilaGrafico[] {
  if (!Array.isArray(graficosRaw) || graficosRaw.length === 0) return [];
  const g0 = graficosRaw[0];
  const series: any[] = g0.series ?? [];
  if (series.length === 0) return [];

  const mapaX = new Map<number, FilaGrafico>();
  for (const s of series) {
    const esRef = /anal[ií]tica|referencia/i.test(String(s.nombre));
    const clave = esRef ? "referencia" : String(s.nombre);
    const xs: number[] = s.x ?? [];
    const ys: number[] = s.y ?? [];
    xs.forEach((xVal, i) => {
      const xRound = Number(xVal.toFixed(6));
      const fila = mapaX.get(xRound) ?? { x: xRound, referencia: null };
      fila[clave] = ys[i] ?? null;
      mapaX.set(xRound, fila);
    });
  }
  return Array.from(mapaX.values()).sort((a, b) => (a.x ?? 0) - (b.x ?? 0));
}

function construirConvergencia(ejecuciones: any[]): FilaGrafico[] {
  const mapaIter = new Map<number, FilaGrafico>();
  for (const ej of ejecuciones) {
    const iters: any[] = ej.iteraciones ?? ej.historial ?? [];
    if (iters.length <= 1) continue;
    for (const it of iters) {
      const num = Number(it.numero);
      const fila = mapaIter.get(num) ?? { x: num, referencia: null };
      const err = Number(it.error_abs ?? it.residual ?? 0);
      fila[ej.metodo] = err > 0 ? err : 1e-16;
      mapaIter.set(num, fila);
    }
  }
  return Array.from(mapaIter.values()).sort((a, b) => (a.x ?? 0) - (b.x ?? 0));
}

function formatearAproximacion(val: unknown): string | number {
  if (val === null || val === undefined) return "-";
  if (typeof val === "number") return val;
  if (typeof val === "string") return val;
  if (Array.isArray(val)) {
    const nums = val.slice(0, 4).map((v) => (typeof v === "number" ? Number(v.toPrecision(5)) : String(v)));
    return `[${nums.join(", ")}${val.length > 4 ? ", …" : ""}]`;
  }
  if (typeof val === "object") {
    const obj = val as Record<string, unknown>;
    if (typeof obj.referencia_valor === "number") return obj.referencia_valor;
    const entries = Object.entries(obj);
    return entries
      .slice(0, 4)
      .map(([k, v]) => `${k}=${typeof v === "number" ? Number(v.toPrecision(5)) : Array.isArray(v) ? `[${v.length} vals]` : String(v)}`)
      .join(", ");
  }
  return String(val);
}

function normalizarResultado(raw: any): SimulacionResultado {
  if (raw?.resultados_metodos && raw?.graficos?.solucion) {
    return raw as SimulacionResultado;
  }

  const ejecuciones: any[] = raw?.ejecuciones ?? [];
  const resultados_metodos: ResultadoMetodo[] = ejecuciones.map((ej) => {
    const res = ej.resumen ?? ej;
    const m = res.metricas ?? ej.metricas ?? ej;
    const iters: any[] = ej.iteraciones ?? ej.historial ?? [];
    const ultimaIter = iters.length > 0 ? iters[iters.length - 1] : {};

    return {
      metodo: ej.metodo,
      resultado: formatearAproximacion(res.valor ?? ej.valor ?? m.valor_escalar ?? ultimaIter.aproximacion ?? null),
      referencia: formatearAproximacion(m.referencia_valor ?? ej.referencia_valor ?? res.referencia ?? null),
      error_abs: Number(m.error_abs_final ?? m.error_abs ?? ultimaIter.error_abs ?? 0),
      error_rel: Number(m.error_rel_final ?? m.error_rel ?? ultimaIter.error_rel ?? 0),
      error_pct: Number(
        m.error_pct_final ??
          m.error_pct ??
          Number(m.error_rel_final ?? m.error_rel ?? ultimaIter.error_rel ?? 0) * 100
      ),
      residual: Number(m.residual_final ?? m.residual ?? ultimaIter.residual ?? 0),
      sensibilidad: Number(m.orden_observado ?? m.sensibilidad ?? 0),
      convergio: Boolean(ej.convergio ?? m.convergio),
      tiempo_ms: Number(ej.tiempo_ms ?? m.tiempo_ms ?? 0),
      historial: iters.map((it: any) => ({
        numero: Number(it.numero),
        aproximacion: formatearAproximacion(it.aproximacion),
        residual: Number(it.residual ?? 0),
        error_abs: Number(it.error_abs ?? 0),
        error_rel: Number(it.error_rel ?? 0),
      })),
    };
  });

  const solucion = construirFilasGrafico(raw?.analisis?.graficos ?? []);
  const convergencia = construirConvergencia(ejecuciones);

  const interpNum = ejecuciones
    .map((e) => e.resumen?.interpretacion_numerica ?? e.interpretacion_numerica)
    .filter(Boolean)
    .join(" | ");
  const interpProb = ejecuciones
    .map((e) => e.resumen?.interpretacion_problema ?? e.interpretacion_problema)
    .filter(Boolean)
    .join(" | ");

  return {
    simulacion_id: raw?.simulacion_id ?? raw?.simulacion?.id ?? 0,
    resultados_metodos,
    graficos: { solucion, convergencia },
    interpretacion_numerica: interpNum || "Simulación ejecutada correctamente.",
    interpretacion_problema: interpProb || "Análisis completado.",
  };
}

function normalizarGuardada(raw: any): SimulacionGuardada {
  const resultado = normalizarResultado(raw);
  const id = raw?.simulacion?.id ?? raw?.id ?? raw?.simulacion_id ?? resultado.simulacion_id;
  return {
    id,
    caso_id: raw?.caso?.id ?? raw?.caso_id ?? 1,
    escenario_tipo: raw?.escenario?.tipo ?? raw?.escenario_tipo ?? "NORMAL",
    usuario_equipo: raw?.simulacion?.usuario_equipo ?? raw?.usuario_equipo ?? "",
    parametros: raw?.escenario?.parametros ?? raw?.parametros ?? {},
    resultado: { ...resultado, simulacion_id: id },
  };
}
/* eslint-enable @typescript-eslint/no-explicit-any */

/* ───────────── API pública ───────────── */

export interface SimulateBody {
  caso_id: number;
  escenario_tipo: string;
  parametros: Params;
  usuario_equipo: string;
}

export const api = {
  getCases: () =>
    conRespaldo(async () => normalizarCasos(await http<unknown>("/api/cases")), () => mock.casos()),

  simulate: (body: SimulateBody) =>
    conRespaldo(
      async () =>
        normalizarResultado(
          await http<unknown>("/api/simulate", { method: "POST", body: JSON.stringify(body) }, 30000)
        ),
      () => mock.simular(body)
    ),

  listSimulations: () =>
    conRespaldo(
      async () => {
        const raw = await http<any>("/api/simulations"); // eslint-disable-line @typescript-eslint/no-explicit-any
        const lista: any[] = Array.isArray(raw) ? raw : (raw?.simulaciones ?? []);
        return lista.map((s) => ({
          id: s.id,
          fecha: s.fecha,
          caso_nombre: s.caso_nombre ?? s.caso ?? `Caso ${s.caso_id ?? ""}`,
          escenario_tipo: s.escenario_tipo ?? s.tipo ?? "NORMAL",
          usuario_equipo: s.usuario_equipo ?? "",
          estado: s.estado ?? "COMPLETADA",
        })) as SimulacionResumen[];
      },
      () => mock.listar()
    ),

  getSimulation: (id: number) =>
    conRespaldo(async () => normalizarGuardada(await http<unknown>(`/api/simulations/${id}`)), () => mock.obtener(id)),

  replay: (id: number) =>
    conRespaldo(
      () => http<ReplayResponse>(`/api/simulations/${id}/replay`, { method: "POST" }, 30000),
      () => mock.replay(id)
    ),
};