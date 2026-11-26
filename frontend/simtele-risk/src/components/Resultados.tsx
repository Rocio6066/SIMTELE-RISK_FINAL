import { useMemo, useState, type ReactNode } from "react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { CheckCircle2, Gauge, Sigma, XCircle } from "lucide-react";
import type { FilaGrafico, ResultadoMetodo } from "../types";
import { colorMetodo, construirConvergencia, fmtNum, fmtVal, type Metrica } from "../utils";

export function Panel({ titulo, subtitulo, children, derecha }: { titulo: string; subtitulo?: string; children: ReactNode; derecha?: ReactNode }) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-4 py-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-800">{titulo}</h3>
          {subtitulo && <p className="text-xs text-slate-500">{subtitulo}</p>}
        </div>
        {derecha}
      </header>
      <div className="p-4">{children}</div>
    </section>
  );
}

/* ───────────── Tabla comparativa ───────────── */

export function TablaComparativa({ res }: { res: ResultadoMetodo[] }) {
  const mejor = useMemo(() => {
    const ok = res.filter((r) => r.convergio && Number.isFinite(r.error_abs));
    return ok.length ? ok.reduce((a, b) => (b.error_abs < a.error_abs ? b : a)).metodo : null;
  }, [res]);

  const cols = ["Método", "Valor aproximado", "Referencia", "Error absoluto", "Error relativo (%)", "Residual", "Sensibilidad (+1%)", "Tiempo (ms)", "Estado"];
  return (
    <Panel titulo="Tabla comparativa" subtitulo="Todos los métodos ejecutados con los mismos parámetros">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[820px] text-left text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
              {cols.map((c) => (
                <th key={c} className="whitespace-nowrap px-2 py-2 font-medium">{c}</th>
              ))}
            </tr>
          </thead>
          <tbody className="font-mono text-xs">
            {res.map((r, i) => (
              <tr key={r.metodo} className={`border-b border-slate-100 ${r.metodo === mejor ? "bg-emerald-50/60" : ""}`}>
                <td className="whitespace-nowrap px-2 py-2 font-sans text-sm font-medium text-slate-800">
                  <span className="mr-2 inline-block h-2.5 w-2.5 rounded-full" style={{ background: colorMetodo(i) }} />
                  {r.metodo}
                  {r.metodo === mejor && <span className="ml-2 rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-700">MEJOR</span>}
                </td>
                <td className="px-2 py-2">{fmtVal(r.resultado)}</td>
                <td className="px-2 py-2">{fmtVal(r.referencia)}</td>
                <td className="px-2 py-2">{fmtNum(r.error_abs)}</td>
                <td className="px-2 py-2">{fmtNum(r.error_pct)}</td>
                <td className="px-2 py-2">{fmtNum(r.residual)}</td>
                <td className="px-2 py-2">{fmtNum(r.sensibilidad)}</td>
                <td className="px-2 py-2">{fmtNum(r.tiempo_ms, 3)}</td>
                <td className="px-2 py-2 font-sans">
                  {r.convergio ? (
                    <span className="inline-flex items-center gap-1 text-emerald-700"><CheckCircle2 size={14} /> Converge</span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-rose-600"><XCircle size={14} /> No converge</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}

/* ───────────── Gráfico 1: solución ───────────── */

export function GraficoSolucion({ filas, ejes, titulo }: { filas: FilaGrafico[]; ejes: { x: string; y: string }; titulo: string }) {
  const claves = useMemo(() => {
    const s = new Set<string>();
    filas.forEach((f) => Object.keys(f).forEach((k) => k !== "x" && s.add(k)));
    return [...s].sort((a, b) => (a === "referencia" ? -1 : b === "referencia" ? 1 : 0));
  }, [filas]);

  const dominioY = useMemo(() => {
    const v = filas.map((f) => f.referencia).filter((n): n is number => typeof n === "number" && Number.isFinite(n));
    if (!v.length) return ["auto", "auto"] as [string, string];
    const lo = Math.min(...v);
    const hi = Math.max(...v);
    const pad = (hi - lo || Math.abs(hi) || 1) * 0.6;
    return [lo - pad, hi + pad] as [number, number];
  }, [filas]);

  return (
    <Panel titulo={titulo} subtitulo="Escala ajustada a la referencia: un método divergente sale del gráfico">
      <div className="h-80">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={filas} margin={{ top: 8, right: 16, bottom: 16, left: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis dataKey="x" type="number" domain={["dataMin", "dataMax"]} tickFormatter={(v) => fmtNum(v, 3)} label={{ value: ejes.x, position: "insideBottom", offset: -8, fontSize: 12 }} />
            <YAxis domain={dominioY} allowDataOverflow tickFormatter={(v) => fmtNum(v, 3)} width={64} label={{ value: ejes.y, angle: -90, position: "insideLeft", fontSize: 12 }} />
            <Tooltip formatter={(v: unknown) => fmtVal(v)} labelFormatter={(l: unknown) => `${ejes.x}: ${fmtVal(l)}`} />
            <Legend verticalAlign="top" height={32} />
            {claves.map((k, i) => {
              const esRef = k === "referencia";
              const cuenta = filas.filter((f) => typeof f[k] === "number").length;
              const puntos = k === "Sensores" || (!esRef && cuenta <= 6);
              const color = esRef ? "#0f172a" : k === "Sensores" ? "#64748b" : colorMetodo(i - 1);
              return (
                <Line
                  key={k}
                  dataKey={k}
                  name={esRef ? "Referencia" : k}
                  type="monotone"
                  stroke={puntos ? "transparent" : color}
                  strokeWidth={esRef ? 3 : 1.75}
                  strokeDasharray={esRef ? undefined : "6 3"}
                  dot={puntos ? { r: 4, fill: color, stroke: color } : false}
                  connectNulls={!puntos}
                  isAnimationActive={false}
                />
              );
            })}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </Panel>
  );
}

/* ───────────── Gráfico 2: convergencia ───────────── */

export function GraficoConvergencia({ res }: { res: ResultadoMetodo[] }) {
  const [metrica, setMetrica] = useState<Metrica>("error");
  const [log, setLog] = useState(true);

  const data = useMemo(
    () =>
      construirConvergencia(res).map((f) => {
        if (!log) return f;
        const g: FilaGrafico = { ...f };
        for (const k of Object.keys(g)) if (k !== "iteracion" && g[k] !== null) g[k] = Math.max(g[k] as number, 1e-16);
        return g;
      }),
    [res, log],
  );

  const boton = (activo: boolean) =>
    `rounded-md border px-2.5 py-1 text-xs font-medium ${activo ? "border-slate-800 bg-slate-800 text-white" : "border-slate-300 bg-white text-slate-600 hover:bg-slate-50"}`;

  return (
    <Panel
      titulo="Convergencia"
      subtitulo="Error / residual frente al número de iteración"
      derecha={
        <div className="flex flex-wrap items-center gap-2">
          <button className={boton(metrica === "error")} onClick={() => setMetrica("error")}>Error absoluto</button>
          <button className={boton(metrica === "residual")} onClick={() => setMetrica("residual")}>Residual</button>
          <label className="ml-1 flex items-center gap-1 text-xs text-slate-600">
            <input type="checkbox" checked={log} onChange={(e) => setLog(e.target.checked)} /> Escala log
          </label>
        </div>
      }
    >
      <div className="h-80">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 8, right: 16, bottom: 16, left: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis dataKey="iteracion" type="number" domain={["dataMin", "dataMax"]} allowDecimals={false} label={{ value: "Iteración", position: "insideBottom", offset: -8, fontSize: 12 }} />
            <YAxis scale={log ? "log" : "auto"} domain={log ? ["auto", "auto"] : [0, "auto"]} allowDataOverflow tickFormatter={(v) => fmtNum(v, 2)} width={64} />
            <Tooltip formatter={(v: unknown) => fmtNum(v)} labelFormatter={(l: unknown) => `Iteración ${fmtVal(l)}`} />
            <Legend verticalAlign="top" height={32} />
            {res.map((r, i) => (
              <Line
                key={r.metodo}
                dataKey={`${r.metodo}__${metrica}`}
                name={r.metodo}
                type="monotone"
                stroke={colorMetodo(i)}
                strokeWidth={2}
                dot={r.historial.length <= 40 ? { r: 3 } : false}
                connectNulls={false}
                isAnimationActive={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </Panel>
  );
}

/* ───────────── Inspector de iteraciones ───────────── */

export function InspectorIteraciones({ res }: { res: ResultadoMetodo[] }) {
  const [idx, setIdx] = useState(0);
  const r = res[Math.min(idx, res.length - 1)];
  if (!r) return null;
  return (
    <Panel titulo="Inspector de iteraciones" subtitulo="Tabla paso a paso por método">
      <div className="mb-3 flex flex-wrap gap-2">
        {res.map((m, i) => (
          <button
            key={m.metodo}
            onClick={() => setIdx(i)}
            className={`rounded-md border px-3 py-1.5 text-xs font-medium ${i === idx ? "border-transparent text-white" : "border-slate-300 bg-white text-slate-600 hover:bg-slate-50"}`}
            style={i === idx ? { background: colorMetodo(i) } : undefined}
          >
            {m.metodo}
          </button>
        ))}
      </div>
      <p className="mb-2 text-xs text-slate-500">{r.historial.length} iteraciones · {r.convergio ? "convergió" : "no convergió"}</p>
      <div className="max-h-72 overflow-auto rounded-lg border border-slate-200">
        <table className="w-full min-w-[560px] text-left text-xs">
          <thead className="sticky top-0 bg-slate-50 text-slate-500">
            <tr>
              {["Iteración", "Aproximación", "Residual", "Error abs", "Error relativo %"].map((c) => (
                <th key={c} className="whitespace-nowrap px-3 py-2 font-medium">{c}</th>
              ))}
            </tr>
          </thead>
          <tbody className="font-mono">
            {r.historial.map((h) => (
              <tr key={h.numero} className="border-t border-slate-100">
                <td className="px-3 py-1.5">{h.numero}</td>
                <td className="px-3 py-1.5">{fmtVal(h.aproximacion)}</td>
                <td className="px-3 py-1.5">{fmtNum(h.residual)}</td>
                <td className="px-3 py-1.5">{fmtNum(h.error_abs)}</td>
                <td className="px-3 py-1.5">{fmtNum(h.error_rel * 100)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}

/* ───────────── Doble conclusión ───────────── */

export function Conclusiones({ numerica, problema }: { numerica: string; problema: string }) {
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <article className="rounded-xl border border-indigo-200 border-l-4 border-l-indigo-500 bg-indigo-50 p-5">
        <div className="mb-2 flex items-center gap-2 text-indigo-700">
          <Sigma size={20} />
          <h3 className="font-semibold">Conclusión numérica</h3>
        </div>
        <p className="mb-2 text-xs text-indigo-600">Estabilidad, convergencia y condicionamiento</p>
        <p className="whitespace-pre-line text-sm leading-relaxed text-slate-700">{numerica}</p>
      </article>
      <article className="rounded-xl border border-amber-200 border-l-4 border-l-amber-500 bg-amber-50 p-5">
        <div className="mb-2 flex items-center gap-2 text-amber-700">
          <Gauge size={20} />
          <h3 className="font-semibold">Conclusión del problema</h3>
        </div>
        <p className="mb-2 text-xs text-amber-600">Impacto operativo en el teleférico</p>
        <p className="whitespace-pre-line text-sm leading-relaxed text-slate-700">{problema}</p>
      </article>
    </div>
  );
}
