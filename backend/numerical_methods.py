"""
SIMTELE-RISK :: numerical_methods.py
Métodos numéricos implementados desde cero (numpy solo como contenedor de
arreglos; no se usa scipy ni numpy.linalg.solve en los métodos).

Todas las funciones devuelven:
{
  "resultado": ..., "convergio": bool, "iteraciones_totales": int,
  "tiempo_ms": float,
  "historial": [{"numero", "aproximacion", "residual", "error_abs", "error_rel"}, ...]
}

Convención de errores en el historial:
  * Si se entrega referencia (x_ref, y_ref, val_ref, y_ref_func) el error es
    contra esa referencia.
  * Si no hay referencia, en métodos iterativos el error es el tamaño del paso
    (||x_k - x_{k-1}||) y su versión relativa.
  * Métodos directos/interpolación sin referencia reportan float('nan') en
    error_abs/error_rel (el orquestador debe sanear NaN antes de serializar).
"""
import time
import numpy as np

from error_analysis import ErrorAnalyzer

_NAN = float("nan")


# =====================================================================
# Utilidades internas
# =====================================================================
def _to_py(v):
    """Convierte ndarray / numpy scalars a tipos nativos serializables."""
    if v is None:
        return None
    if isinstance(v, np.ndarray):
        return v.tolist()
    if isinstance(v, (np.floating, np.integer)):
        return v.item()
    return v


def _ms(t_start):
    return float((time.perf_counter() - t_start) * 1000.0)


def _pack(resultado, convergio, iteraciones, t_start, historial):
    return {
        "resultado": _to_py(resultado),
        "convergio": bool(convergio),
        "iteraciones_totales": int(iteraciones),
        "tiempo_ms": _ms(t_start),
        "historial": historial,
    }


def _fail(t_start, resultado=None):
    return _pack(resultado, False, 0, t_start, [])


def _entry(numero, aprox, residual, e_abs, e_rel):
    return {
        "numero": int(numero),
        "aproximacion": _to_py(aprox),
        "residual": float(residual),
        "error_abs": float(e_abs),
        "error_rel": float(e_rel),
    }


def _errors(approx, ref, prev):
    """(error_abs, error_rel) contra ref; si no hay ref, contra el paso previo."""
    approx = np.asarray(approx, dtype=float)
    if ref is not None:
        return (ErrorAnalyzer.absolute_error(ref, approx),
                ErrorAnalyzer.relative_error(ref, approx))
    if prev is None:
        return _NAN, _NAN
    return (ErrorAnalyzer.absolute_error(prev, approx),
            ErrorAnalyzer.relative_error(approx, prev))


def _prep_linear(A, b, x0):
    A = np.array(A, dtype=float)
    b = np.array(b, dtype=float).ravel()
    n = b.size
    if A.ndim != 2 or A.shape != (n, n):
        raise ValueError("A debe ser cuadrada y compatible con b.")
    x = np.zeros(n) if x0 is None else np.array(x0, dtype=float).ravel()
    if x.size != n:
        raise ValueError("x0 debe tener la misma dimensión que b.")
    return A, b, x


# =====================================================================
# 1. SISTEMAS LINEALES
# =====================================================================
def solve_jacobi(A, b, x0=None, tol=1e-8, max_iter=500, x_ref=None):
    """Jacobi: x^{k+1} = D^{-1} (b - (L+U) x^k). Convergencia si ||r|| <= tol*max(1,||b||)."""
    t_start = time.perf_counter()
    A, b, x = _prep_linear(A, b, x0)
    d = np.diag(A).copy()
    if np.any(d == 0.0):
        return _fail(t_start, x)
    R = A - np.diagflat(d)
    thr = tol * max(1.0, float(np.linalg.norm(b)))
    hist, conv = [], False
    with np.errstate(all="ignore"):
        for k in range(1, int(max_iter) + 1):
            x_new = (b - R @ x) / d
            if not np.all(np.isfinite(x_new)):
                break  # divergencia
            res = ErrorAnalyzer.residual_vector(A, x_new, b)
            e_abs, e_rel = _errors(x_new, x_ref, x)
            hist.append(_entry(k, x_new, res, e_abs, e_rel))
            x = x_new
            if res <= thr:
                conv = True
                break
    return _pack(x, conv, len(hist), t_start, hist)


