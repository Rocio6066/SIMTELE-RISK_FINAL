import { useMemo, useState } from "react";
import { ArrowLeft, Loader2, Play } from "lucide-react";
import { api } from "../api";
import type { ModuloCfg, ParamMeta } from "../modules";
import type { Caso, Carga, EscenarioTipo, ParamValue, Params, SimulacionResultado } from "../types";
import { Conclusiones, GraficoConvergencia, GraficoSolucion, InspectorIteraciones, Panel, TablaComparativa } from "./Resultados";

const ESCENARIOS: { tipo: EscenarioTipo; label: string; activo: string }[] = [
  { tipo: "NORMAL", label: "NORMAL", activo: "border-emerald-600 bg-emerald-600 text-white" },
  { tipo: "ESTRES", label: "ESTRÉS", activo: "border-amber-500 bg-amber-500 text-white" },
  { tipo: "MAL_CONDICIONADO", label: "MAL CONDICIONADO", activo: "border-rose-600 bg-rose-600 text-white" },
];

const aTextos = (p: Params): Record<string, string> =>
  Object.fromEntries(Object.entries(p).map(([k, v]) => [k, Array.isArray(v) ? v.join(", ") : String(v)]));

const aParams = (t: Record<string, string>, plantilla: Params): Params =>
  Object.fromEntries(
    Object.entries(t).map(([k, s]): [string, ParamValue] => {
      const base = plantilla[k];
      if (Array.isArray(base)) return [k, s.split(",").map((x) => Number(x.trim()))];
      if (typeof base === "number") return [k, Number(s)];
      return [k, s];
    }),
  );

function validar(texto: string, tipo: ParamValue | undefined, meta?: ParamMeta): string | null {
  if (texto.trim() === "") return "Campo obligatorio";
  if (Array.isArray(tipo)) {
    return texto.split(",").some((s) => !Number.isFinite(Number(s.trim()))) ? "Lista numérica separada por comas" : null;
  }
  if (typeof tipo === "number") {
    const n = Number(texto);
    if (!Number.isFinite(n)) return "Debe ser un número";
    if (meta?.entero && !Number.isInteger(n)) return "Debe ser un entero";
    if (meta?.min !== undefined && n < meta.min) return `Mínimo permitido: ${meta.min}`;
    if (meta?.max !== undefined && n > meta.max) return `Máximo permitido: ${meta.max}`;
  }
  return null;
}

interface Props {
  caso: Caso;
  modulo: ModuloCfg;
  carga?: Carga;
  onVolver: () => void;
}

