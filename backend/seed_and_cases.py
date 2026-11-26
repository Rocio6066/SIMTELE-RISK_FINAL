"""
SIMTELE-RISK :: seed_and_cases.py
  * Crea simtele_risk.db ejecutando schema.sql
  * Precarga 4 casos de estudio x 3 escenarios sintéticos (NORMAL, ESTRES, MAL_CONDICIONADO)
  * Orquestador: ejecuta los métodos de cada caso, calcula errores, sensibilidad (+1 %),
    datos para gráficos y redacta conclusiones numéricas y del problema.
  * Persistencia / carga / replay sobre SQLite.

Uso:  python seed_and_cases.py [--reset] [--demo]
"""
import os
import sys
import json
import math
import copy
import sqlite3
import argparse

import numpy as np

from error_analysis import ErrorAnalyzer as EA
import numerical_methods as nm

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "simtele_risk.db")
SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql")
TIPOS = ["NORMAL", "ESTRES", "MAL_CONDICIONADO"]
MAX_COSTO = 200000  # tope de pasos / subintervalos por ejecución


# =====================================================================
# Utilidades JSON / formato
# =====================================================================
def clean(o):
    """Convierte a tipos JSON puros; NaN/inf -> None."""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, np.ndarray):
        return clean(o.tolist())
    if isinstance(o, (np.floating, float)):
        v = float(o)
        return v if math.isfinite(v) else None
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def jdump(o):
    return json.dumps(clean(o), ensure_ascii=False)


def jload(s):
    return None if s is None else json.loads(s)


def flatten(o):
    """Aplana estructuras anidadas (listas/dicts) a un vector float; None -> nan."""
    if o is None:
        return np.array([np.nan])
    if isinstance(o, dict):
        parts = [flatten(o[k]) for k in sorted(o)]
        return np.concatenate(parts) if parts else np.array([])
    if isinstance(o, (list, tuple)):
        parts = [flatten(v) for v in o]
        return np.concatenate(parts) if parts else np.array([])
    return np.array([float(o)])


def diff_rel(new, old):
    """||new-old|| / max(1,||old||), tratando NaN en la misma posición como iguales."""
    a, b = flatten(new), flatten(old)
    if a.shape != b.shape:
        return float("inf")
    na, nb = np.isnan(a), np.isnan(b)
    if np.any(na != nb):
        return float("inf")
    a, b = a[~na], b[~nb]
    if a.size == 0:
        return 0.0
    return float(np.linalg.norm(a - b) / max(1.0, np.linalg.norm(b)))


def g(x, f=".3e"):
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "n/d"
    return format(x, f)