def solve_gauss_seidel(A, b, x0=None, tol=1e-8, max_iter=500, x_ref=None):
    """Gauss-Seidel: usa componentes ya actualizadas dentro de la misma iteración."""
    t_start = time.perf_counter()
    A, b, x = _prep_linear(A, b, x0)
    n = b.size
    if np.any(np.diag(A) == 0.0):
        return _fail(t_start, x)
    thr = tol * max(1.0, float(np.linalg.norm(b)))
    hist, conv = [], False
    with np.errstate(all="ignore"):
        for k in range(1, int(max_iter) + 1):
            x_new = x.copy()
            for i in range(n):
                s_low = A[i, :i] @ x_new[:i]
                s_up = A[i, i + 1:] @ x[i + 1:]
                x_new[i] = (b[i] - s_low - s_up) / A[i, i]
            if not np.all(np.isfinite(x_new)):
                break
            res = ErrorAnalyzer.residual_vector(A, x_new, b)
            e_abs, e_rel = _errors(x_new, x_ref, x)
            hist.append(_entry(k, x_new, res, e_abs, e_rel))
            x = x_new
            if res <= thr:
                conv = True
                break
    return _pack(x, conv, len(hist), t_start, hist)


def solve_lu(A, b, x0=None, tol=1e-8, max_iter=1, x_ref=None):
    """
    Factorización LU (Doolittle) con pivoteo parcial: P A = L U.
    Método directo: x0, tol y max_iter se aceptan por uniformidad de firma.
    convergio=True si la matriz es no singular y la solución es finita.
    """
    t_start = time.perf_counter()
    A, b, _ = _prep_linear(A, b, x0)
    n = b.size
    U = A.copy()
    L = np.eye(n)
    perm = np.arange(n)
    with np.errstate(all="ignore"):
        for k in range(n):
            p = k + int(np.argmax(np.abs(U[k:, k])))
            if U[p, k] == 0.0:
                return _fail(t_start)  # singular
            if p != k:
                U[[k, p], :] = U[[p, k], :]
                perm[[k, p]] = perm[[p, k]]
                if k > 0:
                    L[[k, p], :k] = L[[p, k], :k]
            for i in range(k + 1, n):
                m = U[i, k] / U[k, k]
                L[i, k] = m
                U[i, k:] -= m * U[k, k:]
                U[i, k] = 0.0
        pb = b[perm]
        y = np.zeros(n)                       # L y = P b
        for i in range(n):
            y[i] = pb[i] - L[i, :i] @ y[:i]
        x = np.zeros(n)                       # U x = y
        for i in range(n - 1, -1, -1):
            x[i] = (y[i] - U[i, i + 1:] @ x[i + 1:]) / U[i, i]
    if not np.all(np.isfinite(x)):
        return _fail(t_start)
    res = ErrorAnalyzer.residual_vector(A, x, b)
    if x_ref is not None:
        e_abs, e_rel = _errors(x, x_ref, None)
    else:
        e_abs, e_rel = _NAN, _NAN
    hist = [_entry(1, x, res, e_abs, e_rel)]
    return _pack(x, True, 1, t_start, hist)


def solve_conjugate_gradient(A, b, x0=None, tol=1e-8, max_iter=500, x_ref=None):
    """Gradiente Conjugado. Requiere A simétrica definida positiva."""
    t_start = time.perf_counter()
    A, b, x = _prep_linear(A, b, x0)
    if not ErrorAnalyzer.is_spd(A):
        return _fail(t_start, x)  # A no es SPD -> CG no aplicable
    thr = tol * max(1.0, float(np.linalg.norm(b)))
    r = b - A @ x
    p = r.copy()
    rs_old = float(r @ r)
    hist, conv = [], False
    if np.sqrt(rs_old) <= thr:
        return _pack(x, True, 0, t_start, hist)
    with np.errstate(all="ignore"):
        for k in range(1, int(max_iter) + 1):
            Ap = A @ p
            denom = float(p @ Ap)
            if denom <= 0.0 or not np.isfinite(denom):
                break
            alpha = rs_old / denom
            x_new = x + alpha * p
            r = r - alpha * Ap
            res = ErrorAnalyzer.residual_vector(A, x_new, b)  # residual verdadero
            e_abs, e_rel = _errors(x_new, x_ref, x)
            hist.append(_entry(k, x_new, res, e_abs, e_rel))
            x = x_new
            if res <= thr:
                conv = True
                break
            rs_new = float(r @ r)
            p = r + (rs_new / rs_old) * p
            rs_old = rs_new
    return _pack(x, conv, len(hist), t_start, hist)


