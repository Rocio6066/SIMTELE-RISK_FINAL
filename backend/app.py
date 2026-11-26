"""
SIMTELE-RISK :: app.py
Servidor Flask (http://localhost:5000) con CORS habilitado.

Endpoints:
  GET  /api/cases
  POST /api/simulate
  GET  /api/simulations
  GET  /api/simulations/<id>
  POST /api/simulations/<id>/replay

Ejecutar:  python app.py
"""
from flask import Flask, jsonify, request
from flask_cors import CORS

import seed_and_cases as sc

app = Flask(__name__)
app.json.sort_keys = False
CORS(app)  # CORS abierto para el frontend en desarrollo

sc.init_db()  # crea simtele_risk.db y precarga los casos si no existen


def _json(payload, status=200):
    """jsonify saneando NaN/inf (JSON válido para el navegador)."""
    return jsonify(sc.clean(payload)), status


def _error(msg, status=400):
    return _json({"error": msg}, status)


@app.errorhandler(404)
def not_found(_):
    return _error("Recurso no encontrado.", 404)


@app.errorhandler(405)
def bad_method(_):
    return _error("Método HTTP no permitido.", 405)


@app.errorhandler(500)
def server_error(e):
    return _error(f"Error interno: {e}", 500)


# ---------------------------------------------------------------- casos
@app.get("/api/cases")
def api_cases():
    conn = sc.get_conn()
    try:
        return _json(sc.list_cases(conn))
    finally:
        conn.close()


# ---------------------------------------------------------------- simular
@app.post("/api/simulate")
def api_simulate():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return _error("Se esperaba un cuerpo JSON (objeto).")
    conn = sc.get_conn()
    try:
        esc = None
        tipo_esc = body.get("tipo") or body.get("escenario_tipo")
        if body.get("escenario_id") is not None:
            esc = conn.execute("SELECT * FROM escenario WHERE id=?", (body["escenario_id"],)).fetchone()
        elif body.get("caso_id") is not None and tipo_esc:
            tipo_norm = str(tipo_esc).upper().replace("É", "E").replace(" ", "_")
            esc = conn.execute("SELECT * FROM escenario WHERE caso_id=? AND tipo=?",
                               (body["caso_id"], tipo_norm)).fetchone()
        else:
            return _error("Indique 'escenario_id' o bien 'caso_id' y 'tipo'.")
        if esc is None:
            return _error("Escenario no encontrado.", 404)

        params = sc.jload(esc["parametros_json"])
        if isinstance(body.get("parametros"), dict):
            params.update(body["parametros"])

        config, metodos, por_metodo = body.get("config"), body.get("metodos"), body.get("por_metodo")
        if config is not None and not isinstance(config, dict):
            return _error("'config' debe ser un objeto.")
        if metodos is not None and not (isinstance(metodos, list) and all(isinstance(m, str) for m in metodos)):
            return _error("'metodos' debe ser una lista de nombres de método.")
        if por_metodo is not None and not isinstance(por_metodo, dict):
            return _error("'por_metodo' debe ser un objeto.")
        try:
            run = sc.run_case(params["caso_key"], params, config=config, metodos=metodos,
                              por_metodo=por_metodo, extras=True)
        except (ValueError, TypeError) as exc:
            return _error(str(exc))

        sim_id, estado = sc.persist_simulation(conn, esc["id"], body.get("usuario_equipo") or "anonimo", run)
        caso = conn.execute("SELECT nombre FROM caso_estudio WHERE id=?", (esc["caso_id"],)).fetchone()
        return _json({"simulacion_id": sim_id, "estado": estado, "caso": caso["nombre"],
                      "escenario": {"id": esc["id"], "tipo": esc["tipo"]},
                      "ejecuciones": run["ejecuciones"], "analisis": run["analisis"]}, 201)
    finally:
        conn.close()


# ---------------------------------------------------------------- historial
@app.get("/api/simulations")
def api_simulations():
    conn = sc.get_conn()
    try:
        return _json(sc.list_simulations(conn))
    finally:
        conn.close()


@app.get("/api/simulations/<int:sim_id>")
def api_simulation_detail(sim_id):
    conn = sc.get_conn()
    try:
        data = sc.load_simulation(conn, sim_id)
        if data is None:
            return _error("Simulación no encontrada.", 404)
        return _json(data)
    finally:
        conn.close()


@app.post("/api/simulations/<int:sim_id>/replay")
def api_simulation_replay(sim_id):
    conn = sc.get_conn()
    try:
        out = sc.replay_simulation(conn, sim_id)
        if out is None:
            return _error("Simulación no encontrada.", 404)
        return _json(out)
    finally:
        conn.close()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
