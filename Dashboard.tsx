import { ArrowRight } from "lucide-react";
import { MODULOS } from "../modules";
import type { Caso } from "../types";

export default function Dashboard({ casos, cargando, onAbrir }: { casos: Caso[]; cargando: boolean; onAbrir: (id: number) => void }) {
  return (
    <div>
      <h2 className="text-2xl font-bold text-slate-900">Módulos de simulación</h2>
      <p className="mb-6 mt-1 text-sm text-slate-500">
        Elige un caso de estudio. Cada módulo compara varios métodos numéricos en tres escenarios: normal, estrés y mal condicionado.
      </p>
      <div className="grid gap-5 sm:grid-cols-2">
        {MODULOS.map((m) => {
          const caso = casos.find((c) => c.id === m.id);
          const Icono = m.icono;
          return (
            <button
              key={m.id}
              disabled={!caso}
              onClick={() => onAbrir(m.id)}
              className={`group rounded-2xl border border-slate-200 bg-white p-6 text-left shadow-sm transition hover:-translate-y-0.5 hover:shadow-md disabled:cursor-wait disabled:opacity-60 ${m.acento.borde}`}
            >
              <div className="flex items-start justify-between">
                <span className={`flex h-12 w-12 items-center justify-center rounded-xl ${m.acento.caja}`}><Icono size={26} /></span>
                <span className="text-xs font-semibold text-slate-400">MÓDULO {m.id}</span>
              </div>
              <h3 className="mt-4 text-lg font-semibold text-slate-900">{m.titulo}</h3>
              <p className="mt-1 text-sm text-slate-600">{m.resumen}</p>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {m.metodos.map((x) => (
                  <span key={x} className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">{x}</span>
                ))}
              </div>
              <span className={`mt-4 inline-flex items-center gap-1 text-sm font-medium ${m.acento.texto}`}>
                {cargando && !caso ? "Cargando…" : "Abrir módulo"} <ArrowRight size={16} className="transition group-hover:translate-x-1" />
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