# =====================================================================
# 2. RAÍCES DE ECUACIONES  f(x) = 0
# =====================================================================
def _root_entry(k, x, fx, x_ref, prev, step_abs=None):
    res = abs(fx)
    if x_ref is not None:
        e_abs = abs(x - x_ref)
        e_rel = e_abs / abs(x_ref) if abs(x_ref) > 1e-300 else e_abs
    elif step_abs is not None:
        e_abs = step_abs
        e_rel = step_abs / abs(x) if abs(x) > 1e-300 else step_abs
    else:
        e_abs = abs(x - prev)
        e_rel = e_abs / abs(x) if abs(x) > 1e-300 else e_abs
    return _entry(k, float(x), res, e_abs, e_rel)


def root_bisection(f, df=None, a=None, b=None, x0=None, x1=None,
                   tol=1e-8, max_iter=100, x_ref=None):
    """Bisección sobre [a, b]. Requiere cambio de signo f(a)*f(b) <= 0."""
    t_start = time.perf_counter()
    a, b = float(a), float(b)
    fa, fb = float(f(a)), float(f(b))
    if fa == 0.0 or fb == 0.0:
        root = a if fa == 0.0 else b
        hist = [_entry(1, root, 0.0, 0.0 if x_ref is None else abs(root - x_ref),
                       0.0 if x_ref is None else abs(root - x_ref))]
        return _pack(root, True, 1, t_start, hist)
    if fa * fb > 0.0:
        return _fail(t_start)  # no hay intervalo de cambio de signo
    lo, hi = a, b
    hist, conv, c = [], False, 0.5 * (a + b)
    for k in range(1, int(max_iter) + 1):
        c = 0.5 * (lo + hi)
        fc = float(f(c))
        width = 0.5 * (hi - lo)
        hist.append(_root_entry(k, c, fc, x_ref, None, step_abs=width))
        if abs(fc) <= tol or width <= tol:
            conv = True
            break
        if fa * fc < 0.0:
            hi = c
        else:
            lo, fa = c, fc
    return _pack(c, conv, len(hist), t_start, hist)


def root_newton(f, df=None, a=None, b=None, x0=None, x1=None,
                tol=1e-8, max_iter=100, x_ref=None):
    """Newton-Raphson: x_{k+1} = x_k - f(x_k)/f'(x_k). Si df es None usa diferencias centrales."""
    t_start = time.perf_counter()
    if x0 is None:
        x0 = 0.5 * (float(a) + float(b)) if a is not None and b is not None else 0.0
    if df is None:
        def df(x, _h=1e-6):
            return (f(x + _h) - f(x - _h)) / (2.0 * _h)
    x = float(x0)
    hist, conv = [], False
    with np.errstate(all="ignore"):
        for k in range(1, int(max_iter) + 1):
            fx, dfx = float(f(x)), float(df(x))
            if dfx == 0.0 or not np.isfinite(dfx):
                break  # derivada nula: Newton falla
            x_new = x - fx / dfx
            if not np.isfinite(x_new):
                break
            f_new = float(f(x_new))
            hist.append(_root_entry(k, x_new, f_new, x_ref, x))
            step = abs(x_new - x)
            x = x_new
            if abs(f_new) <= tol or step <= tol:
                conv = True
                break
    return _pack(x, conv, len(hist), t_start, hist)


def root_secant(f, df=None, a=None, b=None, x0=None, x1=None,
                tol=1e-8, max_iter=100, x_ref=None):
    """Secante con dos puntos iniciales x0, x1 (si faltan se usan a y b)."""
    t_start = time.perf_counter()
    if x0 is None:
        x0 = a
    if x1 is None:
        x1 = b
    if x0 is None or x1 is None:
        return _fail(t_start)
    xp, xc = float(x0), float(x1)
    fp, fc = float(f(xp)), float(f(xc))
    hist, conv = [], False
    with np.errstate(all="ignore"):
        for k in range(1, int(max_iter) + 1):
            den = fc - fp
            if den == 0.0:
                break
            x_new = xc - fc * (xc - xp) / den
            if not np.isfinite(x_new):
                break
            f_new = float(f(x_new))
            hist.append(_root_entry(k, x_new, f_new, x_ref, xc))
            step = abs(x_new - xc)
            xp, fp = xc, fc
            xc, fc = x_new, f_new
            if abs(f_new) <= tol or step <= tol:
                conv = True
                break
    return _pack(xc, conv, len(hist), t_start, hist)


