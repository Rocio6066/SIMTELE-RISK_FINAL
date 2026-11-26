-- =====================================================================
-- SIMTELE-RISK :: schema.sql  (compatible con SQLite 3)
-- =====================================================================
PRAGMA foreign_keys = ON;

-- 1. Caso de estudio ---------------------------------------------------
CREATE TABLE IF NOT EXISTS caso_estudio (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre         TEXT NOT NULL UNIQUE,
    modelo_version TEXT NOT NULL DEFAULT '1.0',
    descripcion    TEXT
);

-- 2. Escenario (NORMAL / ESTRES / MAL_CONDICIONADO) ---------------------
CREATE TABLE IF NOT EXISTS escenario (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    caso_id          INTEGER NOT NULL,
    tipo             TEXT NOT NULL
                     CHECK (tipo IN ('NORMAL', 'ESTRES', 'MAL_CONDICIONADO')),
    parametros_json  TEXT NOT NULL,
    fuente_datos     TEXT NOT NULL DEFAULT 'sintetico',
    FOREIGN KEY (caso_id) REFERENCES caso_estudio(id) ON DELETE CASCADE,
    UNIQUE (caso_id, tipo)
);

-- 3. Simulación ---------------------------------------------------------
CREATE TABLE IF NOT EXISTS simulacion (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    escenario_id   INTEGER NOT NULL,
    fecha          TEXT NOT NULL DEFAULT (datetime('now')),
    usuario_equipo TEXT,
    estado         TEXT NOT NULL DEFAULT 'PENDIENTE',
    FOREIGN KEY (escenario_id) REFERENCES escenario(id) ON DELETE CASCADE
);

-- 4. Ejecución de un método numérico -----------------------------------
CREATE TABLE IF NOT EXISTS ejecucion_metodo (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    simulacion_id INTEGER NOT NULL,
    metodo        TEXT NOT NULL,
    tolerancia    REAL,
    paso          REAL,
    max_iter      INTEGER,
    convergio     INTEGER NOT NULL DEFAULT 0 CHECK (convergio IN (0, 1)),
    tiempo_ms     REAL,
    FOREIGN KEY (simulacion_id) REFERENCES simulacion(id) ON DELETE CASCADE
);

-- 5. Resultado por iteración -------------------------------------------
CREATE TABLE IF NOT EXISTS iteracion_resultado (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    ejecucion_id      INTEGER NOT NULL,
    numero            INTEGER NOT NULL,
    aproximacion_json TEXT NOT NULL,
    residual          REAL,
    error_abs         REAL,
    error_rel         REAL,
    FOREIGN KEY (ejecucion_id) REFERENCES ejecucion_metodo(id) ON DELETE CASCADE
);

-- 6. Resumen e interpretación ------------------------------------------
CREATE TABLE IF NOT EXISTS resultado_resumen (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    ejecucion_id            INTEGER NOT NULL,
    referencia              TEXT,
    valor_json              TEXT NOT NULL,
    metrica_error_json      TEXT,
    interpretacion_numerica TEXT,
    interpretacion_problema TEXT,
    FOREIGN KEY (ejecucion_id) REFERENCES ejecucion_metodo(id) ON DELETE CASCADE
);

-- Índices de apoyo -------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_escenario_caso     ON escenario(caso_id);
CREATE INDEX IF NOT EXISTS idx_simulacion_esc     ON simulacion(escenario_id);
CREATE INDEX IF NOT EXISTS idx_ejecucion_sim      ON ejecucion_metodo(simulacion_id);
CREATE INDEX IF NOT EXISTS idx_iteracion_ejec     ON iteracion_resultado(ejecucion_id, numero);
CREATE INDEX IF NOT EXISTS idx_resumen_ejec       ON resultado_resumen(ejecucion_id);
