import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, FolderOpen, Loader2, RefreshCw, RotateCcw, XCircle } from "lucide-react";
import { api } from "../api";
import type { Carga, ReplayResponse, SimulacionResumen } from "../types";
import { TOLERANCIA_REPLAY, fmtNum } from "../utils";
import { Panel } from "./Resultados";

interface Veredicto extends ReplayResponse { id: number }

export default function Historial({ onAbrir }: { onAbrir: (casoId: number, carga: Carga) => void }) {
  const [lista, setLista] = useState<SimulacionResumen[]>([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState<string | null>(null); // "abrir-3" | "replay-3"
  const [veredicto, setVeredicto] = useState<Veredicto | null>(null);

  const cargar = useCallback(async () => {
    setCargando(true);
    setError(null);
    try {
      setLista(await api.listSimulations());
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo cargar el historial.");
    } finally {
      setCargando(false);
    }
  }, []);

  useEffect(() => {
    void cargar();
  }, [cargar]);

  const abrir = async (id: number) => {
    setOcupado(`abrir-${id}`);
    setError(null);
    try {
      const s = await api.getSimulation(id);
      onAbrir(s.caso_id, { escenario: s.escenario_tipo, parametros: s.parametros, equipo: s.usuario_equipo, resultado: s.resultado });
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo abrir la simulación.");
    } finally {
      setOcupado(null);
    }
  };

  const relanzar = async (id: number) => {
    setOcupado(`replay-${id}`);
    setError(null);
    setVeredicto(null);
    try {
      const r = await api.replay(id);
      setVeredicto({ ...r, id });
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo relanzar la simulación.");
    } finally {
      setOcupado(null);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-end justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">Historial de experimentos</h2>
          <p className="text-sm text-slate-500">Simulaciones guardadas y prueba de reproducibilidad.</p>
        </div>
        <button onClick={() => void cargar()} className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-50">
          <RefreshCw size={14} /> Actualizar
        </button>
      </div>

      {veredicto && (
        <div
          role="status"
          className={`flex items-start gap-3 rounded-lg border px-4 py-3 text-sm ${veredicto.coincide ? "border-emerald-300 bg-emerald-50 text-emerald-800" : "border-rose-300 bg-rose-50 text-rose-800"}`}
        >
          {veredicto.coincide ? <CheckCircle2 className="mt-0.5 shrink-0" size={18} /> : <XCircle className="mt-0.5 shrink-0" size={18} />}
          <div>
            <p className="font-semibold">
              Simulación #{veredicto.id}: {veredicto.coincide ? "los resultados COINCIDEN" : "los resultados NO coinciden"}
            </p>
            <p className="text-xs">
              Diferencia máxima: <span className="font-mono">{fmtNum(veredicto.diferencia_maxima)}</span> · tolerancia exigida:{" "}
              <span className="font-mono">{fmtNum(TOLERANCIA_REPLAY)}</span>
            </p>
          </div>
        </div>
      )}
      {error && <div className="rounded-lg border border-rose-300 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}

      <Panel titulo="Simulaciones guardadas" subtitulo={`${lista.length} registro(s)`}>
        {cargando ? (
          <p className="flex items-center gap-2 text-sm text-slate-500"><Loader2 size={16} className="animate-spin" /> Cargando…</p>
        ) : lista.length === 0 ? (
          <p className="py-8 text-center text-sm text-slate-500">Aún no hay simulaciones. Ejecuta una desde cualquier módulo.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[800px] text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
                  {["ID", "Fecha", "Caso", "Escenario", "Equipo", "Estado", "Acciones"].map((c) => (
                    <th key={c} className="px-2 py-2 font-medium">{c}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {lista.map((s) => (
                  <tr key={s.id} className="border-b border-slate-100">
                    <td className="px-2 py-2 font-mono text-xs">#{s.id}</td>
                    <td className="whitespace-nowrap px-2 py-2 text-xs">{new Date(s.fecha).toLocaleString()}</td>
                    <td className="px-2 py-2">{s.caso_nombre}</td>
                    <td className="px-2 py-2 text-xs font-semibold">{s.escenario_tipo.replace("_", " ")}</td>
                    <td className="px-2 py-2">{s.usuario_equipo}</td>
                    <td className="px-2 py-2"><span className="rounded bg-slate-100 px-2 py-0.5 text-xs">{s.estado}</span></td>
                    <td className="px-2 py-2">
                      <div className="flex gap-2">
                        <button
                          onClick={() => void abrir(s.id)}
                          disabled={ocupado !== null}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium hover:bg-slate-50 disabled:opacity-50"
                        >
                          {ocupado === `abrir-${s.id}` ? <Loader2 size={13} className="animate-spin" /> : <FolderOpen size={13} />} Abrir
                        </button>
                        <button
                          onClick={() => void relanzar(s.id)}
                          disabled={ocupado !== null}
                          className="inline-flex items-center gap-1 rounded-md bg-slate-900 px-2.5 py-1 text-xs font-medium text-white hover:bg-slate-700 disabled:opacity-50"
                        >
                          {ocupado === `replay-${s.id}` ? <Loader2 size={13} className="animate-spin" /> : <RotateCcw size={13} />} Relanzar y Verificar
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
}
