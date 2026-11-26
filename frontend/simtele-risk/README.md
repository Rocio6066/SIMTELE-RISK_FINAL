# SIMTELE-RISK — frontend

Interfaz web React + TypeScript servida por Vite. La guía principal del proyecto, incluidos los módulos, el backend, los escenarios y la configuración completa, está en [../../README.md](../../README.md).

## Desarrollo local

Desde esta carpeta:

```powershell
npm ci
npm run dev
```

Por defecto, el frontend consulta el backend en `http://localhost:5000`. Para cambiarlo, crea un archivo `.env` en esta carpeta:

```dotenv
VITE_API_URL=http://localhost:5000
```

## Comprobaciones y build

```powershell
npm run lint
npm run build
npm run preview
```

Consulta la guía principal para iniciar el backend Flask y para entender el modo mock cuando el backend no está disponible.
