# SIMTELE-RISK

Aplicación web académica para estudiar y comparar métodos numéricos aplicados a cuatro problemas de riesgo en un sistema de teleférico: detención de emergencia, deterioro mecánico, oscilaciones por viento y reconstrucción de sensores.

El proyecto permite ejecutar los casos en condiciones **NORMAL**, **ESTRÉS** y **MAL CONDICIONADO**, modificar parámetros, analizar el error y la estabilidad, interpretar los resultados desde el punto de vista operativo y guardar o reproducir experimentos.

> **Alcance:** SIMTELE-RISK utiliza modelos y datos sintéticos con fines educativos. No es una herramienta certificada para controlar, operar ni determinar la seguridad de un teleférico real.

## Propósito y reto

El objetivo es resolver problemas matemáticos, comprobar las soluciones obtenidas con métodos numéricos y explicar qué significan para el caso de estudio. La teoría de errores es transversal: el análisis considera tanto la calidad numérica del cálculo como sus implicaciones técnicas.

En particular, se busca distinguir entre:

- **Error:** diferencia entre una aproximación y una solución de referencia, cuando esta está disponible.
- **Residual:** cuánto incumple la aproximación la ecuación original. Un residual pequeño no siempre garantiza un error pequeño, especialmente en problemas mal condicionados.
- **Convergencia y estabilidad:** si el método se acerca a una solución y si los parámetros de cálculo permiten confiar en ella.
- **Interpretación del problema:** cómo se compara el resultado con límites operativos sintéticos y qué advertencias merece.

## Módulos y modelos

Cada caso ofrece tres escenarios precargados. Los parámetros se pueden modificar desde la interfaz; el backend conserva las ejecuciones y los análisis resultantes.

