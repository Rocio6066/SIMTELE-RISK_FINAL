import { Radio, Siren, Wind, Wrench, type LucideIcon } from "lucide-react";
import type { Params } from "./types";

export interface ParamMeta {
  label: string;
  min?: number;
  max?: number;
  entero?: boolean;
}

export interface ModuloCfg {
  id: number;
  titulo: string;
  resumen: string;
  icono: LucideIcon;
  acento: { caja: string; texto: string; borde: string };
  metodos: string[];
  ecuaciones: { titulo: string; formula: string }[];
  params: Record<string, ParamMeta>;
  sensParam: string;
  ejes: { x: string; y: string };
  tituloGrafico: string;
  validar?: (p: Params) => string | null;
}

export const MODULOS: ModuloCfg[] = [
  {
    id: 1,
    titulo: "Detención de Emergencia",
    resumen: "Tiempo de frenado de la cabina resolviendo f(t) = 0 con métodos de raíces.",
    icono: Siren,
    acento: { caja: "bg-rose-100 text-rose-600", texto: "text-rose-600", borde: "hover:border-rose-400" },
    metodos: ["Bisección", "Newton-Raphson", "Secante"],
    ecuaciones: [
      { titulo: "Modelo de frenado", formula: "f(t) = c₃·t³ + c₂·t² + c₁·t − v₀ = 0" },
      { titulo: "Newton-Raphson", formula: "tₙ₊₁ = tₙ − f(tₙ) / f′(tₙ)" },
      { titulo: "Bisección", formula: "c = (a + b)/2, conservar el subintervalo con cambio de signo" },
      { titulo: "Secante", formula: "tₙ₊₁ = tₙ − f(tₙ)(tₙ − tₙ₋₁) / (f(tₙ) − f(tₙ₋₁))" },
    ],
    params: {
      c3: { label: "Coeficiente cúbico c₃" },
      c2: { label: "Coeficiente cuadrático c₂" },
      c1: { label: "Coeficiente lineal c₁" },
      v0: { label: "Velocidad inicial v₀" },
      a: { label: "Extremo izquierdo a (s)", min: 0 },
      b: { label: "Extremo derecho b (s)", min: 0.1 },
      tol: { label: "Tolerancia", min: 1e-14, max: 1e-2 },
      max_iter: { label: "Máx. iteraciones", min: 1, max: 500, entero: true },
    },
    sensParam: "v0",
    ejes: { x: "t (s)", y: "f(t)" },
    tituloGrafico: "f(t) y raíces encontradas",
    validar: (p) => (Number(p.a) >= Number(p.b) ? "El extremo a debe ser menor que b." : null),
  },
  {
    id: 2,
    titulo: "Deterioro Mecánico",
    resumen: "Distribución de tensiones en cables con deterioro: sistema lineal A·x = b.",
    icono: Wrench,
    acento: { caja: "bg-amber-100 text-amber-600", texto: "text-amber-600", borde: "hover:border-amber-400" },
    metodos: ["Jacobi", "Gauss-Seidel", "SOR"],
    ecuaciones: [
      { titulo: "Equilibrio de tensiones", formula: "A·x = b, Aᵢᵢ = k, Aᵢ,ᵢ±₁ = −c, A₄₄ = k·(1 − δ)" },
      { titulo: "Jacobi", formula: "xᵢ⁽ᵏ⁺¹⁾ = (bᵢ − Σⱼ≠ᵢ aᵢⱼ·xⱼ⁽ᵏ⁾) / aᵢᵢ" },
      { titulo: "Gauss-Seidel", formula: "usa xⱼ⁽ᵏ⁺¹⁾ ya actualizados para j < i" },
      { titulo: "SOR", formula: "xᵢ⁽ᵏ⁺¹⁾ = (1 − ω)·xᵢ⁽ᵏ⁾ + ω·xᵢ^GS" },
    ],
    params: {
      diag: { label: "Rigidez base k", min: 0.1, max: 100 },
      off: { label: "Acoplamiento c", min: 0, max: 50 },
      deterioro: { label: "Deterioro δ del cable 4 (0–0.99)", min: 0, max: 0.99 },
      carga: { label: "Carga b", min: 0 },
      omega: { label: "Factor SOR ω (0–2)", min: 0.1, max: 1.99 },
      tol: { label: "Tolerancia (residual)", min: 1e-14, max: 1e-2 },
      max_iter: { label: "Máx. iteraciones", min: 1, max: 1000, entero: true },
    },
    sensParam: "deterioro",
    ejes: { x: "Cable i", y: "Tensión xᵢ" },
    tituloGrafico: "Tensión por cable: métodos vs. referencia",
  },
  {
    id: 3,
    titulo: "Oscilaciones por Viento",
    resumen: "Respuesta dinámica de la cabina ante el viento: EDO de segundo orden.",
    icono: Wind,
    acento: { caja: "bg-sky-100 text-sky-600", texto: "text-sky-600", borde: "hover:border-sky-400" },
    metodos: ["Euler", "Heun (RK2)", "Runge-Kutta 4"],
    ecuaciones: [
      { titulo: "Modelo", formula: "m·x″ + c·x′ + k·x = F₀·sin(Ω·t)" },
      { titulo: "Euler", formula: "yₙ₊₁ = yₙ + h·f(tₙ, yₙ)" },
      { titulo: "Heun (RK2)", formula: "yₙ₊₁ = yₙ + h/2·[f(tₙ,yₙ) + f(tₙ₊₁, yₙ + h·f(tₙ,yₙ))]" },
      { titulo: "Runge-Kutta 4", formula: "yₙ₊₁ = yₙ + h/6·(k₁ + 2k₂ + 2k₃ + k₄)" },
    ],
    params: {
      m: { label: "Masa de la cabina m (kg)", min: 1 },
      c: { label: "Amortiguamiento c (N·s/m)", min: 0 },
      k: { label: "Rigidez k (N/m)", min: 1 },
      F0: { label: "Fuerza de viento F₀ (N)", min: 0 },
      Omega: { label: "Frecuencia del viento Ω (rad/s)", min: 0.01 },
      T: { label: "Tiempo total T (s)", min: 0.1, max: 100 },
      N: { label: "Número de pasos N", min: 5, max: 1000, entero: true },
    },
    sensParam: "Omega",
    ejes: { x: "t (s)", y: "x(t) (m)" },
    tituloGrafico: "Desplazamiento x(t): métodos vs. referencia",
  },
  {
    id: 4,
    titulo: "Reconstrucción de Sensores",
    resumen: "Reconstrucción de la señal de un sensor fallido mediante interpolación.",
    icono: Radio,
    acento: { caja: "bg-emerald-100 text-emerald-600", texto: "text-emerald-600", borde: "hover:border-emerald-400" },
    metodos: ["Lagrange", "Spline cúbico natural", "Lineal por tramos"],
    ecuaciones: [
      { titulo: "Señal real", formula: "y(x) = 1 / (1 + a·x²) + ruido, x ∈ [−1, 1]" },
      { titulo: "Lagrange", formula: "P(x) = Σ yᵢ · Π(j≠i) (x − xⱼ)/(xᵢ − xⱼ)" },
      { titulo: "Spline cúbico natural", formula: "Sᵢ de grado 3, C², con S″(x₀) = S″(xₙ) = 0" },
      { titulo: "Lineal por tramos", formula: "P(x) = yᵢ + (x − xᵢ)·(yᵢ₊₁ − yᵢ)/(xᵢ₊₁ − xᵢ)" },
    ],
    params: {
      a: { label: "Agudeza de la señal a", min: 0.1, max: 100 },
      n: { label: "Número de sensores (nodos)", min: 3, max: 30, entero: true },
      ruido: { label: "Amplitud de ruido", min: 0, max: 0.5 },
      xstar: { label: "Punto a reconstruir x*", min: -1, max: 1 },
    },
    sensParam: "ruido",
    ejes: { x: "x", y: "y(x)" },
    tituloGrafico: "Señal reconstruida vs. referencia",
  },
];

export const moduloPorId = (id: number) => MODULOS.find((m) => m.id === id);
