# Deck at the Plate

Juego táctico de béisbol 1 contra 1 con cartas. Las cartas salen de estadísticas
reales de la MLB y cada jugada se resuelve con ellas.

| Servicio  | Tecnología                                | Dirección local                                    |
| --------- | ----------------------------------------- | -------------------------------------------------- |
| `pwa`     | React 19, TypeScript y Vite               | http://localhost:5173                              |
| `backend` | FastAPI, SQLAlchemy y Alembic (Python 3.11) | http://localhost:8000 (API en `/docs`)             |
| `db`      | PostgreSQL 15                             | `localhost:5432`, base `baseball_game`             |

## Requisitos

- Git y Docker con Docker Compose v2 (Docker Desktop ya lo incluye).
- Los puertos 5173, 8000 y 5432 libres.
- Acceso a internet: el catálogo de cartas se genera con datos de
  `statsapi.mlb.com` y `baseballsavant.mlb.com`.

No hace falta instalar Python, Node ni PostgreSQL.

## Instalación desde cero

Todos los comandos se ejecutan desde la raíz del repositorio y sirven igual en
PowerShell y en bash.

### 1. Clonar y configurar

```bash
git clone https://github.com/Marco-Rod/deck-at-the-plate.git
cd deck-at-the-plate
cp .env.example .env
```

Genera una clave aleatoria:

```bash
docker compose run --rm --no-deps backend python -c "import secrets; print(secrets.token_hex(32))"
```

Pégala en `.env` como valor de `JWT_SECRET_KEY`. Es la única variable de ese
archivo que Docker Compose lee: los datos de la base están fijos en
`docker-compose.yml`. No subas `.env` al repositorio.

### 2. Levantar los servicios

```bash
docker compose up -d --build
docker compose ps
```

Los tres servicios deben aparecer como `Up`, y `db` además como `healthy`.

### 3. Crear las tablas

```bash
docker compose exec backend alembic upgrade head
```

El backend no crea las tablas por su cuenta. Sin este paso, el registro y el
inicio de sesión fallan.

### 4. Generar las cartas

```bash
docker compose exec backend python -m etl.cli build-base-catalog --season 2026 --as-of 2026-09-27 --activate
```

Descarga la temporada, calcula las estadísticas y publica las cartas. Tarda
unos 45 minutos. Al terminar, el reporte debe decir `status=ACTIVE`. Hasta entonces no hay
franquicias para elegir ni sobre inicial.

`--as-of` es la fecha de corte de las estadísticas y debe ser de la misma
temporada.

### 5. Cargar el historial entre pitchers y bateadores (opcional)

```bash
docker compose exec backend python -m etl.cli import-career-matchups
```

Permite que cada duelo considere cómo le ha ido a ese bateador contra ese
pitcher en su carrera. Tarda unos 15 minutos. Sin este paso el juego funciona y usa las demás
estadísticas.

### 6. Jugar

Abre http://localhost:5173, crea una cuenta, elige una franquicia, abre el sobre
inicial y empieza una partida contra la CPU.

## Uso diario

| Acción                              | Comando                                                              |
| ----------------------------------- | -------------------------------------------------------------------- |
| Encender                            | `docker compose up -d`                                               |
| Apagar sin perder datos             | `docker compose down`                                                |
| Ver los registros                   | `docker compose logs -f backend pwa`                                 |
| Abrir la base de datos              | `docker compose exec db psql -U game_user -d baseball_game`          |

Los cambios en `backend/` y `pwa/` se recargan solos.

### Después de actualizar el código

```bash
git pull
docker compose up -d --build --renew-anon-volumes
docker compose exec backend alembic upgrade head
```

`--renew-anon-volumes` actualiza las dependencias de la PWA. No borra la base de
datos.

Las cartas ya publicadas no cambian al actualizar el código. Para generar otras,
repite el paso 4 con una fecha de corte distinta; las que ya tienen los usuarios
se conservan.

### Empezar otra vez desde cero

> **Atención:** esto borra la base de datos completa: usuarios, inventarios,
> partidas y cartas.

```bash
docker compose down --volumes --remove-orphans
```

Después repite la instalación desde el paso 2.

## Pruebas

Backend (usa SQLite en memoria, no toca tu base de datos):

```bash
docker compose exec backend pip install pytest pytest-asyncio
docker compose exec backend python -m pytest
```

`pytest` no está en `requirements.txt`, así que hay que instalarlo de nuevo cada
vez que se recrea el contenedor.

PWA:

```bash
docker compose exec pwa npm run test
docker compose exec pwa npm run typecheck
docker compose exec pwa npm run lint
```

## Problemas frecuentes

| Síntoma                                                      | Solución                                                                                                   |
| ------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------- |
| El backend no responde y registra `JWT_SECRET_KEY no está definida` | Falta `.env` o la clave está vacía. Complétala y ejecuta `docker compose up -d`.                           |
| Error `relation "..." does not exist`                        | Faltan migraciones: repite el paso 3.                                                                      |
| No aparecen franquicias al crear el equipo                   | Todavía no hay un catálogo `ACTIVE`: revisa el reporte del paso 4.                                         |
| `build-base-catalog` se interrumpió                          | Repite el mismo comando. Si la descarga ya había terminado, agrega `--skip-statcast` para no repetirla.    |
| `import-career-matchups` termina con error                   | Lo ya descargado queda guardado. Vuelve a ejecutarlo.                                                      |
| Al usar una carta táctica aparece «Carta táctica no encontrada» | Es un pendiente conocido: una instalación nueva no crea las cartas tácticas. El resto de la partida funciona. |
| `port is already allocated`                                  | Otro programa usa el puerto 5173, 8000 o 5432. Ciérralo y repite el paso 2.                                |

No uses los scripts de `backend/legacy/seeds` ni los `reset_*.py` y
`run_complete_reset.py` de `backend/`: son de una etapa anterior, y varios borran
la base de datos.

## Estructura

```text
backend/app/       API, reglas del juego y modelos
backend/etl/       Descarga de datos MLB y generación de cartas
backend/alembic/   Migraciones de la base de datos
backend/tests/     Pruebas del backend
pwa/               Aplicación web
docs/              Alcance, prioridades y guías vigentes
```

`frontend.OLD/` y `_archivo_documentacion_pre_etapa_etl_2026-10-11/` son material
histórico.

## Más información

- [Generación del catálogo de cartas](docs/ARRANQUE_CATALOGO_BASE_V1.md):
  revisión antes de publicar, reintentos y cortes nuevos.
- [Alcance de la V1](docs/ALCANCE_V1_GAMEPLAY_Y_ETL.md)
- [Prioridades de la V1](docs/PRIORIZACION_V1.md)
