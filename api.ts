import * as mock from "./mock";
import type { Caso, Params, ReplayResponse, SimulacionGuardada, SimulacionResultado, SimulacionResumen } from "./types";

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

/** Si el backend no responde (red/timeout) pasa a mock; si responde con error HTTP, lo propaga. */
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

/* ───────────── Normalizadores (tolerantes a pequeñas variaciones del contrato) ───────────── */

/* eslint-disable @typescript-eslint/no-explicit-any */
function normalizarCasos(raw: any): Caso[] {
  const arr: any[] = Array.isArray(raw) ? raw : (raw?.casos ?? []);
  return arr.map((c) => {
    let esc = c.escenarios ?? {};
    if (Array.isArray(esc)) {
      esc = Object.fromEntries(esc.map((x: any) => [x.tipo ?? x.escenario_tipo ?? x.nombre, x.parametros ?? x.params ?? {}]));
    }
    return { id: c.id, nombre: c.nombre ?? c.titulo ?? `Caso ${c.id}`, descripcion: c.descripcion, escenarios: esc } as Caso;
  });
}

function normalizarGuardada(raw: any): SimulacionGuardada {
  const res = raw?.resultado ?? raw?.resultados ?? raw;
  if (!res?.resultados_metodos) throw new Error("La simulación guardada no contiene resultados.");
  const id = raw.id ?? raw.simulacion_id ?? res.simulacion_id;
  return {
    id,
    caso_id: raw.caso_id,
    escenario_tipo: raw.escenario_tipo,
    usuario_equipo: raw.usuario_equipo ?? "",
    parametros: raw.parametros ?? {},
    resultado: { ...res, simulacion_id: id },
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
      () => http<SimulacionResultado>("/api/simulate", { method: "POST", body: JSON.stringify(body) }, 30000),
      () => mock.simular(body),
    ),

  listSimulations: () =>
    conRespaldo(
      async () => {
        const raw = await http<any>("/api/simulations"); // eslint-disable-line @typescript-eslint/no-explicit-any
        return (Array.isArray(raw) ? raw : (raw?.simulaciones ?? [])) as SimulacionResumen[];
      },
      () => mock.listar(),
    ),

  getSimulation: (id: number) =>
    conRespaldo(async () => normalizarGuardada(await http<unknown>(`/api/simulations/${id}`)), () => mock.obtener(id)),

  replay: (id: number) =>
    conRespaldo(
      () => http<ReplayResponse>(`/api/simulations/${id}/replay`, { method: "POST" }, 30000),
      () => mock.replay(id),
    ),
};