export default function ModuleView({ caso, modulo, carga, onVolver }: Props) {
  const [esc, setEsc] = useState<string>(carga?.escenario ?? "NORMAL");
  const [valores, setValores] = useState<Record<string, string>>(() => aTextos(carga?.parametros ?? caso.escenarios.NORMAL ?? {}));
  const [equipo, setEquipo] = useState(carga?.equipo ?? "Equipo 1");
  const [res, setRes] = useState<SimulacionResultado | null>(carga?.resultado ?? null);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const plantilla = useMemo<Params>(() => ({ ...(caso.escenarios.NORMAL ?? {}), ...(caso.escenarios[esc] ?? {}), ...(carga?.parametros ?? {}) }), [caso, esc, carga]);

  const errores = useMemo(() => {
    const e: Record<string, string> = {};
    for (const [k, v] of Object.entries(valores)) {
      const m = validar(v, plantilla[k], modulo.params[k]);
      if (m) e[k] = m;
    }
    return e;
  }, [valores, plantilla, modulo]);

  const errorGlobal = useMemo(
    () => (Object.keys(errores).length ? null : (modulo.validar?.(aParams(valores, plantilla)) ?? null)),
    [errores, valores, plantilla, modulo],
  );
  const equipoInvalido = equipo.trim() === "";
  const bloqueado = Object.keys(errores).length > 0 || !!errorGlobal || equipoInvalido || cargando;

  const elegir = (t: EscenarioTipo) => {
    setEsc(t);
    setValores(aTextos(caso.escenarios[t] ?? {}));
    setError(null);
  };

  const ejecutar = async () => {
    setCargando(true);
    setError(null);
    try {
      const r = await api.simulate({ caso_id: caso.id, escenario_tipo: esc, parametros: aParams(valores, plantilla), usuario_equipo: equipo.trim() });
      setRes(r);
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo ejecutar la simulación.");
    } finally {
      setCargando(false);
    }
  };

  const Icono = modulo.icono;

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <button onClick={onVolver} className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-600 hover:bg-slate-50">
          <ArrowLeft size={14} /> Inicio
        </button>
        <span className={`flex h-9 w-9 items-center justify-center rounded-lg ${modulo.acento.caja}`}><Icono size={20} /></span>
        <div>
          <h2 className="text-lg font-semibold text-slate-900">Módulo {modulo.id}: {modulo.titulo}</h2>
          <p className="text-xs text-slate-500">{modulo.resumen}</p>
        </div>
        {carga && <span className="ml-auto rounded bg-slate-200 px-2 py-1 text-xs text-slate-700">Simulación #{carga.resultado.simulacion_id} cargada del historial</span>}
      </div>

      <div className="grid gap-4 lg:grid-cols-[380px_1fr]">
        {/* ───── Panel izquierdo ───── */}
        <aside className="space-y-4">
          <Panel titulo="Ecuaciones del módulo">
            <ul className="space-y-3">
              {modulo.ecuaciones.map((q) => (
                <li key={q.titulo}>
                  <p className="text-xs font-medium text-slate-500">{q.titulo}</p>
                  <code className="mt-1 block overflow-x-auto rounded-md bg-slate-900 px-3 py-2 text-xs text-emerald-300">{q.formula}</code>
                </li>
              ))}
            </ul>
          </Panel>

          <Panel titulo="Escenario y parámetros">
            <div className="mb-4 grid grid-cols-3 gap-2">
              {ESCENARIOS.map((s) => (
                <button
                  key={s.tipo}
                  onClick={() => elegir(s.tipo)}
                  className={`rounded-md border px-1 py-2 text-[11px] font-semibold leading-tight ${esc === s.tipo ? s.activo : "border-slate-300 bg-white text-slate-600 hover:bg-slate-50"}`}
                >
                  {s.label}
                </button>
              ))}
            </div>

            <div className="space-y-3">
              <div>
                <label className="text-xs font-medium text-slate-600">Equipo / usuario</label>
                <input
                  value={equipo}
                  onChange={(e) => setEquipo(e.target.value)}
                  className={`mt-1 w-full rounded-md border px-2.5 py-1.5 text-sm ${equipoInvalido ? "border-rose-400" : "border-slate-300"}`}
                />
                {equipoInvalido && <p className="mt-0.5 text-xs text-rose-600">Campo obligatorio</p>}
              </div>

              {Object.keys(valores).map((k) => (
                <div key={k}>
                  <label htmlFor={`p-${k}`} className="text-xs font-medium text-slate-600">{modulo.params[k]?.label ?? k}</label>
                  <input
                    id={`p-${k}`}
                    inputMode="decimal"
                    value={valores[k]}
                    onChange={(e) => setValores((v) => ({ ...v, [k]: e.target.value }))}
                    className={`mt-1 w-full rounded-md border px-2.5 py-1.5 font-mono text-sm ${errores[k] ? "border-rose-400 bg-rose-50" : "border-slate-300"}`}
                  />
                  {errores[k] && <p className="mt-0.5 text-xs text-rose-600">{errores[k]}</p>}
                </div>
              ))}
              {errorGlobal && <p className="rounded-md bg-rose-50 px-3 py-2 text-xs text-rose-700">{errorGlobal}</p>}
            </div>

            <button
              onClick={ejecutar}
              disabled={bloqueado}
              className="mt-4 flex w-full items-center justify-center gap-2 rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-40"
            >
              {cargando ? <Loader2 size={16} className="animate-spin" /> : <Play size={16} />}
              Ejecutar y Guardar Simulación
            </button>
          </Panel>
        </aside>

        {/* ───── Panel derecho ───── */}
        <div className="min-w-0 space-y-4">
          {error && <div className="rounded-lg border border-rose-300 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}
          {!res && !error && (
            <div className="flex h-64 items-center justify-center rounded-xl border-2 border-dashed border-slate-300 text-sm text-slate-500">
              Elige un escenario y pulsa «Ejecutar y Guardar Simulación» para ver los resultados.
            </div>
          )}
          {res && (
            <>
              <p className="text-xs text-slate-500">Simulación guardada con ID <b>#{res.simulacion_id}</b></p>
              <TablaComparativa res={res.resultados_metodos} />
              <div className="grid gap-4 xl:grid-cols-2">
                <GraficoSolucion filas={res.graficos.solucion} ejes={modulo.ejes} titulo={modulo.tituloGrafico} />
                <GraficoConvergencia res={res.resultados_metodos} />
              </div>
              <InspectorIteraciones res={res.resultados_metodos} />
            </>
          )}
        </div>
      </div>

      {res && <Conclusiones numerica={res.interpretacion_numerica} problema={res.interpretacion_problema} />}
    </div>
  );
}