# =====================================================================
# 3. INTERPOLACIÓN
# =====================================================================
def _interp_driver(eval_fn, xn, yn, x_eval, y_ref, t_start):
    """
    Evalúa eval_fn en x_eval. Historial: una entrada por punto evaluado.
    residual = max_i |P(x_i) - y_i| (condición de interpolación en los nodos).
    """
    scalar = np.ndim(x_eval) == 0
    xe = np.atleast_1d(np.asarray(x_eval, dtype=float))
    with np.errstate(all="ignore"):
        vals = np.asarray(eval_fn(xe), dtype=float)
        node_res = float(np.max(np.abs(np.asarray(eval_fn(xn), dtype=float) - yn)))
    ref = None if y_ref is None else np.atleast_1d(np.asarray(y_ref, dtype=float))
    hist = []
    for i, (xv, v) in enumerate(zip(xe, vals), start=1):
        if ref is not None:
            e_abs = ErrorAnalyzer.absolute_error(ref[i - 1], v)
            e_rel = ErrorAnalyzer.relative_error(ref[i - 1], v)
        else:
            e_abs, e_rel = _NAN, _NAN
        hist.append(_entry(i, float(v), node_res, e_abs, e_rel))
    ok = bool(np.all(np.isfinite(vals)))
    resultado = float(vals[0]) if scalar else vals
    return _pack(resultado, ok, len(hist), t_start, hist)


def _prep_nodes(x_nodes, y_nodes):
    x = np.array(x_nodes, dtype=float).ravel()
    y = np.array(y_nodes, dtype=float).ravel()
    if x.size != y.size or x.size < 2:
        raise ValueError("Se requieren al menos 2 nodos y x, y de igual longitud.")
    order = np.argsort(x)
    x, y = x[order], y[order]
    if np.any(np.diff(x) == 0.0):
        return None, None
    return x, y


def interp_lagrange(x_nodes, y_nodes, x_eval, y_ref=None):
    """Polinomio de Lagrange: P(x) = sum_i y_i prod_{j!=i} (x-x_j)/(x_i-x_j)."""
    t_start = time.perf_counter()
    xn, yn = _prep_nodes(x_nodes, y_nodes)
    if xn is None:
        return _fail(t_start)
    n = xn.size

    def evaluate(xe):
        xe = np.atleast_1d(np.asarray(xe, dtype=float))
        out = np.zeros_like(xe)
        for i in range(n):
            Li = np.ones_like(xe)
            for j in range(n):
                if j != i:
                    Li *= (xe - xn[j]) / (xn[i] - xn[j])
            out += yn[i] * Li
        return out

    return _interp_driver(evaluate, xn, yn, x_eval, y_ref, t_start)


def interp_newton_divided_diff(x_nodes, y_nodes, x_eval, y_ref=None):
    """Newton con diferencias divididas; evaluación anidada (tipo Horner)."""
    t_start = time.perf_counter()
    xn, yn = _prep_nodes(x_nodes, y_nodes)
    if xn is None:
        return _fail(t_start)
    n = xn.size
    coef = yn.copy()
    for j in range(1, n):
        coef[j:] = (coef[j:] - coef[j - 1:n - 1]) / (xn[j:] - xn[:n - j])

    def evaluate(xe):
        xe = np.atleast_1d(np.asarray(xe, dtype=float))
        p = np.full_like(xe, coef[-1])
        for k in range(n - 2, -1, -1):
            p = p * (xe - xn[k]) + coef[k]
        return p

    return _interp_driver(evaluate, xn, yn, x_eval, y_ref, t_start)


