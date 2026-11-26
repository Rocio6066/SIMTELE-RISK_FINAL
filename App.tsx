import { useCallback, useEffect, useState } from "react";
import { History, Home, Mountain, WifiOff } from "lucide-react";
import { api, onModoChange, reconectar } from "./api";
import Dashboard from "./components/Dashboard";
import Historial from "./components/Historial";
import ModuleView from "./components/ModuleView";
import { moduloPorId } from "./modules";
import type { Carga, Caso, Vista } from "./types";

export default function App() {
  const [vista, setVista] = useState<Vista>({ tipo: "inicio" });
  const [casos, setCasos] = useState<Caso[]>([]);
  const [cargando, setCargando] = useState(true);
  const [mock, setMock] = useState(false);

  useEffect(() => onModoChange(setMock), []);

  const cargarCasos = useCallback(async () => {
    setCargando(true);
    try {
      setCasos(await api.getCases());
    } catch {
      setCasos([]);
    } finally {
      setCargando(false);
    }
  }, []);

  useEffect(() => {
    void cargarCasos();
  }, [cargarCasos]);

  const reintentar = async () => {
    if (await reconectar()) await cargarCasos();
  };

  const abrirModulo = (casoId: number, carga?: Carga) => setVista({ tipo: "modulo", casoId, carga, nonce: Date.now() });

  const enInicio = vista.tipo === "inicio" || vista.tipo === "modulo";
  const navBtn = (activo: boolean) =>
    `inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition ${activo ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100"}`;

  const caso = vista.tipo === "modulo" ? casos.find((c) => c.id === vista.casoId) : undefined;
  const modulo = vista.tipo === "modulo" ? moduloPorId(vista.casoId) : undefined;

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-[1500px] flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <div className="flex items-center gap-2">
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-900 text-white"><Mountain size={20} /></span>
            <span className="text-lg font-extrabold tracking-tight text-slate-900">SIMTELE-RISK</span>
          </div>
          <span className="rounded-full border border-indigo-200 bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700">
            Entorno Académico - Datos Sintéticos
          </span>
          <nav className="ml-auto flex items-center gap-2">
            <button className={navBtn(enInicio)} onClick={() => setVista({ tipo: "inicio" })}>
              <Home size={16} /> Inicio (4 Módulos)
            </button>
            <button className={navBtn(vista.tipo === "historial")} onClick={() => setVista({ tipo: "historial" })}>
              <History size={16} /> Historial de Experimentos
            </button>
          </nav>
        </div>
        {mock && (
          <div className="flex items-center justify-center gap-3 bg-amber-100 px-4 py-1.5 text-xs text-amber-800">
            <WifiOff size={14} />
            Backend Flask no disponible: usando <b>modo respaldo (datos mock)</b>. El historial se guarda en este navegador.
            <button onClick={() => void reintentar()} className="rounded border border-amber-400 px-2 py-0.5 font-medium hover:bg-amber-200">
              Reintentar conexión
            </button>
          </div>
        )}
      </header>

      <main className="mx-auto max-w-[1500px] px-4 py-6">
        {vista.tipo === "inicio" && <Dashboard casos={casos} cargando={cargando} onAbrir={(id) => abrirModulo(id)} />}

        {vista.tipo === "modulo" &&
          (caso && modulo ? (
            <ModuleView key={`${vista.casoId}-${vista.nonce}`} caso={caso} modulo={modulo} carga={vista.carga} onVolver={() => setVista({ tipo: "inicio" })} />
          ) : (
            <p className="text-sm text-slate-500">{cargando ? "Cargando caso…" : "No se encontró el caso solicitado."}</p>
          ))}

        {vista.tipo === "historial" && <Historial onAbrir={(id, carga) => abrirModulo(id, carga)} />}
      </main>
    </div>
  );
}
