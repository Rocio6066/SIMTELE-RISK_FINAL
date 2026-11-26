"""
SIMTELE-RISK :: error_analysis.py
Métricas de error, residuales y diagnóstico de matrices.
Todas las funciones aceptan escalares o arreglos (se usa norma Euclidiana
cuando el argumento es un vector).
"""
import numpy as np

_TINY = 1e-300  # umbral para considerar que una referencia vale cero


class ErrorAnalyzer:
    """Colección de métodos estáticos para cuantificar error numérico."""

    # ------------------------------------------------------------------
    # Errores respecto a una referencia
    # ------------------------------------------------------------------
    @staticmethod
    def absolute_error(ref, approx):
        """|ref - approx|  (escalar)  o  ||ref - approx||_2  (vector)."""
        diff = np.asarray(ref, dtype=float) - np.asarray(approx, dtype=float)
        return float(np.linalg.norm(diff.ravel(), 2))

    @staticmethod
    def relative_error(ref, approx):
        """
        ||ref - approx|| / ||ref||.
        Si ||ref|| ~ 0 el error relativo no está definido; para evitar la
        división por cero se devuelve el error absoluto (sentido práctico:
        el error relativo degenera al absoluto cuando la referencia es 0).
        """
        ref_norm = float(np.linalg.norm(np.asarray(ref, dtype=float).ravel(), 2))
        abs_err = ErrorAnalyzer.absolute_error(ref, approx)
        if ref_norm <= _TINY:
            return abs_err
        return abs_err / ref_norm

    @staticmethod
    def percentage_error(ref, approx):
        """Error relativo expresado en porcentaje."""
        return 100.0 * ErrorAnalyzer.relative_error(ref, approx)

    # ------------------------------------------------------------------
    # Residuales
    # ------------------------------------------------------------------
    @staticmethod
    def residual_scalar(func, x):
        """|f(x)| para ecuaciones no lineales f(x) = 0."""
        return float(abs(func(x)))

    @staticmethod
    def residual_vector(A, x, b):
        """||b - A x||_2 para sistemas lineales."""
        A = np.asarray(A, dtype=float)
        x = np.asarray(x, dtype=float).ravel()
        b = np.asarray(b, dtype=float).ravel()
        return float(np.linalg.norm(b - A @ x, 2))

    # ------------------------------------------------------------------
    # Diagnóstico de matrices
    # ------------------------------------------------------------------
    @staticmethod
    def condition_number(A):
        """
        kappa(A) = ||A||_2 * ||A^{-1}||_2.
        Devuelve float('inf') si A es singular (o no cuadrada).
        """
        A = np.asarray(A, dtype=float)
        if A.ndim != 2 or A.shape[0] != A.shape[1]:
            return float("inf")
        try:
            A_inv = np.linalg.inv(A)
        except np.linalg.LinAlgError:
            return float("inf")
        kappa = np.linalg.norm(A, 2) * np.linalg.norm(A_inv, 2)
        return float(kappa) if np.isfinite(kappa) else float("inf")

    @staticmethod
    def is_spd(A, sym_tol=1e-10):
        """
        True si A es Simétrica Definida Positiva:
        simétrica (dentro de sym_tol relativa) y con factorización de
        Cholesky exitosa (todos los autovalores > 0).
        """
        A = np.asarray(A, dtype=float)
        if A.ndim != 2 or A.shape[0] != A.shape[1]:
            return False
        if not np.all(np.isfinite(A)):
            return False
        scale = max(1.0, float(np.max(np.abs(A))))
        if not np.allclose(A, A.T, rtol=0.0, atol=sym_tol * scale):
            return False
        try:
            np.linalg.cholesky((A + A.T) / 2.0)
            return True
        except np.linalg.LinAlgError:
            return False
