export type EscenarioTipo = "NORMAL" | "ESTRES" | "MAL_CONDICIONADO";
export type ParamValue = number | string | number[];
export type Params = Record<string, ParamValue>;

export interface Caso {
  id: number;
  nombre: string;
  descripcion?: string;
  escenarios: Record<string, Params>;
}

export interface Iteracion {
  numero: number;
  aproximacion: unknown;
  residual: number;
  error_abs: number;
  error_rel: number; // fracción (0.01 = 1 %)
}

export interface ResultadoMetodo {
  metodo: string;
  resultado: unknown;
  referencia: unknown;
  error_abs: number;
  error_rel: number;
  error_pct: number;
  residual: number;
  sensibilidad: number;
  convergio: boolean;
  tiempo_ms: number;
  historial: Iteracion[];
}

/** Fila de gráfico: { x, referencia, <Método>: y, ... } */
export type FilaGrafico = Record<string, number | null>;

export interface SimulacionResultado {
  simulacion_id: number;
  resultados_metodos: ResultadoMetodo[];
  graficos: { solucion: FilaGrafico[]; convergencia: FilaGrafico[] };
  interpretacion_numerica: string;
  interpretacion_problema: string;
}

export interface SimulacionResumen {
  id: number;
  fecha: string;
  caso_nombre: string;
  escenario_tipo: string;
  usuario_equipo: string;
  estado: string;
}

export interface SimulacionGuardada {
  id: number;
  caso_id: number;
  escenario_tipo: string;
  usuario_equipo: string;
  parametros: Params;
  resultado: SimulacionResultado;
}

export interface ReplayResponse {
  coincide: boolean;
  diferencia_maxima: number;
  simulacion: unknown;
}

export interface Carga {
  escenario: string;
  parametros: Params;
  equipo: string;
  resultado: SimulacionResultado;
}

export type Vista =
  | { tipo: "inicio" }
  | { tipo: "historial" }
  | { tipo: "modulo"; casoId: number; carga?: Carga; nonce: number };