def interp_cubic_spline(x_nodes, y_nodes, x_eval, y_ref=None):
    """
    Spline cúbico natural (S''(x_0) = S''(x_n) = 0). El sistema tridiagonal
    para las segundas derivadas M_i se resuelve con el algoritmo de Thomas.
    Fuera del rango de nodos se extrapola con el primer/último segmento.
    """
    t_start = time.perf_counter()
    xn, yn = _prep_nodes(x_nodes, y_nodes)
    if xn is None:
        return _fail(t_start)
    n = xn.size
    h = np.diff(xn)
    M = np.zeros(n)
    if n > 2:
        m = n - 2
        lower = h[:-1].copy()                 # sub-diagonal
        diag = 2.0 * (h[:-1] + h[1:])
        upper = h[1:].copy()                  # super-diagonal
        rhs = 6.0 * ((yn[2:] - yn[1:-1]) / h[1:] - (yn[1:-1] - yn[:-2]) / h[:-1])
        # Thomas: eliminación hacia adelante
        for i in range(1, m):
            w = lower[i] / diag[i - 1]
            diag[i] -= w * upper[i - 1]
            rhs[i] -= w * rhs[i - 1]
        # sustitución hacia atrás
        sol = np.zeros(m)
        sol[-1] = rhs[-1] / diag[-1]
        for i in range(m - 2, -1, -1):
            sol[i] = (rhs[i] - upper[i] * sol[i + 1]) / diag[i]
        M[1:-1] = sol

    def evaluate(xe):
        xe = np.atleast_1d(np.asarray(xe, dtype=float))
        idx = np.clip(np.searchsorted(xn, xe, side="right") - 1, 0, n - 2)
        x0_, x1_ = xn[idx], xn[idx + 1]
        hi = h[idx]
        t1, t2 = x1_ - xe, xe - x0_
        return (M[idx] * t1 ** 3 / (6.0 * hi)
                + M[idx + 1] * t2 ** 3 / (6.0 * hi)
                + (yn[idx] / hi - M[idx] * hi / 6.0) * t1
                + (yn[idx + 1] / hi - M[idx + 1] * hi / 6.0) * t2)

    return _interp_driver(evaluate, xn, yn, x_eval, y_ref, t_start)


# =====================================================================
# 4. INTEGRACIÓN NUMÉRICA
# =====================================================================
def _fvals(f, xs):
    return np.array([float(f(float(x))) for x in xs], dtype=float)


def _trap(f, a, b, n):
    h = (b - a) / n
    ys = _fvals(f, a + h * np.arange(n + 1))
    return float(h * (ys.sum() - 0.5 * (ys[0] + ys[-1])))


def _simpson(f, a, b, n):
    h = (b - a) / n
    ys = _fvals(f, a + h * np.arange(n + 1))
    return float(h / 3.0 * (ys[0] + ys[-1] + 4.0 * ys[1:-1:2].sum() + 2.0 * ys[2:-1:2].sum()))


def _integ_result(rule, f, a, b, n, val_ref, t_start):
    """Historial de una entrada: residual = |I_n - I_2n| (estimador por refinamiento)."""
    with np.errstate(all="ignore"):
        val = rule(f, a, b, n)
        val_fine = rule(f, a, b, 2 * n)
    ok = bool(np.isfinite(val))
    if val_ref is not None:
        e_abs = ErrorAnalyzer.absolute_error(val_ref, val)
        e_rel = ErrorAnalyzer.relative_error(val_ref, val)
    else:
        e_abs, e_rel = _NAN, _NAN
    hist = [_entry(1, val, abs(val - val_fine), e_abs, e_rel)]
    return _pack(val, ok, 1, t_start, hist)


def integrate_trapezoid(f, a, b, n, val_ref=None):
    """Regla del trapecio compuesta con n subintervalos."""
    t_start = time.perf_counter()
    n = int(n)
    if n < 1:
        return _fail(t_start)
    return _integ_result(_trap, f, float(a), float(b), n, val_ref, t_start)


def integrate_simpson13(f, a, b, n, val_ref=None):
    """Simpson 1/3 compuesto. n debe ser par; si es impar se usa n+1."""
    t_start = time.perf_counter()
    n = int(n)
    if n < 1:
        return _fail(t_start)
    if n % 2 == 1:
        n += 1
    return _integ_result(_simpson, f, float(a), float(b), n, val_ref, t_start)