| Módulo | Problema y métodos que ejecuta el backend |
| --- | --- |
| **Detención de emergencia** | Modelo de frenado \(v'=-a-kv\). Calcula el tiempo de parada con bisección, Newton-Raphson y secante; integra la EDO con RK2 y RK4; estima la distancia de frenado mediante trapecios, Simpson 1/3 y Romberg. |
| **Deterioro mecánico y mantenimiento** | Resuelve el sistema de desplazamientos de apoyos \(Ku=F\) con Jacobi, Gauss-Seidel, LU con pivoteo parcial y gradiente conjugado. Reconstruye el desgaste del cable a partir de mediciones usando interpolación de Lagrange, Newton por diferencias divididas y spline cúbico natural. |
| **Oscilaciones por viento** | Modela la respuesta de un oscilador forzado y amortiguado. Compara RK2 y RK4 para la EDO, y trapecios, Simpson 1/3 y Romberg para la carga acumulada del viento. Incluye un escenario con paso temporal inestable. |
| **Reconstrucción de sensores** | Reconstruye lecturas faltantes mediante Lagrange, Newton por diferencias divididas y spline cúbico natural. También compara bisección, Newton-Raphson y secante para corregir una lectura usando una curva de calibración. |

### Escenarios

- **NORMAL:** condiciones nominales y datos sintéticos de referencia.
- **ESTRÉS:** condiciones operativas exigentes, como mayor carga, desgaste, ruido o cercanía a resonancia.
- **MAL CONDICIONADO:** parámetros que exponen limitaciones numéricas, como matrices con alto número de condición, raíces sensibles o un paso temporal inadecuado.

Los valores concretos de cada escenario y la generación de datos están definidos en `backend/seed_and_cases.py`. Son ejemplos deterministas o reproducibles con semillas, no datos instrumentales reales.

## Funcionalidades

- Panel de inicio con acceso a los cuatro módulos.
- Selector de escenario y edición de parámetros antes de simular.
- Comparación de métodos: resultado, referencia, errores, residual, convergencia, sensibilidad y tiempo de ejecución.
- Gráficos de las soluciones y de la convergencia, más un inspector de iteraciones.
- Conclusiones numéricas y técnicas asociadas al caso.
- Historial persistente en SQLite cuando el backend está activo; apertura y reproducción de simulaciones guardadas.
- Modo de respaldo automático con cálculos/datos mock y almacenamiento en `localStorage` del navegador si no se puede contactar con el backend. Este historial es local al navegador y no comparte ni sincroniza los registros de SQLite.
- API Flask con CORS para conectar frontend y backend durante el desarrollo.

## Arquitectura

```text
MN/
├── README.md
├── backend/
│   ├── app.py                 # API Flask
│   ├── seed_and_cases.py      # casos, escenarios, orquestación, análisis y persistencia
│   ├── numerical_methods.py   # algoritmos numéricos
│   ├── error_analysis.py      # errores, residuales y diagnósticos
│   ├── schema.sql             # esquema SQLite
│   ├── requirements.txt
│   └── simtele_risk.db        # base de datos local
└── frontend/
    └── simtele-risk/
        ├── package.json
        └── src/               # interfaz React + TypeScript
```

### Tecnologías

- **Frontend:** React, TypeScript, Vite, Tailwind CSS, Recharts y Lucide.
- **Backend:** Python, Flask, Flask-CORS y NumPy.
- **Persistencia:** SQLite.

Los algoritmos numéricos principales están implementados en `backend/numerical_methods.py`. NumPy se utiliza para arreglos, operaciones auxiliares y referencias de comparación; el módulo declara que no usa `numpy.linalg.solve` para implementar los algoritmos numéricos propios. Las soluciones de referencia se calculan por separado cuando corresponde.

## Requisitos

- Python 3 instalado y disponible como `python` en PowerShell.
- Node.js y npm compatibles con la versión de Vite declarada en `frontend/simtele-risk/package-lock.json`.
- PowerShell en Windows (o una terminal equivalente, ajustando los comandos de activación del entorno virtual).

## Puesta en marcha en Windows

Ejecuta cada sección en una terminal independiente desde la carpeta del proyecto.

### 1. Preparar e iniciar el backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

El servidor queda disponible en `http://localhost:5000`. Al iniciar, crea las tablas si no existen y precarga los cuatro casos y sus tres escenarios. La base de datos se ubica en `backend/simtele_risk.db`.

Si PowerShell bloquea la activación del entorno virtual, puedes invocar directamente el ejecutable del entorno en lugar de activarlo:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

### 2. Instalar e iniciar el frontend

En otra terminal, desde la raíz del proyecto:

```powershell
cd frontend\simtele-risk
npm ci
npm run dev
```

Abre la URL que Vite indique en la terminal (habitualmente `http://localhost:5173`).

### URL del backend

Por defecto, el frontend consulta `http://localhost:5000`. Para utilizar otra dirección, crea `frontend/simtele-risk/.env` con:

```dotenv
VITE_API_URL=http://localhost:5000
```

Reinicia Vite después de modificar el archivo `.env`. La dirección debe ser el origen del backend, sin añadir rutas como `/api`.

## Uso de la aplicación

1. Abre uno de los cuatro módulos desde la pantalla de inicio.
2. Selecciona **NORMAL**, **ESTRÉS** o **MAL CONDICIONADO**.
3. Revisa o ajusta los parámetros y completa el nombre del equipo/usuario.
4. Pulsa **Ejecutar y Guardar Simulación**.
5. Compara métodos, inspecciona iteraciones y gráficos, y lee ambas conclusiones.
6. Desde **Historial de Experimentos**, abre un registro o usa **Relanzar y Verificar** para comprobar la reproducibilidad.

Si el backend no responde, la interfaz muestra un aviso y cambia al modo mock. En ese modo la simulación puede seguir utilizándose, pero el historial es independiente del backend y se conserva en el almacenamiento local del navegador.

## API del backend

La API se sirve desde `http://localhost:5000`:

| Método | Ruta | Descripción |
| --- | --- | --- |
| `GET` | `/api/cases` | Lista los casos, escenarios, parámetros y métodos disponibles. |
| `POST` | `/api/simulate` | Ejecuta y guarda una simulación. La interfaz envía `caso_id`, `escenario_tipo`, `parametros` y `usuario_equipo`. |
| `GET` | `/api/simulations` | Lista el historial de simulaciones guardadas. |
| `GET` | `/api/simulations/<id>` | Devuelve el detalle de una simulación. |
| `POST` | `/api/simulations/<id>/replay` | Recalcula las ejecuciones guardadas y compara sus resultados. |

El endpoint de simulación también acepta seleccionar un escenario mediante `escenario_id`, o mediante `caso_id` y `tipo`. Puede recibir opciones comunes en `config`, una lista de métodos en `metodos` y ajustes individuales en `por_metodo`.

Ejemplo PowerShell para comprobar que el backend responde:

```powershell
Invoke-RestMethod http://localhost:5000/api/cases
```

## Base de datos e inicialización

El esquema está en `backend/schema.sql`. Almacena casos y escenarios, simulaciones, ejecuciones por método, historial de iteraciones y resúmenes con métricas e interpretaciones. Las claves foráneas están habilitadas por la aplicación.

También se puede inicializar la base de datos o ejecutar una demostración desde `backend`:

```powershell
python seed_and_cases.py
python seed_and_cases.py --demo
```

`--demo` ejecuta los 12 pares de caso/escenario y muestra un resumen en la terminal. **No uses `--reset` si necesitas conservar el historial:** ese argumento elimina y recrea el archivo de base de datos.

## Métricas numéricas

El backend calcula y presenta, según la familia del método:

- Error absoluto y relativo respecto a una referencia analítica, exacta o de comparación.
- Residual de ecuaciones escalares y de sistemas lineales.
- Historial de aproximaciones por iteración o paso temporal.
- Convergencia, tiempo de ejecución y parámetros usados.
- Número de condición y propiedades relevantes de matrices, cuando aplica.
- Sensibilidad de magnitudes del problema ante perturbaciones de parámetros.
- Advertencias de estabilidad y de interpretación técnica.

Cuando la referencia es cero, el error relativo no está definido matemáticamente; el analizador utiliza el error absoluto como alternativa práctica. En consecuencia, interpreta las métricas junto con el residual y el contexto del método, no como indicadores intercambiables.

## Construcción y comprobaciones del frontend

Desde `frontend/simtele-risk`:

```powershell
npm run build
npm run lint
```

Para previsualizar el bundle de producción después de construirlo:

```powershell
npm run preview
```

El backend no declara una suite de pruebas automatizada en sus dependencias. Se puede verificar la inicialización de casos con `python seed_and_cases.py` y ejecutar los escenarios con `python seed_and_cases.py --demo`.

## Limitaciones conocidas

- Los casos usan modelos simplificados y datos sintéticos; no representan una validación de ingeniería ni reemplazan mediciones.
- Un resultado marcado como convergente no significa automáticamente que sea físicamente aceptable. Hay que revisar error, residual, estabilidad, condicionamiento y límites del escenario.
- El modo mock no persiste datos en SQLite ni verifica el backend: conserva su historial solo en `localStorage`.
- Los valores precargados de la base de datos se insertan si faltan. Para reconstruirla desde cero, usa `--reset` únicamente si aceptas perder las simulaciones guardadas.