# =====================================================================
# Base de datos
# =====================================================================
def get_conn(path=None):
    conn = sqlite3.connect(path or DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(reset=False, path=None):
    """Crea la BD con schema.sql y precarga casos/escenarios (idempotente)."""
    path = path or DB_PATH
    if reset and os.path.exists(path):
        os.remove(path)
    conn = get_conn(path)
    with open(SCHEMA_PATH, "r", encoding="utf-8") as fh:
        conn.executescript(fh.read())
    seed_cases(conn)
    conn.commit()
    return conn


def seed_cases(conn):
    for cdef in build_case_defs():
        row = conn.execute("SELECT id FROM caso_estudio WHERE nombre=?", (cdef["nombre"],)).fetchone()
        if row:
            caso_id = row["id"]
        else:
            cur = conn.execute(
                "INSERT INTO caso_estudio(nombre, modelo_version, descripcion) VALUES (?,?,?)",
                (cdef["nombre"], cdef["modelo_version"], cdef["descripcion"]))
            caso_id = cur.lastrowid
        for tipo in TIPOS:
            params = cdef["escenarios"][tipo]
            params["caso_key"] = cdef["key"]
            exists = conn.execute("SELECT id FROM escenario WHERE caso_id=? AND tipo=?",
                                  (caso_id, tipo)).fetchone()
            if not exists:
                conn.execute(
                    "INSERT INTO escenario(caso_id, tipo, parametros_json, fuente_datos) VALUES (?,?,?,?)",
                    (caso_id, tipo, jdump(params), params.get("fuente_datos", "sintetico")))


# =====================================================================
# Definición de casos y escenarios sintéticos
# =====================================================================
def _c1_tstop(p):
    return math.log(1.0 + p["k"] * p["v0"] / p["a"]) / p["k"]


def _wear_true(p):
    return lambda t: p["w0"] + p["a"] * (np.asarray(t, float) / p["T"]) ** p["p"]


def _wear_data(p, seed):
    rng = np.random.default_rng(seed)
    xn = np.linspace(0.0, p["T"], p["n_nodos"])
    yn = _wear_true(p)(xn) + p["sigma"] * rng.standard_normal(xn.size)
    xe = np.array([0.12, 0.33, 0.57, 0.78, 0.93]) * p["T"]
    p["x_nodes"], p["y_nodes"], p["x_eval"] = xn.tolist(), yn.tolist(), xe.tolist()
    p["seed"] = seed
    return p


def _sensor_true(p):
    return lambda x: (p["base"] + p["amp"] / (1.0 + ((np.asarray(x, float) - p["c"]) / p["w"]) ** 2)
                      + p["drift"] * np.asarray(x, float) / p["L"])


def _sensor_data(p, seed):
    rng = np.random.default_rng(seed)
    xn = np.linspace(0.0, p["L"], p["n_nodos"])
    yn = _sensor_true(p)(xn) + p["sigma"] * rng.standard_normal(xn.size)
    xe = np.linspace(0.05, 0.95, 9) * p["L"] + 0.013 * p["L"]
    p["x_nodes"], p["y_nodes"], p["x_eval"] = xn.tolist(), yn.tolist(), xe.tolist()
    p["seed"] = seed
    return p


def build_case_defs():
    # ---- Caso 1: detención de emergencia ----------------------------
    c1 = {}
    for tipo, d, desc in [
        ("NORMAL", dict(v0=5.0, a=1.2, k=0.05, d_max=15.0),
         "Frenado de emergencia con freno de servicio en buen estado."),
        ("ESTRES", dict(v0=6.0, a=0.9, k=0.03, d_max=15.0),
         "Mayor velocidad de línea y freno degradado (desgaste de zapatas)."),
        ("MAL_CONDICIONADO", dict(v0=6.0, a=0.001, k=0.05, d_max=15.0),
         "Freno casi inoperante: f'(t*) = -a ~ 0, raíz de parada muy mal condicionada."),
    ]:
        d["t_final"] = _c1_tstop(d)
        d["descripcion_escenario"] = desc
        d["fuente_datos"] = "sintetico: modelo analitico de frenado v' = -a - k v"
        c1[tipo] = d

    # ---- Caso 2: deterioro mecánico ---------------------------------
    c2 = {}
    for tipo, d, seed, desc in [
        ("NORMAL", dict(k=[120.0] * 6, F=[2.0, 4.0, 6.0, 4.0, 2.0], u_lim=0.50,
                        w0=0.1, a=2.0, p=1.5, T=8000.0, n_nodos=6, sigma=0.0, w_lim=3.0),
         11, "Cadena de apoyos con rigidez nominal y desgaste de cable regular."),
        ("ESTRES", dict(k=[120.0, 120.0, 40.0, 120.0, 120.0, 120.0], F=[3.0, 6.0, 9.0, 6.0, 3.0], u_lim=0.50,
                        w0=0.1, a=3.2, p=1.8, T=8000.0, n_nodos=7, sigma=0.03, w_lim=3.0),
         22, "Un apoyo degradado al 33 % y sobrecarga del 50 %; desgaste acelerado."),
        ("MAL_CONDICIONADO", dict(k=[2000.0, 2000.0, 0.01, 2000.0, 2000.0, 0.005], F=[2.0, 4.0, 6.0, 4.0, 2.0],
                                  u_lim=0.50, w0=0.1, a=3.2, p=1.8, T=8000.0, n_nodos=14, sigma=0.08,
                                  w_lim=3.0),
         33, "Rigideces con contraste de 5 órdenes de magnitud (casi singular) y 14 mediciones ruidosas."),
    ]:
        d["descripcion_escenario"] = desc
        d["fuente_datos"] = "sintetico: cadena de resortes K u = F + curva de desgaste w(t) con ruido gaussiano"
        c2[tipo] = _wear_data(d, seed)

    # ---- Caso 3: oscilaciones por viento -----------------------------
    c3 = {}
    for tipo, d, desc in [
        ("NORMAL", dict(wn=2.0, zeta=0.15, f0=0.5, w_w=0.8, x0=0.0, v0=0.0, t_final=20.0, h=0.05,
                        amp_lim=0.5, vm=6.0, va=2.0, n_int=20, niveles=5),
         "Ráfagas moderadas lejos de la resonancia del vano."),
        ("ESTRES", dict(wn=2.0, zeta=0.05, f0=0.8, w_w=1.9, x0=0.0, v0=0.0, t_final=20.0, h=0.05,
                        amp_lim=0.5, vm=12.0, va=5.0, n_int=20, niveles=5),
         "Ráfagas fuertes con frecuencia cercana a la resonancia y poco amortiguamiento."),
        ("MAL_CONDICIONADO", dict(wn=30.0, zeta=0.02, f0=40.0, w_w=29.0, x0=0.0, v0=0.0, t_final=20.0, h=0.1,
                                  amp_lim=0.5, vm=12.0, va=5.0, n_int=20, niveles=5),
         "Dinámica rígida y oscilatoria (h*wn = 3): el paso temporal es demasiado grande."),
    ]:
        d["descripcion_escenario"] = desc
        d["fuente_datos"] = "sintetico: oscilador forzado x'' + 2 z wn x' + wn^2 x = f0 sin(w t)"
        c3[tipo] = d

    # ---- Caso 4: reconstrucción de sensores ---------------------------
    c4 = {}
    for tipo, d, seed, desc in [
        ("NORMAL", dict(L=1000.0, n_nodos=8, c=500.0, w=250.0, amp=5.0, base=20.0, drift=2.0, sigma=0.0,
                        err_lim=0.30, c3=0.02, c1=2.0, xc=0.0, g0=0.0, V=12.0,
                        a=0.0, b=10.0, x0=1.0, x1=2.0),
         101, "Señal suave, 8 sensores sanos y calibración casi lineal."),
        ("ESTRES", dict(L=1000.0, n_nodos=7, c=500.0, w=150.0, amp=8.0, base=20.0, drift=2.0, sigma=0.05,
                        err_lim=0.30, c3=0.08, c1=1.2, xc=0.0, g0=0.0, V=15.0,
                        a=0.0, b=10.0, x0=1.0, x1=2.0),
         202, "Pico de tensión localizado, sensores con ruido y calibración más no lineal."),
        ("MAL_CONDICIONADO", dict(L=1000.0, n_nodos=15, c=500.0, w=100.0, amp=8.0, base=20.0, drift=2.0,
                                  sigma=0.05, err_lim=0.30, c3=1.0, c1=0.0, xc=3.0, g0=0.0, V=1e-9,
                                  a=0.0, b=6.0, x0=1.0, x1=2.0),
         303, "Función tipo Runge con 15 nodos equiespaciados y curva de calibración saturada (raíz triple)."),
    ]:
        d["descripcion_escenario"] = desc
        d["fuente_datos"] = "sintetico: señal base + pico lorentziano + ruido gaussiano; calibración cúbica"
        c4[tipo] = _sensor_data(d, seed)

    return [
        {"key": "EMERGENCIA", "nombre": "Detención de emergencia", "modelo_version": "1.0",
         "descripcion": "Frenado de emergencia de la cabina: tiempo de parada (raíces), velocidad (EDO) "
                        "y distancia de frenado (integración).",
         "escenarios": c1},
        {"key": "DETERIORO", "nombre": "Deterioro mecánico", "modelo_version": "1.0",
         "descripcion": "Pérdida de rigidez en apoyos (sistema lineal K u = F) y desgaste del cable "
                        "estimado por interpolación de mediciones.",
         "escenarios": c2},
        {"key": "VIENTO", "nombre": "Oscilaciones por viento", "modelo_version": "1.0",
         "descripcion": "Oscilación transversal forzada por ráfagas (EDO RK2/RK4) y carga acumulada "
                        "del viento (integración numérica).",
         "escenarios": c3},
        {"key": "SENSORES", "nombre": "Reconstrucción de sensores", "modelo_version": "1.0",
         "descripcion": "Reconstrucción de lecturas faltantes (interpolación) y corrección por curva de "
                        "calibración (raíces).",
         "escenarios": c4},
    ]


# =====================================================================
# Estructura de tareas (un método numérico = una tarea)
# =====================================================================
def _task(familia, metodo, run, cfg, ref=None, ref_desc="", valor=None, meta=None,
          problema=None, paso=None, costo=None, descripcion=""):
    return {"familia": familia, "metodo": metodo, "run": run, "cfg": cfg, "ref": ref,
            "ref_desc": ref_desc, "valor": valor or (lambda res: res["resultado"]),
            "meta": meta or {}, "problema": problema, "paso": paso, "costo": costo,
            "descripcion": descripcion}


def _val_ode(res):
    return res["resultado"]["y"][-1] if (res["resultado"] and res["convergio"]) else None


def observed_order(errs):
    e = [x for x in errs if x is not None and math.isfinite(x) and x > 1e-15]
    if len(e) < 3:
        return None
    e1, e2, e3 = e[-3:]
    try:
        p = math.log(e3 / e2) / math.log(e2 / e1)
    except (ValueError, ZeroDivisionError):
        return None
    return p if math.isfinite(p) and 0.3 < p < 6 else None


ORDEN_TEORICO = {"integrate_trapezoid": "O(h²)", "integrate_simpson13": "O(h⁴)",
                 "integrate_romberg": "extrapolación de Richardson (O(h²ᵐ) en la columna m)",
                 "ode_rk2": 2, "ode_rk4": 4}


# =====================================================================
# CASO 1 — Detención de emergencia
# =====================================================================
def _c1_v(p):
    a, k, v0 = p["a"], p["k"], p["v0"]
    return lambda t: (v0 + a / k) * math.exp(-k * t) - a / k


def _c1_dist(p, T):
    a, k, v0 = p["a"], p["k"], p["v0"]
    return (v0 + a / k) * (1.0 - math.exp(-k * T)) / k - a * T / k


def tasks_emergencia(p):
    a, k, v0, tf, dmax = p["a"], p["k"], p["v0"], p["t_final"], p["d_max"]
    v = _c1_v(p)
    dv = lambda t: -(v0 + a / k) * k * math.exp(-k * t)
    ts, dist = _c1_tstop(p), _c1_dist(p, tf)
    b0 = v0 / a  # v(t) <= v0 - a t  =>  v(v0/a) <= 0 : intervalo con cambio de signo
    x1 = min(b0, 1.0 / k)
    exact = lambda t: np.array(v(t))

    def p_root(res, met, val):
        return (f"Tiempo de detención ≈ {val:.5g} s (analítico {ts:.5g} s). Como f'(t*) = -a = {-a:g} m/s², "
                f"un residual de velocidad de 1e-8 m/s equivale a ≈{1e-8 / a:.1e} s de incertidumbre en el "
                f"instante de parada; error real = {g(met['error_abs_final'])} s.")

    def p_ode(res, met, val):
        em = met.get("error_abs_max")
        return (f"Velocidad al final del horizonte (t={tf:.4g} s): {val:.3e} m/s (debería ser 0). Error máximo "
                f"a lo largo de la frenada: {g(em)} m/s → "
                + ("la curva de frenado se reproduce con fidelidad."
                   if em is not None and em < 0.01 * v0 else "la curva de frenado se desvía de forma apreciable."))

    def p_int(res, met, val):
        ea = met["error_abs_final"]
        return (f"Distancia de frenado ≈ {val:.4g} m (analítica {dist:.4g} m); límite seguro {dmax:g} m → "
                f"{val / dmax * 100:.0f} % del margen. El error numérico ({g(ea)} m) equivale a "
                f"{(ea or 0) / dmax * 100:.2g} % del margen.")

    rcfg = {"tolerancia": 1e-8, "max_iter": 100}
    rref = (ts, f"t* = ln(1 + k v0/a)/k = {ts:.8g} s (solución analítica)")
    T = []
    T.append(_task("RAICES", "root_bisection",
                   lambda c: nm.root_bisection(v, dv, 0.0, b0, None, None, c["tolerancia"], c["max_iter"], ts),
                   dict(rcfg), rref[0], rref[1], problema=p_root,
                   meta={"requisito": "requiere f(a)·f(b) ≤ 0"}, descripcion="Bisección sobre v(t)=0"))
    T.append(_task("RAICES", "root_newton",
                   lambda c: nm.root_newton(v, dv, 0.0, b0, 0.0, None, c["tolerancia"], c["max_iter"], ts),
                   dict(rcfg), rref[0], rref[1], problema=p_root, descripcion="Newton-Raphson sobre v(t)=0"))
    T.append(_task("RAICES", "root_secant",
                   lambda c: nm.root_secant(v, dv, 0.0, b0, 0.0, x1, c["tolerancia"], c["max_iter"], ts),
                   dict(rcfg), rref[0], rref[1], problema=p_root, descripcion="Secante sobre v(t)=0"))
    for name, fn in (("ode_rk2", nm.ode_rk2), ("ode_rk4", nm.ode_rk4)):
        T.append(_task("ODE", name,
                       (lambda fn_: lambda c: fn_(lambda t, y: -a - k * y, 0.0, tf, v0, c["paso"], exact))(fn),
                       {"paso": tf / 20.0}, float(v(tf)), "v(t_f) analítica (≈ 0 en t_f = t*)",
                       valor=_val_ode, problema=p_ode, paso=lambda c: c["paso"],
                       costo=lambda c: tf / c["paso"], meta={"escala": v0},
                       descripcion="y' = -a - k y"))
    ide = dict(ref=dist, rd=f"d = ∫₀^t* v(t) dt = {dist:.8g} m (analítica)")
    T.append(_task("INTEGRACION", "integrate_trapezoid",
                   lambda c: nm.integrate_trapezoid(v, 0.0, tf, c["n"], dist), {"n": 10},
                   ide["ref"], ide["rd"], problema=p_int, paso=lambda c: tf / c["n"], costo=lambda c: c["n"]))
    T.append(_task("INTEGRACION", "integrate_simpson13",
                   lambda c: nm.integrate_simpson13(v, 0.0, tf, c["n"], dist), {"n": 10},
                   ide["ref"], ide["rd"], problema=p_int, paso=lambda c: tf / c["n"], costo=lambda c: c["n"]))
    T.append(_task("INTEGRACION", "integrate_romberg",
                   lambda c: nm.integrate_romberg(v, 0.0, tf, c["niveles"], dist), {"niveles": 5},
                   ide["ref"], ide["rd"], problema=p_int, paso=lambda c: tf / 2 ** (c["niveles"] - 1),
                   costo=lambda c: 2 ** c["niveles"]))
    return T


def qoi_emergencia(p):
    v = _c1_v(p)
    t = nm.root_bisection(v, None, 0.0, p["v0"] / p["a"], None, None, 1e-12, 200)["resultado"]
    d = nm.integrate_romberg(v, 0.0, t, 10)["resultado"]
    return {"t_parada_s": t, "distancia_frenado_m": d}


def riesgo_emergencia(p, q, execs):
    d = q["distancia_frenado_m"]
    r = d / p["d_max"]
    nivel = "BAJO" if r < 0.8 else ("MEDIO" if r < 1.0 else "ALTO")
    return nivel, (f"La cabina necesita {q['t_parada_s']:.2f} s y {d:.2f} m para detenerse frente a un máximo "
                   f"seguro de {p['d_max']:g} m ({r * 100:.0f} %): riesgo {nivel}. "
                   + ("La distancia excede el margen de seguridad; se requiere revisar el sistema de freno."
                      if nivel == "ALTO" else
                      "La distancia queda dentro del margen con holgura limitada." if nivel == "MEDIO" else
                      "La distancia queda cómodamente dentro del margen."))


def charts_emergencia(p, ex):
    tf = p["t_final"]
    tt = np.linspace(0, tf, 120)
    v = _c1_v(p)
    series = [{"nombre": "Analítica", "x": tt, "y": [v(t) for t in tt]}]
    for m in ("ode_rk2", "ode_rk4"):
        if m in ex and ex[m]["resultado"]:
            series.append({"nombre": m, "x": ex[m]["resultado"]["t"], "y": ex[m]["resultado"]["y"]})
    return [{"id": "velocidad_frenado", "titulo": "Velocidad de la cabina durante el frenado",
             "tipo": "line", "x_label": "t (s)", "y_label": "v (m/s)", "escala_y": "linear", "series": series}]


# =====================================================================
# CASO 2 — Deterioro mecánico
# =====================================================================
def _c2_K(k):
    n = len(k) - 1
    K = np.zeros((n, n))
    for i in range(n):
        K[i, i] = k[i] + k[i + 1]
        if i + 1 < n:
            K[i, i + 1] = K[i + 1, i] = -k[i + 1]
    return K


def tasks_deterioro(p):
    K, F = _c2_K(p["k"]), np.array(p["F"], float)
    n = F.size
    u_ref = np.linalg.solve(K, F)  # referencia (no se usa dentro de los métodos)
    kappa, spd = EA.condition_number(K), EA.is_spd(K)
    D, Lm, Um = np.diag(np.diag(K)), np.tril(K, -1), np.triu(K, 1)
    rho_j = float(max(abs(np.linalg.eigvals(-np.linalg.inv(D) @ (Lm + Um)))))
    rho_gs = float(max(abs(np.linalg.eigvals(-np.linalg.inv(D + Lm) @ Um))))
    ulim, wlim = p["u_lim"], p["w_lim"]
    x0 = np.zeros(n)
    umax_ref = float(np.max(np.abs(u_ref)))

    def p_lin(res, met, val):
        if val is None:
            return "Sin solución válida: no se puede evaluar el desplazamiento de los apoyos."
        um = float(np.max(np.abs(val)))
        txt = (f"Desplazamiento máximo estimado {um:.4g} mm (referencia {umax_ref:.4g} mm) frente al límite "
               f"{ulim:g} mm → {um / ulim * 100:.0f} % del límite. ")
        if not res["convergio"]:
            txt += "El método no alcanzó la tolerancia: el valor NO es confiable para decidir sobre la seguridad estructural."
        elif abs(um - umax_ref) > 0.05 * max(umax_ref, 1e-12):
            txt += "El error en el desplazamiento máximo supera el 5 %: resultado poco confiable."
        else:
            txt += "El error en el desplazamiento máximo es despreciable para la decisión."
        return txt

    lcfg = {"tolerancia": 1e-8, "max_iter": 1000}
    lref = (u_ref, "Solución de referencia u = K⁻¹F (numpy.linalg.solve, solo como referencia)")
    base_meta = {"kappa": kappa, "spd": spd}
    T = [
        _task("LINEAL", "solve_jacobi", lambda c: nm.solve_jacobi(K, F, x0, c["tolerancia"], c["max_iter"], u_ref),
              dict(lcfg), lref[0], lref[1], problema=p_lin, meta={**base_meta, "rho": rho_j},
              descripcion="Jacobi"),
        _task("LINEAL", "solve_gauss_seidel",
              lambda c: nm.solve_gauss_seidel(K, F, x0, c["tolerancia"], c["max_iter"], u_ref),
              dict(lcfg), lref[0], lref[1], problema=p_lin, meta={**base_meta, "rho": rho_gs},
              descripcion="Gauss-Seidel"),
        _task("LINEAL", "solve_lu", lambda c: nm.solve_lu(K, F, x0, c["tolerancia"], c["max_iter"], u_ref),
              dict(lcfg), lref[0], lref[1], problema=p_lin,
              meta={**base_meta, "requisito": "la matriz es singular"}, descripcion="LU con pivoteo parcial"),
        _task("LINEAL", "solve_conjugate_gradient",
              lambda c: nm.solve_conjugate_gradient(K, F, x0, c["tolerancia"], c["max_iter"], u_ref),
              dict(lcfg), lref[0], lref[1], problema=p_lin,
              meta={**base_meta, "requisito": "A no es simétrica definida positiva (CG no aplicable)"},
              descripcion="Gradiente conjugado"),
    ]
    xn, yn, xe = np.array(p["x_nodes"]), np.array(p["y_nodes"]), np.array(p["x_eval"])
    yref = _wear_true(p)(xe)

    def p_int(res, met, val):
        if val is None:
            return "No se pudo reconstruir la curva de desgaste."
        w = val[-1]
        return (f"Desgaste estimado a {xe[-1]:.0f} h: {w:.3f} mm (modelo verdadero {yref[-1]:.3f} mm); límite "
                f"{wlim:g} mm → {w / wlim * 100:.0f} %. Error máximo en los 5 puntos consultados: "
                f"{g(met.get('error_abs_max'))} mm con {xn.size} mediciones (σ ruido = {p['sigma']:g} mm).")

    iref = (yref, "Curva de desgaste verdadera w(t) = w0 + a (t/T)^p evaluada sin ruido")
    for name, fn in (("interp_lagrange", nm.interp_lagrange), ("interp_newton_divided_diff",
                                                               nm.interp_newton_divided_diff),
                     ("interp_cubic_spline", nm.interp_cubic_spline)):
        T.append(_task("INTERPOLACION", name,
                       (lambda fn_: lambda c: fn_(xn, yn, xe, yref))(fn), {}, iref[0], iref[1],
                       problema=p_int, meta={"n_nodos": int(xn.size)}))
    return T


def qoi_deterioro(p):
    K, F = _c2_K(p["k"]), np.array(p["F"], float)
    u = nm.solve_lu(K, F, None, 1e-12, 1)["resultado"]
    w = nm.interp_cubic_spline(p["x_nodes"], p["y_nodes"], p["x_eval"][-1])["resultado"]
    return {"desplazamiento_max_mm": float(np.max(np.abs(u))) if u is not None else None,
            "desgaste_consulta_mm": w}


def riesgo_deterioro(p, q, execs):
    ru, rw = q["desplazamiento_max_mm"] / p["u_lim"], q["desgaste_consulta_mm"] / p["w_lim"]
    r = max(ru, rw)
    nivel = "BAJO" if r < 0.7 else ("MEDIO" if r < 1.0 else "ALTO")
    return nivel, (f"Desplazamiento máximo {q['desplazamiento_max_mm']:.3g} mm ({ru * 100:.0f} % del límite "
                   f"{p['u_lim']:g} mm) y desgaste del cable {q['desgaste_consulta_mm']:.2f} mm "
                   f"({rw * 100:.0f} % del límite {p['w_lim']:g} mm): riesgo {nivel}. "
                   + ("Se recomienda intervención/mantenimiento inmediato." if nivel == "ALTO" else
                      "Se recomienda programar inspección." if nivel == "MEDIO" else
                      "Estado estructural aceptable."))


def charts_deterioro(p, ex):
    K, F = _c2_K(p["k"]), np.array(p["F"], float)
    u_ref = np.linalg.solve(K, F)
    idx = list(range(1, F.size + 1))
    s1 = [{"nombre": "Referencia", "x": idx, "y": u_ref}]
    for m in ("solve_jacobi", "solve_gauss_seidel", "solve_lu", "solve_conjugate_gradient"):
        if m in ex and ex[m]["resultado"] is not None:
            s1.append({"nombre": m, "x": idx, "y": ex[m]["resultado"]})
    xd = np.linspace(0, p["T"], 120)
    s2 = [{"nombre": "Desgaste verdadero", "x": xd, "y": _wear_true(p)(xd)},
          {"nombre": "Mediciones (nodos)", "x": p["x_nodes"], "y": p["y_nodes"], "solo_puntos": True}]
    for name, fn in (("interp_lagrange", nm.interp_lagrange), ("interp_newton_divided_diff",
                                                               nm.interp_newton_divided_diff),
                     ("interp_cubic_spline", nm.interp_cubic_spline)):
        r = fn(p["x_nodes"], p["y_nodes"], xd)
        s2.append({"nombre": name, "x": xd, "y": r["resultado"]})
    return [{"id": "desplazamientos_apoyos", "titulo": "Desplazamiento por apoyo (mm)", "tipo": "line",
             "x_label": "Apoyo", "y_label": "u (mm)", "escala_y": "linear", "series": s1},
            {"id": "curva_desgaste", "titulo": "Desgaste del cable vs. horas de operación", "tipo": "line",
             "x_label": "t (h)", "y_label": "Desgaste (mm)", "escala_y": "linear", "series": s2}]


# =====================================================================
# CASO 3 — Oscilaciones por viento
# =====================================================================
def _c3_exact(p):
    wn, z, f0, w, x0, v0 = p["wn"], p["zeta"], p["f0"], p["w_w"], p["x0"], p["v0"]
    wd = wn * math.sqrt(1.0 - z * z)
    X = f0 / math.sqrt((wn ** 2 - w ** 2) ** 2 + (2 * z * wn * w) ** 2)
    phi = math.atan2(2 * z * wn * w, wn ** 2 - w ** 2)
    c1 = x0 + X * math.sin(phi)
    c2 = (v0 - X * w * math.cos(phi) + z * wn * c1) / wd

    def sol(t):
        e, c, s = math.exp(-z * wn * t), math.cos(wd * t), math.sin(wd * t)
        xh = e * (c1 * c + c2 * s)
        vh = e * (-z * wn * (c1 * c + c2 * s) + wd * (-c1 * s + c2 * c))
        return np.array([xh + X * math.sin(w * t - phi), vh + X * w * math.cos(w * t - phi)])
    return sol


def _c3_wind_int(p):
    vm, va, w, T = p["vm"], p["va"], p["w_w"], p["t_final"]
    return (vm ** 2 * T + 2 * vm * va * (1 - math.cos(w * T)) / w
            + va ** 2 * (T / 2.0 - math.sin(2 * w * T) / (4 * w)))


def tasks_viento(p):
    wn, z, f0, w, tf = p["wn"], p["zeta"], p["f0"], p["w_w"], p["t_final"]
    sol = _c3_exact(p)
    Iref = _c3_wind_int(p)
    y0 = [p["x0"], p["v0"]]
    fode = lambda t, y: [y[1], f0 * math.sin(w * t) - 2 * z * wn * y[1] - wn ** 2 * y[0]]
    tg = np.linspace(0, tf, 4000)
    amp_ref = float(max(abs(sol(t)[0]) for t in tg[::8]))
    yref_f = sol(tf)
    vel = lambda t: (p["vm"] + p["va"] * math.sin(w * t)) ** 2

    def p_ode(res, met, val):
        h = res_cfg_h[0]
        traj = np.array(res["resultado"]["y"]) if res["resultado"] else np.zeros((1, 2))
        amp = float(np.max(np.abs(traj[:, 0])))
        if val is None or met.get("inestable"):
            return (f"La integración es numéricamente inestable: con h={h:g} s y ωn={wn:g} rad/s se tiene "
                    f"h·ωn={h * wn:.2f}, fuera de la zona de estabilidad. La amplitud simulada ({amp:.3g} m) "
                    f"no es física (amplitud real ≈ {amp_ref:.3g} m): no sirve para evaluar el riesgo del vano.")
        return (f"Amplitud máxima simulada {amp:.3f} m (real ≈ {amp_ref:.3f} m) frente al límite {p['amp_lim']:g} m "
                f"→ {amp / p['amp_lim'] * 100:.0f} %. Error global máx. de la trayectoria (x,v): "
                f"{g(met.get('error_abs_max'))}. Relación ω/ωn = {w / wn:.2f} "
                + ("(cerca de resonancia)." if abs(w / wn - 1) < 0.2 else "(lejos de resonancia)."))

    res_cfg_h = [p["h"]]

    def p_int(res, met, val):
        ea = met["error_abs_final"]
        return (f"Carga acumulada de viento ∫v²dt ≈ {val:.5g} m²/s (exacta {Iref:.5g}); error {g(ea)} "
                f"({g((ea or 0) / Iref * 100, '.3g')} %). Con ω={w:g} rad/s hay ≈{w * tf / (2 * math.pi):.0f} "
                f"periodos de ráfaga en {tf:g} s"
                + (": el muestreo es insuficiente (aliasing) y la integral no es confiable."
                   if (met["error_abs_final"] or 0) > 0.05 * Iref else "."))

    T = []
    for name, fn in (("ode_rk2", nm.ode_rk2), ("ode_rk4", nm.ode_rk4)):
        def run(c, fn_=fn):
            res_cfg_h[0] = c["paso"]
            return fn_(fode, 0.0, tf, y0, c["paso"], sol)
        T.append(_task("ODE", name, run, {"paso": p["h"]}, yref_f.tolist(),
                       "Solución analítica del oscilador forzado amortiguado", valor=_val_ode,
                       problema=p_ode, paso=lambda c: c["paso"], costo=lambda c: tf / c["paso"],
                       meta={"escala": amp_ref, "h_wn_dependiente": True},
                       descripcion="x'' + 2ζωn x' + ωn² x = f0 sin(ωt) como sistema de 1.er orden"))
    ref_i = (Iref, "Integral exacta de (vm + va sin ωt)² en [0, T]")
    T.append(_task("INTEGRACION", "integrate_trapezoid",
                   lambda c: nm.integrate_trapezoid(vel, 0.0, tf, c["n"], Iref), {"n": p["n_int"]},
                   ref_i[0], ref_i[1], problema=p_int, paso=lambda c: tf / c["n"], costo=lambda c: c["n"]))
    T.append(_task("INTEGRACION", "integrate_simpson13",
                   lambda c: nm.integrate_simpson13(vel, 0.0, tf, c["n"], Iref), {"n": p["n_int"]},
                   ref_i[0], ref_i[1], problema=p_int, paso=lambda c: tf / c["n"], costo=lambda c: c["n"]))
    T.append(_task("INTEGRACION", "integrate_romberg",
                   lambda c: nm.integrate_romberg(vel, 0.0, tf, c["niveles"], Iref), {"niveles": p["niveles"]},
                   ref_i[0], ref_i[1], problema=p_int, paso=lambda c: tf / 2 ** (c["niveles"] - 1),
                   costo=lambda c: 2 ** c["niveles"]))
    return T


def qoi_viento(p):
    wn, z, f0, w = p["wn"], p["zeta"], p["f0"], p["w_w"]
    fode = lambda t, y: [y[1], f0 * math.sin(w * t) - 2 * z * wn * y[1] - wn ** 2 * y[0]]
    h = min(0.15 / wn, 0.05)
    r = nm.ode_rk4(fode, 0.0, p["t_final"], [p["x0"], p["v0"]], h)
    amp = float(np.max(np.abs(np.array(r["resultado"]["y"])[:, 0])))
    vel = lambda t: (p["vm"] + p["va"] * math.sin(w * t)) ** 2
    return {"amplitud_max_m": amp,
            "carga_viento_int_v2": nm.integrate_romberg(vel, 0.0, p["t_final"], 12)["resultado"]}


def riesgo_viento(p, q, execs):
    r = q["amplitud_max_m"] / p["amp_lim"]
    nivel = "BAJO" if r < 0.6 else ("MEDIO" if r < 1.0 else "ALTO")
    return nivel, (f"Amplitud máxima de oscilación {q['amplitud_max_m']:.3f} m frente al límite "
                   f"{p['amp_lim']:g} m ({r * 100:.0f} %): riesgo {nivel}. Cociente ω/ωn = {p['w_w'] / p['wn']:.2f}, "
                   f"amortiguamiento ζ = {p['zeta']:g}. "
                   + ("Se debe restringir la operación con viento y revisar el amortiguamiento." if nivel == "ALTO"
                      else "Se recomienda monitoreo de ráfagas." if nivel == "MEDIO"
                      else "Oscilación dentro de rango operativo."))


def charts_viento(p, ex):
    tf = p["t_final"]
    sol = _c3_exact(p)
    tt = np.linspace(0, tf, 400)
    s = [{"nombre": "Analítica", "x": tt, "y": [sol(t)[0] for t in tt]}]
    for m in ("ode_rk2", "ode_rk4"):
        if m in ex and ex[m]["resultado"]:
            s.append({"nombre": m, "x": ex[m]["resultado"]["t"],
                      "y": [yy[0] for yy in ex[m]["resultado"]["y"]]})
    return [{"id": "oscilacion_x", "titulo": "Desplazamiento transversal x(t)", "tipo": "line",
             "x_label": "t (s)", "y_label": "x (m)", "escala_y": "linear", "series": s}]


# =====================================================================
# CASO 4 — Reconstrucción de sensores
# =====================================================================
def _c4_f(p):
    return (lambda x: p["c3"] * (x - p["xc"]) ** 3 + p["c1"] * (x - p["xc"]) + p["g0"] - p["V"],
            lambda x: 3 * p["c3"] * (x - p["xc"]) ** 2 + p["c1"])


def tasks_sensores(p):
    f, df = _c4_f(p)
    root_ref = nm.root_bisection(f, df, p["a"], p["b"], None, None, 1e-15, 300)["resultado"]
    xn, yn, xe = np.array(p["x_nodes"]), np.array(p["y_nodes"]), np.array(p["x_eval"])
    yref = _sensor_true(p)(xe)

    def p_root(res, met, val):
        ea, rs = met["error_abs_final"], met["residual_final"]
        ratio = (ea / rs) if (ea and rs) else None
        return (f"Valor físico corregido por calibración ≈ {val:.8g} (referencia {root_ref:.8g}); error {g(ea)}, "
                f"residual |g(x)−V| = {g(rs)}. "
                + (f"El error es {ratio:.2g}× el residual: la raíz está mal condicionada (g' ≈ 0), un residual pequeño "
                   f"no garantiza lectura correcta." if ratio and ratio > 100 else
                   "El residual refleja bien la calidad de la lectura corregida."))

    rc = {"tolerancia": 1e-8, "max_iter": 200}
    rr = (root_ref, f"Raíz de referencia de g(x)=V por bisección con tol 1e-15: {root_ref:.12g}")
    T = [
        _task("RAICES", "root_bisection",
              lambda c: nm.root_bisection(f, df, p["a"], p["b"], None, None, c["tolerancia"], c["max_iter"], root_ref),
              dict(rc), rr[0], rr[1], problema=p_root, meta={"requisito": "requiere f(a)·f(b) ≤ 0"}),
        _task("RAICES", "root_newton",
              lambda c: nm.root_newton(f, df, p["a"], p["b"], p["x0"], None, c["tolerancia"], c["max_iter"], root_ref),
              dict(rc), rr[0], rr[1], problema=p_root),
        _task("RAICES", "root_secant",
              lambda c: nm.root_secant(f, df, p["a"], p["b"], p["x0"], p["x1"], c["tolerancia"], c["max_iter"],
                                       root_ref),
              dict(rc), rr[0], rr[1], problema=p_root),
    ]

    def p_int(res, met, val):
        if val is None:
            return "No se pudo reconstruir la señal."
        em = met.get("error_abs_max")
        return (f"Reconstrucción de {xe.size} lecturas faltantes con {xn.size} sensores (σ = {p['sigma']:g}): error "
                f"máximo {g(em)} frente al límite de calidad {p['err_lim']:g} → "
                f"{(em or 0) / p['err_lim'] * 100:.0f} %. "
                + ("La reconstrucción es utilizable." if em is not None and em < p["err_lim"]
                   else "La reconstrucción NO cumple el requisito de calidad."))

    iref = (yref, "Señal verdadera sin ruido en las posiciones faltantes")
    for name, fn in (("interp_lagrange", nm.interp_lagrange), ("interp_newton_divided_diff",
                                                               nm.interp_newton_divided_diff),
                     ("interp_cubic_spline", nm.interp_cubic_spline)):
        T.append(_task("INTERPOLACION", name, (lambda fn_: lambda c: fn_(xn, yn, xe, yref))(fn), {},
                       iref[0], iref[1], problema=p_int, meta={"n_nodos": int(xn.size)}))
    return T


def qoi_sensores(p):
    f, df = _c4_f(p)
    root = nm.root_bisection(f, df, p["a"], p["b"], None, None, 1e-14, 300)["resultado"]
    xq = p["x_eval"][len(p["x_eval"]) // 2]
    return {"lectura_reconstruida": nm.interp_cubic_spline(p["x_nodes"], p["y_nodes"], xq)["resultado"],
            "valor_calibrado": root}


def riesgo_sensores(p, q, execs):
    errs = [e["metricas"].get("error_abs_max") for e in execs
            if e["familia"] == "INTERPOLACION" and e["metricas"].get("error_abs_max") is not None]
    if not errs:
        return "ALTO", "No se pudo reconstruir la señal con ningún método."
    best, worst = min(errs), max(errs)
    r = best / p["err_lim"]
    nivel = "BAJO" if r < 0.5 else ("MEDIO" if r < 1.0 else "ALTO")
    mal_cond = any(e["familia"] == "RAICES" and e["metricas"].get("error_abs_final") and
                   e["metricas"].get("residual_final") and
                   e["metricas"]["error_abs_final"] / e["metricas"]["residual_final"] > 100 for e in execs)
    extra = ""
    if mal_cond and nivel == "BAJO":
        nivel = "MEDIO"
        extra = (" La curva de calibración es mal condicionada (error ≫ residual), por lo que el valor corregido "
                 "tiene incertidumbre no reflejada en el residual: el riesgo se eleva a MEDIO.")
    return nivel, (f"El mejor método reconstruye la señal con error máximo {best:.3g} ({r * 100:.0f} % del límite "
                   f"{p['err_lim']:g}); el peor alcanza {worst:.3g}. Riesgo {nivel}: "
                   + ("las lecturas reconstruidas no son confiables para la toma de decisiones." if nivel == "ALTO"
                      else "usar con supervisión." if nivel == "MEDIO"
                      else "la pérdida de sensores es tolerable con el método adecuado.") + extra)


def charts_sensores(p, ex):
    xd = np.linspace(0, p["L"], 160)
    s = [{"nombre": "Señal verdadera", "x": xd, "y": _sensor_true(p)(xd)},
         {"nombre": "Sensores disponibles", "x": p["x_nodes"], "y": p["y_nodes"], "solo_puntos": True}]
    for name, fn in (("interp_lagrange", nm.interp_lagrange), ("interp_newton_divided_diff",
                                                               nm.interp_newton_divided_diff),
                     ("interp_cubic_spline", nm.interp_cubic_spline)):
        s.append({"nombre": name, "x": xd, "y": fn(p["x_nodes"], p["y_nodes"], xd)["resultado"]})
    return [{"id": "reconstruccion_senal", "titulo": "Reconstrucción de la señal del sensor", "tipo": "line",
             "x_label": "Posición (m)", "y_label": "Lectura", "escala_y": "linear", "series": s}]


# =====================================================================
# Registro de casos + sensibilidad
# =====================================================================
def _sc(key):
    return lambda p: p.__setitem__(key, p[key] * 1.01)


def _sc_all(key):
    return lambda p: p.__setitem__(key, [x * 1.01 for x in p[key]])


def _sc_min(key):
    def f(p):
        i = int(np.argmin(p[key]))
        p[key][i] *= 1.01
    return f


CASES = {
    "EMERGENCIA": {"tasks": tasks_emergencia, "qoi": qoi_emergencia, "riesgo": riesgo_emergencia,
                   "charts": charts_emergencia,
                   "sens": [("Velocidad inicial v0", _sc("v0")), ("Deceleración de freno a", _sc("a")),
                            ("Arrastre k", _sc("k"))]},
    "DETERIORO": {"tasks": tasks_deterioro, "qoi": qoi_deterioro, "riesgo": riesgo_deterioro,
                  "charts": charts_deterioro,
                  "sens": [("Carga F (todas)", _sc_all("F")), ("Rigidez del apoyo más débil", _sc_min("k")),
                           ("Rigidez de todos los apoyos", _sc_all("k")),
                           ("Mediciones de desgaste", _sc_all("y_nodes"))]},
    "VIENTO": {"tasks": tasks_viento, "qoi": qoi_viento, "riesgo": riesgo_viento, "charts": charts_viento,
               "sens": [("Frecuencia de ráfaga ω", _sc("w_w")), ("Amortiguamiento ζ", _sc("zeta")),
                        ("Amplitud de fuerza f0", _sc("f0")), ("Frecuencia natural ωn", _sc("wn")),
                        ("Amplitud de ráfaga va", _sc("va"))]},
    "SENSORES": {"tasks": tasks_sensores, "qoi": qoi_sensores, "riesgo": riesgo_sensores, "charts": charts_sensores,
                 "sens": [("Valor objetivo de calibración V", _sc("V")), ("Coeficiente cúbico c3", _sc("c3")),
                          ("Lecturas de los sensores", _sc_all("y_nodes"))]},
}


def sensitivity(caso_key, params):
    spec = CASES[caso_key]
    base = spec["qoi"](params)
    rows = []
    kappa = None
    if caso_key == "DETERIORO":
        kappa = EA.condition_number(_c2_K(params["k"]))
    for label, mut in spec["sens"]:
        p2 = copy.deepcopy(params)
        mut(p2)
        new = spec["qoi"](p2)
        for qn, q0 in base.items():
            q1 = new.get(qn)
            if q0 in (None, 0) or q1 is None:
                cambio, el = None, None
            else:
                cambio = (q1 - q0) / abs(q0) * 100.0
                el = cambio / 1.0
            clasif = "N/D" if el is None else ("ALTA" if abs(el) >= 1.5 else "MEDIA" if abs(el) >= 0.5 else "BAJA")
            row = {"parametro": label, "magnitud": qn, "valor_base": q0, "valor_perturbado": q1,
                   "cambio_rel_pct": cambio, "elasticidad": el, "sensibilidad": clasif}
            if kappa is not None and label.startswith(("Carga", "Mediciones")) is False and False:
                pass
            if kappa is not None and label == "Carga F (todas)":
                row["cota_teorica_pct"] = kappa * 1.0
            rows.append(row)
    return {"perturbacion_pct": 1.0, "magnitudes_base": base, "filas": rows}


# =====================================================================
# Ejecución, métricas e interpretación
# =====================================================================
def texto_numerico(task, cfg, res, met):
    fam, m, d = task["familia"], task["metodo"], task["meta"]
    est = "convergió" if met["convergio"] else "NO convergió"
    it = res["iteraciones_totales"]
    if res["resultado"] is None and not res["historial"]:
        return f"{m}: no produjo solución — {d.get('requisito', 'condiciones de aplicabilidad no satisfechas')}."
    if fam == "LINEAL":
        s = (f"{m} {est} en {it} iteración(es) (tol={g(cfg.get('tolerancia'), '.1e')}, máx. {cfg.get('max_iter')}). "
             f"Residual ‖b−Ax‖₂ = {g(met['residual_final'])}; error vs. referencia: abs = {g(met['error_abs_final'])}, "
             f"rel = {g(met['error_rel_final'])} ({g(met['error_pct_final'], '.3g')} %).")
        kap = d.get("kappa")
        if kap is not None and math.isfinite(kap) and kap > 0:
            s += (f" κ(A) = {kap:.3e} ⇒ se pierden ≈{math.log10(kap):.1f} cifras decimales "
                  f"(cota ‖e‖/‖x‖ ≤ κ·‖r‖/‖b‖).")
        if d.get("rho") is not None:
            s += (f" Radio espectral de la matriz de iteración ρ = {d['rho']:.6f} "
                  + ("< 1 (convergencia garantizada, más lenta cuanto más cerca de 1)." if d["rho"] < 1
                     else "≥ 1 (el método diverge)."))
        if m == "solve_lu":
            s += " Método directo (PA = LU con pivoteo parcial): una sola pasada, su exactitud depende de κ(A)."
        if m == "solve_conjugate_gradient":
            s += " A es SPD; en aritmética exacta CG converge en ≤ n pasos, pero el mal condicionamiento lo degrada."
        return s
    if fam == "RAICES":
        s = (f"{m} {est} en {it} iteración(es) (tol={g(cfg.get('tolerancia'), '.1e')}); raíz ≈ "
             f"{g(met.get('valor_escalar'), '.10g')}; |f(x)| = {g(met['residual_final'])}; error abs = "
             f"{g(met['error_abs_final'])}.")
        ea, rs = met["error_abs_final"], met["residual_final"]
        if ea and rs:
            s += (f" Error/residual = {ea / rs:.2g}"
                  + (" → raíz mal condicionada (|f'(x*)| pequeño): el residual subestima el error." if ea / rs > 100
                     else " → residual y error son coherentes."))
        if met.get("orden_observado"):
            s += f" Orden de convergencia observado p ≈ {met['orden_observado']:.2f}."
        return s
    if fam == "INTERPOLACION":
        n = d.get("n_nodos")
        s = (f"{m}: {it} puntos evaluados con {n} nodos; error abs máx = {g(met.get('error_abs_max'))}, "
             f"‖error‖₂ = {g(met['error_abs_final'])}; residual en nodos (condición de interpolación) = "
             f"{g(met['residual_final'])}.")
        if m == "interp_cubic_spline":
            s += " Splines cúbicos naturales: error O(h⁴) en el interior y sin oscilaciones de Runge."
        else:
            s += (f" Polinomio de grado {n - 1 if n else '?'} con nodos equiespaciados: riesgo de oscilación de "
                  f"Runge y amplificación del ruido.")
        return s
    if fam == "INTEGRACION":
        o = ORDEN_TEORICO.get(m, "")
        return (f"{m} (paso h = {g(res and cfg.get('_h'), '.3e')}) → I ≈ {g(met.get('valor_escalar'), '.10g')}; "
                f"error abs = {g(met['error_abs_final'])} (rel {g(met['error_rel_final'])}); estimador por "
                f"refinamiento {g(met['residual_final'])}. Orden teórico: {o}.")
    if fam == "ODE":
        o = ORDEN_TEORICO.get(m)
        s = (f"{m} con h = {cfg['paso']:g} ({it} pasos) {est}; error global final = {g(met['error_abs_final'])}; "
             f"error máx. en la trayectoria = {g(met.get('error_abs_max'))}; orden teórico {o}.")
        if not res["convergio"]:
            s += " La solución dejó de ser finita: inestabilidad numérica."
        elif met.get("inestable"):
            s += " El error supera la escala de la solución: inestabilidad numérica (paso h demasiado grande)."
        return s
    return ""


def execute_task(task, cfg):
    if task.get("costo") and task["costo"](cfg) > MAX_COSTO:
        raise ValueError(f"{task['metodo']}: el costo (pasos/subintervalos) excede {MAX_COSTO}.")
    res = task["run"](cfg)
    val = task["valor"](res) if res["resultado"] is not None else None
    hist = res["historial"]
    last = hist[-1] if hist else None
    ref = task["ref"]
    met = {"convergio": res["convergio"], "iteraciones": res["iteraciones_totales"],
           "tiempo_ms": res["tiempo_ms"], "residual_final": last["residual"] if last else None}
    if ref is not None and val is not None:
        met["error_abs_final"] = EA.absolute_error(ref, val)
        met["error_rel_final"] = EA.relative_error(ref, val)
        met["error_pct_final"] = EA.percentage_error(ref, val)
    else:
        for k, hk in (("error_abs_final", "error_abs"), ("error_rel_final", "error_rel")):
            v = last[hk] if last else None
            met[k] = v if (v is not None and math.isfinite(v)) else None
        met["error_pct_final"] = None if met["error_rel_final"] is None else 100 * met["error_rel_final"]
    errs = [h["error_abs"] for h in hist if h["error_abs"] is not None and math.isfinite(h["error_abs"])]
    met["error_abs_max"] = max(errs) if errs else None
    if task["familia"] == "RAICES":
        met["orden_observado"] = observed_order([h["error_abs"] for h in hist])
    if task["familia"] in ("RAICES", "INTEGRACION") and val is not None and np.ndim(val) == 0:
        met["valor_escalar"] = float(val)
    esc = task["meta"].get("escala")
    met["inestable"] = bool(task["familia"] == "ODE" and esc and met["error_abs_max"] is not None
                            and met["error_abs_max"] > esc)
    met["diagnostico"] = {k: v for k, v in task["meta"].items() if k in ("kappa", "spd", "rho", "n_nodos")}
    convergio = bool(res["convergio"] and not met["inestable"])  # una EDO inestable no se considera convergente
    met["convergio"] = convergio
    cfg_txt = dict(cfg)
    if task["familia"] == "INTEGRACION" and task["paso"]:
        cfg_txt["_h"] = task["paso"](cfg)
    num = texto_numerico(task, cfg_txt, res, met)
    if task["problema"] and val is not None:
        prob = task["problema"](res, met, val)
    else:
        prob = ("El método no entregó una estimación válida; no puede usarse para evaluar el riesgo "
                "del sistema con este método/configuración.")
    return {"metodo": task["metodo"], "familia": task["familia"], "descripcion": task["descripcion"],
            "config": cfg, "tolerancia": cfg.get("tolerancia"),
            "paso": task["paso"](cfg) if task["paso"] else None, "max_iter": cfg.get("max_iter"),
            "convergio": convergio, "iteraciones_totales": res["iteraciones_totales"],
            "tiempo_ms": res["tiempo_ms"], "resultado": res["resultado"], "historial": hist,
            "referencia": {"valor": ref, "descripcion": task["ref_desc"]},
            "metricas": met, "interpretacion_numerica": num, "interpretacion_problema": prob}


def _coerce_cfg(cfg):
    out = {}
    for k, v in cfg.items():
        if k in ("max_iter", "n", "niveles"):
            out[k] = int(v)
            if out[k] < 1:
                raise ValueError(f"'{k}' debe ser >= 1.")
        elif k in ("tolerancia", "paso"):
            out[k] = float(v)
            if not (out[k] > 0):
                raise ValueError(f"'{k}' debe ser > 0.")
        else:
            out[k] = v
    return out


def method_catalog(caso_key, params):
    return [{"metodo": t["metodo"], "familia": t["familia"], "descripcion": t["descripcion"],
             "config_defecto": t["cfg"]} for t in CASES[caso_key]["tasks"](params)]


# ---------------------------------------------------------------- gráficos
def charts_generic(execs):
    charts = []
    lin = [e for e in execs if e["familia"] in ("LINEAL", "RAICES") and e["historial"]]
    for fam in ("LINEAL", "RAICES"):
        sub = [e for e in lin if e["familia"] == fam]
        if sub:
            charts.append({"id": f"convergencia_residual_{fam.lower()}",
                           "titulo": f"Convergencia del residual ({fam.lower()})", "tipo": "line",
                           "x_label": "Iteración", "y_label": "Residual", "escala_y": "log",
                           "series": [{"nombre": e["metodo"], "x": [h["numero"] for h in e["historial"]],
                                       "y": [h["residual"] for h in e["historial"]]} for e in sub]})
            charts.append({"id": f"convergencia_error_{fam.lower()}",
                           "titulo": f"Error absoluto por iteración ({fam.lower()})", "tipo": "line",
                           "x_label": "Iteración", "y_label": "Error absoluto", "escala_y": "log",
                           "series": [{"nombre": e["metodo"], "x": [h["numero"] for h in e["historial"]],
                                       "y": [h["error_abs"] for h in e["historial"]]} for e in sub]})
    ode = [e for e in execs if e["familia"] == "ODE" and e["historial"]]
    if ode:
        charts.append({"id": "error_ode", "titulo": "Error global de la EDO a lo largo del tiempo", "tipo": "line",
                       "x_label": "t", "y_label": "Error absoluto", "escala_y": "log",
                       "series": [{"nombre": e["metodo"], "x": [h["aproximacion"]["t"] for h in e["historial"]],
                                   "y": [h["error_abs"] for h in e["historial"]]} for e in ode]})
    for fam, title in (("INTEGRACION", "Error absoluto por método de integración"),
                       ("INTERPOLACION", "Error de interpolación (‖e‖₂) por método")):
        sub = [e for e in execs if e["familia"] == fam]
        if sub:
            charts.append({"id": f"error_{fam.lower()}", "titulo": title, "tipo": "bar", "x_label": "Método",
                           "y_label": "Error absoluto", "escala_y": "log",
                           "series": [{"nombre": "Error", "x": [e["metodo"] for e in sub],
                                       "y": [e["metricas"]["error_abs_final"] for e in sub]}]})
    return charts


# ---------------------------------------------------------------- conclusiones
def build_conclusions(caso_key, params, execs, sens, nivel, texto_riesgo):
    num, prob = [], []
    fam_names = {"LINEAL": "Sistemas lineales", "RAICES": "Raíces", "INTERPOLACION": "Interpolación",
                 "INTEGRACION": "Integración", "ODE": "EDO"}
    for fam in ("LINEAL", "RAICES", "INTERPOLACION", "INTEGRACION", "ODE"):
        sub = [e for e in execs if e["familia"] == fam]
        if not sub:
            continue
        ok = [e for e in sub if e["convergio"] and not e["metricas"].get("inestable")
              and e["metricas"]["error_abs_final"] is not None]
        bad = [e["metodo"] for e in sub if e not in ok]
        line = f"{fam_names[fam]}: "
        if ok:
            ok.sort(key=lambda e: e["metricas"]["error_abs_final"])
            b, w = ok[0], ok[-1]
            line += (f"el método más exacto fue {b['metodo']} (error abs {g(b['metricas']['error_abs_final'])}, "
                     f"{b['iteraciones_totales']} it., {b['tiempo_ms']:.2f} ms)")
            if len(ok) > 1:
                line += f"; el menos exacto fue {w['metodo']} (error abs {g(w['metricas']['error_abs_final'])})"
            line += "."
        else:
            line += "ningún método produjo una solución confiable."
        if bad:
            line += f" Sin convergencia/inestables o no aplicables: {', '.join(bad)}."
        num.append(line)
    for e in execs:
        kap = e["metricas"].get("diagnostico", {}).get("kappa")
        if kap is not None and math.isfinite(kap) and kap > 1e6:
            num.append(f"La matriz es mal condicionada (κ = {kap:.2e}): hasta ≈{math.log10(kap):.0f} cifras "
                       f"decimales pueden perderse; el residual pequeño no implica error pequeño.")
            break
    for e in execs:
        if e["familia"] == "RAICES" and e["metricas"]["error_abs_final"] and e["metricas"]["residual_final"]:
            if e["metricas"]["error_abs_final"] / e["metricas"]["residual_final"] > 100:
                num.append("Se observa un problema de raíz mal condicionado: el error real supera ampliamente al "
                           "residual, por lo que conviene exigir tolerancia también sobre el paso/intervalo.")
                break
    if any(e["metricas"].get("inestable") for e in execs):
        num.append("Se detectó inestabilidad numérica en la EDO: debe reducirse el paso h o usar un método "
                   "implícito/adaptativo.")
    ok_all = sum(1 for e in execs if e["convergio"])
    num.append(f"{ok_all} de {len(execs)} ejecuciones convergieron.")
    prob.append(texto_riesgo)
    best = {}
    for r in sens["filas"]:
        if r["elasticidad"] is not None and (r["magnitud"] not in best
                                             or abs(r["elasticidad"]) > abs(best[r["magnitud"]]["elasticidad"])):
            best[r["magnitud"]] = r
    for qn, r in best.items():
        prob.append(f"Sensibilidad de {qn}: el parámetro más influyente es «{r['parametro']}»; una perturbación de "
                    f"+1 % produce {r['cambio_rel_pct']:+.3g} % de cambio (elasticidad {r['elasticidad']:+.3g}, "
                    f"sensibilidad {r['sensibilidad']}).")
    if caso_key == "DETERIORO":
        r = next((x for x in sens["filas"] if "cota_teorica_pct" in x), None)
        if r:
            prob.append(f"Cota teórica: una perturbación relativa del 1 % en F puede amplificarse hasta "
                        f"{r['cota_teorica_pct']:.3g} % en u (κ(K)·1 %).")
    return {"nivel_riesgo": nivel, "puntos_numericos": num, "puntos_problema": prob,
            "conclusion_numerica": " ".join(num), "conclusion_problema": " ".join(prob)}


# ---------------------------------------------------------------- orquestador
def run_case(caso_key, params, config=None, metodos=None, por_metodo=None, extras=True):
    """Ejecuta los métodos de un caso. config global: tolerancia, max_iter, paso, n, niveles."""
    if caso_key not in CASES:
        raise ValueError(f"Caso desconocido: {caso_key}")
    spec = CASES[caso_key]
    tasks = spec["tasks"](params)
    config, por_metodo = config or {}, por_metodo or {}
    names = [t["metodo"] for t in tasks]
    if metodos:
        bad = [m for m in metodos if m not in names]
        if bad:
            raise ValueError(f"Métodos no disponibles para este caso: {bad}. Disponibles: {names}")
    execs = []
    for t in tasks:
        if metodos and t["metodo"] not in metodos:
            continue
        cfg = dict(t["cfg"])
        for k, v in config.items():
            if k in cfg and v is not None:
                cfg[k] = v
        for k, v in (por_metodo.get(t["metodo"]) or {}).items():
            if k in cfg and v is not None:
                cfg[k] = v
        execs.append(execute_task(t, _coerce_cfg(cfg)))
    if not execs:
        raise ValueError("No se seleccionó ningún método.")
    out = {"caso_key": caso_key, "ejecuciones": execs}
    if extras:
        sens = sensitivity(caso_key, params)
        q = sens["magnitudes_base"]
        nivel, texto = spec["riesgo"](params, q, execs)
        by = {e["metodo"]: e for e in execs}
        out["analisis"] = {
            "sensibilidad": sens,
            "graficos": spec["charts"](params, by) + charts_generic(execs),
            "conclusiones": build_conclusions(caso_key, params, execs, sens, nivel, texto),
        }
    return clean(out)


# =====================================================================
# Persistencia, carga y replay
# =====================================================================
def persist_simulation(conn, escenario_id, usuario_equipo, run):
    cur = conn.cursor()
    cur.execute("INSERT INTO simulacion(escenario_id, usuario_equipo, estado) VALUES (?,?,?)",
                (escenario_id, usuario_equipo, "EN_CURSO"))
    sim_id = cur.lastrowid
    for i, e in enumerate(run["ejecuciones"]):
        cur.execute("INSERT INTO ejecucion_metodo(simulacion_id, metodo, tolerancia, paso, max_iter, convergio, "
                    "tiempo_ms) VALUES (?,?,?,?,?,?,?)",
                    (sim_id, e["metodo"], clean(e["tolerancia"]), clean(e["paso"]), e["max_iter"],
                     1 if e["convergio"] else 0, clean(e["tiempo_ms"])))
        ej_id = cur.lastrowid
        cur.executemany(
            "INSERT INTO iteracion_resultado(ejecucion_id, numero, aproximacion_json, residual, error_abs, error_rel) "
            "VALUES (?,?,?,?,?,?)",
            [(ej_id, h["numero"], jdump(h["aproximacion"]), clean(h["residual"]), clean(h["error_abs"]),
              clean(h["error_rel"])) for h in e["historial"]])
        metr = dict(e["metricas"])
        metr.update({"config": e["config"], "familia": e["familia"], "descripcion": e["descripcion"],
                     "referencia_valor": e["referencia"]["valor"]})
        if i == 0 and run.get("analisis"):
            metr["analisis_global"] = run["analisis"]
        cur.execute("INSERT INTO resultado_resumen(ejecucion_id, referencia, valor_json, metrica_error_json, "
                    "interpretacion_numerica, interpretacion_problema) VALUES (?,?,?,?,?,?)",
                    (ej_id, e["referencia"]["descripcion"], jdump(e["resultado"]), jdump(metr),
                     e["interpretacion_numerica"], e["interpretacion_problema"]))
    estado = "COMPLETADA" if all(e["convergio"] for e in run["ejecuciones"]) else "COMPLETADA_CON_ADVERTENCIAS"
    cur.execute("UPDATE simulacion SET estado=? WHERE id=?", (estado, sim_id))
    conn.commit()
    return sim_id, estado


def list_cases(conn):
    out = []
    for c in conn.execute("SELECT * FROM caso_estudio ORDER BY id"):
        escs = []
        for e in conn.execute("SELECT * FROM escenario WHERE caso_id=? ORDER BY id", (c["id"],)):
            params = jload(e["parametros_json"])
            escs.append({"id": e["id"], "tipo": e["tipo"], "fuente_datos": e["fuente_datos"],
                         "parametros": params, "metodos": method_catalog(params["caso_key"], params)})
        out.append({"id": c["id"], "nombre": c["nombre"], "modelo_version": c["modelo_version"],
                    "descripcion": c["descripcion"], "escenarios": escs})
    return clean(out)


def list_simulations(conn):
    rows = conn.execute(
        "SELECT s.id, s.fecha, s.usuario_equipo, s.estado, e.id AS escenario_id, e.tipo, c.id AS caso_id, "
        "c.nombre AS caso, (SELECT COUNT(*) FROM ejecucion_metodo m WHERE m.simulacion_id=s.id) AS n_ejecuciones, "
        "(SELECT COALESCE(SUM(convergio),0) FROM ejecucion_metodo m WHERE m.simulacion_id=s.id) AS n_convergieron "
        "FROM simulacion s JOIN escenario e ON e.id=s.escenario_id JOIN caso_estudio c ON c.id=e.caso_id "
        "ORDER BY s.id DESC").fetchall()
    return [dict(r) for r in rows]


def load_simulation(conn, sim_id):
    s = conn.execute(
        "SELECT s.*, e.tipo, e.parametros_json, e.fuente_datos, e.caso_id, c.nombre AS caso_nombre "
        "FROM simulacion s JOIN escenario e ON e.id=s.escenario_id JOIN caso_estudio c ON c.id=e.caso_id "
        "WHERE s.id=?", (sim_id,)).fetchone()
    if not s:
        return None
    execs, analisis = [], None
    for m in conn.execute("SELECT * FROM ejecucion_metodo WHERE simulacion_id=? ORDER BY id", (sim_id,)):
        its = [{"numero": r["numero"], "aproximacion": jload(r["aproximacion_json"]), "residual": r["residual"],
                "error_abs": r["error_abs"], "error_rel": r["error_rel"]}
               for r in conn.execute("SELECT * FROM iteracion_resultado WHERE ejecucion_id=? ORDER BY numero, id",
                                     (m["id"],))]
        rs = conn.execute("SELECT * FROM resultado_resumen WHERE ejecucion_id=?", (m["id"],)).fetchone()
        metr = jload(rs["metrica_error_json"]) if rs else {}
        if metr and "analisis_global" in metr:
            analisis = metr.pop("analisis_global")
        execs.append({"id": m["id"], "metodo": m["metodo"], "tolerancia": m["tolerancia"], "paso": m["paso"],
                      "max_iter": m["max_iter"], "convergio": bool(m["convergio"]), "tiempo_ms": m["tiempo_ms"],
                      "iteraciones": its,
                      "resumen": {"referencia": rs["referencia"], "valor": jload(rs["valor_json"]),
                                  "metricas": metr, "interpretacion_numerica": rs["interpretacion_numerica"],
                                  "interpretacion_problema": rs["interpretacion_problema"]} if rs else None})
    return {"simulacion": {"id": s["id"], "escenario_id": s["escenario_id"], "fecha": s["fecha"],
                           "usuario_equipo": s["usuario_equipo"], "estado": s["estado"]},
            "caso": {"id": s["caso_id"], "nombre": s["caso_nombre"]},
            "escenario": {"id": s["escenario_id"], "tipo": s["tipo"], "fuente_datos": s["fuente_datos"],
                          "parametros": jload(s["parametros_json"])},
            "ejecuciones": execs, "analisis": analisis}


def replay_simulation(conn, sim_id):
    """Recalcula cada ejecución desde la BD (escenario + configuración guardada) y compara."""
    data = load_simulation(conn, sim_id)
    if data is None:
        return None
    params = data["escenario"]["parametros"]
    tasks = {t["metodo"]: t for t in CASES[params["caso_key"]]["tasks"](params)}
    detalle, todo_ok = [], True
    for e in data["ejecuciones"]:
        metr = e["resumen"]["metricas"] if e["resumen"] else {}
        cfg = metr.get("config", {})
        task = tasks.get(e["metodo"])
        if task is None or e["resumen"] is None:
            detalle.append({"metodo": e["metodo"], "coincide": False, "motivo": "método no reproducible"})
            todo_ok = False
            continue
        new = execute_task(task, _coerce_cfg(cfg))
        tol = max(e["tolerancia"] or 0.0, 1e-9)
        d = diff_rel(clean(new["resultado"]), e["resumen"]["valor"])
        ok = bool(d <= tol and new["convergio"] == e["convergio"]
                  and new["iteraciones_totales"] == len(e["iteraciones"]))
        todo_ok &= ok
        detalle.append({"metodo": e["metodo"], "coincide": ok, "diferencia_relativa": clean(d),
                        "tolerancia_usada": tol, "convergio_original": e["convergio"],
                        "convergio_replay": new["convergio"], "iteraciones_original": len(e["iteraciones"]),
                        "iteraciones_replay": new["iteraciones_totales"],
                        "tiempo_ms_original": e["tiempo_ms"], "tiempo_ms_replay": new["tiempo_ms"]})
    return {"simulacion_id": sim_id, "coincide": bool(todo_ok), "ejecuciones": detalle}


# =====================================================================
# CLI
# =====================================================================
if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Inicializa simtele_risk.db y precarga los casos de estudio.")
    ap.add_argument("--reset", action="store_true", help="Elimina y recrea la base de datos.")
    ap.add_argument("--demo", action="store_true", help="Ejecuta los 12 escenarios y muestra un resumen.")
    args = ap.parse_args()
    conn = init_db(reset=args.reset)
    nc = conn.execute("SELECT COUNT(*) FROM caso_estudio").fetchone()[0]
    ne = conn.execute("SELECT COUNT(*) FROM escenario").fetchone()[0]
    print(f"BD lista en {DB_PATH}: {nc} casos, {ne} escenarios.")
    if args.demo:
        for case in list_cases(conn):
            for esc in case["escenarios"]:
                run = run_case(esc["parametros"]["caso_key"], esc["parametros"])
                con = run["analisis"]["conclusiones"]
                print(f"\n=== {case['nombre']} / {esc['tipo']} — riesgo {con['nivel_riesgo']} ===")
                for e in run["ejecuciones"]:
                    print(f"  {e['metodo']:<28} conv={str(e['convergio']):<5} it={e['iteraciones_totales']:<5} "
                          f"err_abs={g(e['metricas']['error_abs_final'])}")
    conn.close()