def integrate_romberg(f, a, b, n, val_ref=None):
    """
    Romberg con n niveles (filas) de extrapolación de Richardson sobre el
    trapecio: la fila k usa 2^k subintervalos (máx. 20 niveles).
    historial: una entrada por nivel con la diagonal R[k][k].
    """
    t_start = time.perf_counter()
    n = int(n)
    if n < 1 or n > 20:
        return _fail(t_start)
    a, b = float(a), float(b)
    with np.errstate(all="ignore"):
        R = [[_trap(f, a, b, 1)]]
        for k in range(1, n):
            hk = (b - a) / 2 ** k
            mids = a + hk * (2.0 * np.arange(1, 2 ** (k - 1) + 1) - 1.0)
            row = [0.5 * R[k - 1][0] + hk * float(_fvals(f, mids).sum())]
            for j in range(1, k + 1):
                row.append(row[j - 1] + (row[j - 1] - R[k - 1][j - 1]) / (4.0 ** j - 1.0))
            R.append(row)
        # trapecio con 2 subintervalos, para el residual del primer nivel
        t2 = 0.5 * R[0][0] + 0.5 * (b - a) * float(f(0.5 * (a + b)))
    hist = []
    for k in range(n):
        val = R[k][k]
        res = abs(R[k][k] - R[k][k - 1]) if k > 0 else abs(R[0][0] - t2)
        if val_ref is not None:
            e_abs = ErrorAnalyzer.absolute_error(val_ref, val)
            e_rel = ErrorAnalyzer.relative_error(val_ref, val)
        elif k > 0:
            e_abs = abs(val - R[k - 1][k - 1])
            e_rel = e_abs / abs(val) if abs(val) > 1e-300 else e_abs
        else:
            e_abs, e_rel = _NAN, _NAN
        hist.append(_entry(k + 1, val, res, e_abs, e_rel))
    final = R[n - 1][n - 1]
    return _pack(final, bool(np.isfinite(final)), n, t_start, hist)


# =====================================================================
# 5. ECUACIONES DIFERENCIALES ORDINARIAS  y' = f(t, y)
# =====================================================================
def _heun_step(F, t, y, h):
    k1 = F(t, y)
    k2 = F(t + h, y + h * k1)
    return y + 0.5 * h * (k1 + k2)


def _rk4_step(F, t, y, h):
    k1 = F(t, y)
    k2 = F(t + 0.5 * h, y + 0.5 * h * k1)
    k3 = F(t + 0.5 * h, y + 0.5 * h * k2)
    k4 = F(t + h, y + h * k3)
    return y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)


def _ode_driver(step_fn, f, t0, tf, y0, h, y_ref_func, t_start):
    t0, tf, h = float(t0), float(tf), float(h)
    if h <= 0.0 or tf <= t0:
        return _fail(t_start)
    y = np.array(y0, dtype=float)
    scalar = (y.ndim == 0)

    def F(t, yy):
        return np.asarray(f(t, yy if not scalar else float(yy)), dtype=float)

    def out(v):
        return float(v) if scalar else np.asarray(v, dtype=float).tolist()

    n_steps = int(np.ceil((tf - t0) / h - 1e-9))
    t = t0
    ts, ys, hist, ok = [t0], [out(y)], [], True
    with np.errstate(all="ignore"):
        for k in range(1, n_steps + 1):
            hk = min(h, tf - t)
            y_new = step_fn(F, t, y, hk)
            t_new = tf if k == n_steps else t + hk
            if not np.all(np.isfinite(y_new)):
                ok = False
                break
            # residual de la discretización: ||(y_{k}-y_{k-1})/h - f(t_k, y_k)||
            res = float(np.linalg.norm(((y_new - y) / hk - F(t_new, y_new)).ravel(), 2))
            if y_ref_func is not None:
                ref = np.asarray(y_ref_func(t_new), dtype=float)
                e_abs = ErrorAnalyzer.absolute_error(ref, y_new)
                e_rel = ErrorAnalyzer.relative_error(ref, y_new)
            else:
                e_abs, e_rel = _errors(y_new, None, y)
            hist.append(_entry(k, {"t": float(t_new), "y": out(y_new)}, res, e_abs, e_rel))
            ts.append(float(t_new))
            ys.append(out(y_new))
            t, y = t_new, y_new
    resultado = {"t": ts, "y": ys}
    return _pack(resultado, ok, len(hist), t_start, hist)


def ode_rk2(f, t0, tf, y0, h, y_ref_func=None):
    """Runge-Kutta de orden 2 (método de Heun / trapecio explícito)."""
    t_start = time.perf_counter()
    return _ode_driver(_heun_step, f, t0, tf, y0, h, y_ref_func, t_start)


def ode_rk4(f, t0, tf, y0, h, y_ref_func=None):
    """Runge-Kutta clásico de orden 4."""
    t_start = time.perf_counter()
    return _ode_driver(_rk4_step, f, t0, tf, y0, h, y_ref_func, t_start)
