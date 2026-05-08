# Code Review Adversarial — User Management API

> Revisor: Principal Engineer (proceso de selección).
> Modo: adversarial. Sin cumplidos gratuitos. Todo lo aquí señalado se respalda con `archivo:línea`.
> Fecha: 2026-05-08.

---

## 1. Arquitectura y Capas

**Verificación de la afirmación "hexagonal":**

- `src/domain/` *casi* es puro. `entities/user.py:7` importa `InvalidUserData` (excepción del propio dominio) y `Role` (value object propio). Sin SQLAlchemy ni FastAPI. **OK**.
- `src/application/` no importa SQLAlchemy ni FastAPI. Los casos de uso reciben `UserRepository` (puerto). **OK**.
- `src/infrastructure/` adapta hacia adentro (SQLAlchemy). **OK**.
- `src/api/` cablea todo. La dirección de dependencias se respeta.

Pero hay dos arrugas que un revisor exigente penalizaría:

1. **El puerto `UserRepository` no es agnóstico de la persistencia.** En `src/domain/ports/user_repository.py:11-28` el dominio define `UserFilters`, `Page` y `PaginatedUsers`. `Page(limit=50, offset=0)` son conceptos de paginación de listados HTTP/SQL, no del *dominio*. Un puerto verdaderamente del dominio expondría el concepto de "consulta paginada" en términos de negocio, o devolvería un iterador, dejando la paginación en el adaptador. No es una catástrofe, pero el "domain knows nothing about HTTP" del CLAUDE.md no se sostiene 100%.

2. **`exists_by_username` y `exists_by_email` rompen ISP** (ver §2). Son conveniencias del adaptador disfrazadas en el puerto.

3. **Anti-patrón sutil en `dependencies.py:30-33`.** El "puerto" se devuelve directamente desde una factoría que conoce el adaptador. Esto está bien (composition root), pero `get_user_repository` retorna `UserRepository` (correcto en tipado) inyectando `SqlAlchemyUserRepository`. Sin embargo, la sesión SQLAlchemy se gestiona como dependencia de FastAPI, lo que significa que **la transacción (commit/rollback) está ligada al ciclo de vida del *request*, no al caso de uso**. Esto es razonable, pero borra el límite UoW que un hexagonal estricto exigiría: el caso de uso no controla la frontera transaccional, lo hace el wiring. En un sistema con varios casos de uso por request, esto se vuelve frágil.

**Score: 7/10.** La estructura es real, pero la afirmación "el dominio no sabe nada de HTTP/persistencia" es exagerada: tiene `Page`/`offset` en el puerto y métodos `exists_by_*` que delatan el adaptador.

---

## 2. SOLID

| Principio | ¿Se cumple? | Evidencia |
|-----------|-------------|-----------|
| **S** (Single Responsibility) | Mayormente. | Cada caso de uso es una clase con una responsabilidad. Pero `User._validate` (`entities/user.py:75-86`) mezcla validación sintáctica con invariantes; debería delegarse en value objects (Email, Username). |
| **O** (Open/Closed) | Aceptable. | Agregar nuevas operaciones implica nuevos casos de uso sin tocar los existentes. Sin embargo, `UserRepository` requiere modificar el puerto y todas sus implementaciones cada vez que se añade una consulta — síntoma de que el puerto está mal granulado. |
| **L** (Liskov) | Sí. | `InMemoryUserRepository` y `SqlAlchemyUserRepository` son intercambiables en los tests; no hay precondiciones reforzadas. |
| **I** (Interface Segregation) | **Falla.** | `UserRepository` (`ports/user_repository.py:31-53`) tiene 7 métodos: `add`, `get`, `list`, `update`, `delete`, `exists_by_username`, `exists_by_email`. Los `exists_by_*` son optimizaciones del adaptador filtrándose al puerto: cualquier consumidor del puerto los recibe aunque no los use. Mejor: `find_by_username`/`find_by_email` retornando `User \| None`, o un `UserQueries` separado. |
| **D** (Dependency Inversion) | Sí. | Los casos de uso dependen del puerto abstracto, no del adaptador. Wiring en `api/v1/dependencies.py`. |

**Hallazgos concretos:**

- `application/use_cases/create_user.py:13-17` — TOCTOU (ver §5): el caso de uso pregunta "¿existe?" y luego "añade". Esa lógica es defensa-en-profundidad; el adaptador debería traducir `IntegrityError` a la excepción de dominio. Hoy NO lo hace, así que en concurrencia se filtra una `IntegrityError` SQLAlchemy hacia arriba (ver §4).
- `infrastructure/persistence/sqlalchemy/user_repository.py:62` — `raise RuntimeError(...)` es una excepción "ad hoc"; el dominio nunca la verá tipada. Si dos requests concurrentes hacen UPDATE/DELETE sobre el mismo id, esto es un fallo no traducido.

**Score: 6/10.** Hexagonal sobre el papel, ISP roto en el puerto, y el principio "errores fluyen como excepciones de dominio" se cae fuera del happy path.

---

## 3. Modelado de Dominio

**¿`User` es agregado o registro anémico?**

`User` (`entities/user.py:15-86`) es un **dataclass con validación en `__post_init__`** y un par de factory methods (`create`, `with_updates`). Tiene comportamiento mínimo (validación, normalización). No es estrictamente anémico, pero le falta:

- Métodos de negocio (`activate`, `deactivate`, `promote_to_admin`, `change_email_with_verification`) — todo se hace via `with_updates`, que es genérico y no captura intención.
- Invariantes propios de "usuario activo" o "rol admin debe tener email verificado".

**Validación de email — la falla más visible y la que un Principal Engineer marcaría primero:**

`entities/user.py:80-82`:
```python
local, _, domain = self.email.partition("@")
if not local or not domain or "." not in domain:
    raise InvalidUserData("email is not a valid address")
```

Esto es **patético** comparado con la promesa de "RFC 5322 vía email-validator" del README línea 97. Acepta `a@b.c`, `..@@..com`, espacios, IDN raros, y muchos correos inválidos. La validación real ocurre en el schema Pydantic (`api/v1/schemas/user.py:27` con `EmailStr`), que sí usa `email-validator`. **Pero**:

1. Si alguien crea un `User` desde el dominio (tests, CLI, otro adapter), la validación es laxa y deja pasar emails inválidos.
2. El test `test_rejects_invalid_email` (`tests/unit/domain/test_user_entity.py:54-62`) sólo prueba `["nope", "no@dot", "@example.com"]`. Tres casos triviales. Ninguno cubre `a@b` (acepta), `a..b@c.d` (acepta), `Jane Doe <jane@x.com>` (acepta). El candidato auto-validó la regla con casos que pasan.
3. La inconsistencia es grave: la API rechaza emails con un validador serio, y el dominio acepta basura. Un mantenedor que mueva la validación al dominio (correcto en hexagonal) **degradaría la calidad del producto**.

**Value Objects ausentes:**

- No hay `Email` value object. El campo es `str`.
- No hay `Username` value object. El patrón regex (`^[a-zA-Z0-9_.-]+$`) vive en `api/v1/schemas/user.py:26,40` y se duplicaría en cualquier otro adaptador.
- `Role` sí es VO (StrEnum), bien.

**Otros hallazgos:**

- `entities/user.py:11-12`: `_utcnow` es helper privado del módulo. Inyectarlo (clock) facilitaría tests deterministas; hoy `test_with_updates_bumps_updated_at` (línea 101) usa `>=` precisamente porque pueden ocurrir en el mismo microsegundo en CI.
- `with_updates` (línea 54-73) **siempre** bumpea `updated_at`, aun si no cambia ningún campo (caller pasa todo `None`). Eso significa "última vez que alguien intentó editar", no "última vez que cambió algo". Decisión defendible, pero no documentada.

**Score: 5/10.** Modelo cercano a anémico, validación de email casera y débil contradiciendo la promesa del README, sin VOs para Email/Username. Es donde más se aleja del marketing arquitectónico.

---

## 4. Manejo de Errores

**Lo que está bien:**

- Jerarquía limpia: `DomainError` con subclases tipadas por concepto (`UserNotFound`, `UsernameAlreadyExists`, etc.).
- Mapeo en `api/error_handlers.py:19-54` desacopla HTTP de dominio.
- Los casos de uso *nunca* lanzan `HTTPException` (cumple convención de CLAUDE.md).

**Lo que está mal:**

1. **Race condition silenciosa en `CreateUser`.** `create_user.py:14-17` hace check-then-add. Dos requests concurrentes con el mismo `username` ambos pasan el `exists_by_username` y uno hace `INSERT` que viola el unique. La `IntegrityError` de SQLAlchemy se propaga **sin manejar**: cae al handler genérico de FastAPI, devuelve **500 Internal Server Error**, leakea stacktrace si `DEBUG=true` y NO devuelve 409 al cliente. Lo correcto: capturar `IntegrityError` en el adaptador y traducir a `UsernameAlreadyExists`/`EmailAlreadyExists`. **Actualmente no se hace en `user_repository.py`** (no hay try/except ni `add_listener`). Esto es un bug de producción esperando ocurrir.

2. **`api/error_handlers.py` no captura excepciones genéricas.** No hay handler para `Exception` ni para `IntegrityError`. Cuando algo no-dominio falla (DB caída, deadlock, transient asyncpg error), el cliente recibe el error por defecto de Starlette: 500 con cuerpo HTML/JSON sin `code`. No hay coherencia con el contrato `ErrorResponse` que sí se documenta para 4xx.

3. **`DomainError` fallback mapea a 422.** `error_handlers.py:48-54` tiene un handler de fallback para cualquier `DomainError` no mapeado y lo manda a 422. Eso es trampa: 422 significa "validation error en la petición". Si el dominio levanta una nueva excepción semántica (p. ej. `UserAccountLocked`), debería ser 403, no 422. El fallback genérico esconde bugs de mapeo.

4. **`raise RuntimeError` en el repositorio.** `user_repository.py:62` `raise RuntimeError(f"UserModel {user.id} disappeared during update")`. Esto sucede si el caso de uso `UpdateUser` carga un usuario y entre `get()` y `update()` otro proceso lo borra. Es una race conocida, no un bug de código: debe ser `UserNotFound`, no `RuntimeError`. Hoy explota como 500.

5. **`InvalidUserData` se mapea a 422** (`error_handlers.py:42-46`), pero el dominio no expone *qué campo* falló. El cliente recibe `{"detail": "username must be at least 3 characters"}` — string libre. Los validadores de Pydantic en cambio devuelven una lista estructurada por campo. Inconsistencia en el contrato.

**Score: 4/10.** El happy path está limpio, pero hay al menos dos races no manejadas que devuelven 500 en lugar de la respuesta semántica documentada en el README/OpenAPI.

---

## 5. Capa de Persistencia

**Lectura completa de `infrastructure/persistence/sqlalchemy/`:**

### Race conditions

- **`add` (línea 29-34)**: `session.add` + `flush` + `refresh`. NO captura `IntegrityError`. Cualquier conflicto de unicidad rompe el caso de uso.
- **`update` (línea 59-66)**: hace `get` y luego mutación. Sin lock pesimista (`with_for_update`) ni control optimista (versión/etag). Dos PATCH concurrentes pueden ejecutar lost-update silenciosamente: el segundo escribe los valores que leyó como base, sin saber que el primero ya cambió otro campo. **No hay columna `version` ni comparación de `updated_at`.**
- **`delete` (línea 68-73)**: hard delete. Sin auditoría, sin soft delete, sin historial. Defendible para un challenge, pero sin documentar la decisión.

### Paginación

- `list` (línea 40-57) ejecuta dos queries (data + count) en la misma sesión, **pero no en una sola transacción serializable**. Default isolation de Postgres es `READ COMMITTED`: si entre el `SELECT items` y el `SELECT count(*)` se inserta/borra una fila, el cliente recibe `total=10` y `items=11` (o viceversa). Lo correcto sería `BEGIN ISOLATION LEVEL REPEATABLE READ` o ejecutar ambas como subqueries en un único statement (`WITH paged AS ... SELECT count(*) OVER () AS total ...`).
- Ordenamiento por `created_at DESC` sin tie-breaker estable. Dos usuarios creados en el mismo microsegundo pueden alternar páginas en sucesivas listas (paginación fantasma). Solución estándar: `ORDER BY created_at DESC, id DESC`.
- Sin keyset/cursor pagination — `offset` profundo (offset=10000) será lento. Para un challenge no crítico, pero mencionable.

### Índices

- `models.py:16-21`: `username`, `email`, `role`, `active` indexados. Bien.
- Falta índice compuesto para queries combinadas (`role` + `active`) — la query más esperable. Postgres 17 puede hacer bitmap-and de los dos índices, pero un compuesto sería superior. Sin documentación de la decisión.
- `email` está como `String(254)` — correcto para RFC 5321.

### Transacciones

- `Database.session()` (`session.py:41-49`) hace `commit` al salir del `async with` y `rollback` en excepción. Esto define la unidad de trabajo a nivel de **request**, lo cual está bien para CRUD simple, pero un caso de uso que ejecute varias operaciones lógicas no puede declarar su propio límite transaccional. Aceptable para este ejercicio.
- Sin `expire_on_commit=False` — espera, sí está en línea 34. Bien.

### Migraciones en arranque (multi-réplica)

- `app.py:22-30,38-48` ejecuta `alembic upgrade head` en lifespan. **Esto es inseguro bajo Cloud Run con `max-instances=5`** (cloudbuild.yaml:75). Las réplicas pueden arrancar en paralelo y correr la misma migración: dos `CREATE INDEX CONCURRENTLY` o `ALTER TABLE` simultáneos pueden causar deadlocks o estados intermedios. Postgres serializa via lock de tabla, así que normalmente solo una "gana", pero las otras lanzan excepción y `lifespan` aborta el arranque del pod (línea 47-48 `logger.exception` + `raise`). Resultado: en un release con migración no trivial, varios pods entran en crashloop hasta que el lock se libera.
- **El patrón correcto** en Cloud Run es ejecutar las migraciones como Job pre-deploy (Cloud Build step `gcloud run jobs execute migrate`), o usar advisory locks de Postgres dentro de Alembic. Ninguna de las dos está hecha.

### Otros

- `to_model` y `update_model` son funciones libres en `mappers.py`. Bien, sin estado.
- `update_model` (línea 36-44) fuerza `updated_at = user.updated_at` (timestamp del dominio) ignorando el `onupdate=func.now()` del modelo (`models.py:29`). Mezcla dos fuentes de verdad para el timestamp; aceptable porque el dominio gana, pero el server-side onupdate es código muerto.

**Score: 5/10.** Implementación funcional pero ignora concurrencia en operaciones críticas, pagina sin transacción consistente, y migración en arranque es un foot-gun en multi-réplica.

---

## 6. Auth y Seguridad

### API key

- `infrastructure/auth/api_key.py:23` usa `hmac.compare_digest`. **Correcto.**
- Pero: el header se compara directamente sin trimming. Un cliente que mande `"abc "` con espacio falla. No es bug, es inconsistencia con el resto de la app (que sí hace `.strip()` en username/email). Aceptable.
- `Settings.api_key` (`settings.py:30`) tiene `min_length=8` por defecto y `default="change-me-in-env"`. Si despliegas sin variable, el servicio arranca con la clave por defecto (válida). **Esto es un footgun de producción**: no hay verificación de "estás en prod con clave por defecto" que aborte el arranque. Lo correcto sería: si `environment == "prod"` y `api_key in {"change-me-in-env", default}`, aborta o levanta un warning en logs.
- El header `WWW-Authenticate: X-API-Key` (línea 27) es semánticamente raro: ese header se usa para schemes HTTP estándar (Basic, Bearer). Para una API key custom no es estándar. Inocuo.

### Brute force / rate limiting

- **No hay rate limiting.** Ni en el middleware, ni en dependencias. Un atacante puede probar millones de keys/segundo (limitado solo por la latencia de red y pool de DB). Para un challenge se acepta como "out of scope", pero el README lista "production-ready" sin ese caveat.
- No hay throttling por IP, por usuario, ni por endpoint.

### CORS

- `app.py:68-75`: si `cors_origins` está vacío, no se monta. Bien.
- Si se configura, `allow_methods=["*"]`, `allow_headers=["*"]`, `allow_credentials=True`. **Combinación peligrosa** con orígenes específicos: la spec CORS prohíbe `*` con `credentials=True`, FastAPI/Starlette resuelve esto reflejando origen, pero `allow_headers=["*"]` significa que cualquier header se acepta. Para producción, listar headers explícitamente.

### Logging de secretos

- `middleware.py:39-51` loggea `method`, `path`, `status_code`, `elapsed_ms`. **No loggea headers ni body. Bien**, evita leak de API key.
- **Pero**: si un cliente envía la API key como query param (lo cual no se permite, solo header), no hay protección. La API key sólo puede llegar via header — `APIKeyHeader` no acepta query.
- El stacktrace en `middleware.py:29-37` se loggea con `logger.exception`. Si una excepción contiene la API key (improbable, pero posible si alguien hace `raise Exception(api_key)`), terminaría en logs. Los stacks que vi no exponen secretos hoy.
- `error_handlers.py:50` `logger.warning("unmapped domain error: %s", exc)` — el `str(exc)` puede contener PII (email del usuario). No se filtra.

### TLS / TLS termination

- Confiado al runtime (Cloud Run/Dokploy). No hay enforcement HTTPS en código (ni `Strict-Transport-Security`, ni `Secure` cookies). Cloud Run lo termina por defecto, pero un proxy mal configurado en Dokploy podría servir HTTP.

### Seguridad de cabeceras

- No se setean `X-Content-Type-Options`, `X-Frame-Options`, `Content-Security-Policy`, `Referrer-Policy`. Para una API JSON pura, marginal, pero un revisor lo nota.

### `DEBUG`/Tracebacks

- FastAPI muestra tracebacks completos por defecto si una excepción no se maneja. No vi configuración explícita de `debug=False` en `create_app`. La default de FastAPI es `debug=False`, así que OK, pero dependes de un default no explícito.

### Header `WWW-Authenticate` usa el nombre del header

- `api_key.py:27`: `headers={"WWW-Authenticate": settings.api_key_header}`. Si `API_KEY_HEADER=X-API-Key`, el cliente recibe `WWW-Authenticate: X-API-Key`. Eso no es un scheme válido — debería ser `ApiKey realm="..."` o un scheme custom registrado. Cosmético pero incorrecto.

**Score: 5/10.** Constant-time compare bien hecho, pero falta rate limit, falta abort si arranca con clave por defecto en prod, CORS demasiado laxo, sin headers de seguridad. Para una API "production-ready" anunciada en README, es discordante.

---

## 7. Tests

### Coverage

El README presume 93%. **No verificable sin ejecutar**, pero la estructura de tests sí es revisable y delata varias cosas.

### Lo bueno

- Separación clara: `tests/unit/domain`, `tests/unit/application`, `tests/api`.
- `InMemoryUserRepository` permite tests rápidos sin DB.
- API tests usan `httpx.AsyncClient` con `ASGITransport`. **Real ASGI, no mock**.
- Builders consistentes (`tests/builders.py`).

### Lo malo — y es mucho

1. **Los "API tests" usan SQLite, no Postgres.** `tests/conftest.py:31` `database_url="sqlite+aiosqlite:///:memory:"`. El README línea 12 dice "end-to-end tests against SQLite". Aquí se cae el argumento "production-ready":
   - SQLite no soporta tipos `Uuid` nativos (SQLAlchemy los emula con CHAR(32)).
   - SQLite no soporta `IntegrityError` de la misma forma que Postgres.
   - SQLite hace `current_timestamp` con resolución de segundos (Postgres microsegundos).
   - SQLite no tiene `DateTime(timezone=True)` real (almacena como string ISO).
   - **El comportamiento de unicidad concurrente es 100% diferente.** SQLite serializa todo el writer, Postgres tiene MVCC.
   - `CLAUDE.md` línea "integration tests against real Postgres or SQLite" — el repo solo tiene SQLite.
2. **No existe `tests/integration/` mencionado en CLAUDE.md.** El árbol no contiene ese directorio. La promesa de "integration tests con DB real (testcontainers o `DATABASE_URL_TEST`)" del CLAUDE.md es **falsa**. Solo hay `tests/unit` y `tests/api`, ambos sin Postgres.
3. **Cero test concurrente.** No se prueba el race condition de `CreateUser` (que sabemos que está roto, ver §4-5). Esto explica por qué el bug existe sin que los tests lo detecten.
4. **Email validation tests son flojos.** Tres casos (`tests/unit/domain/test_user_entity.py:54`). Faltan casos válidos según RFC que el regex casero rechaza (no aplica) y casos inválidos que sí pasa (`a@b`, `a@b.`).
5. **`test_returns_paginated_envelope`** (`test_users_endpoints.py:104-122`) ordena por `created_at` que se genera en el mismo `create()` con resolución microsegundo. En SQLite con default `func.now()` la resolución es segundos: tres usuarios creados en <1s pueden tener idéntico `created_at`. El test pasa porque assertea solo `total` y `len`, no el orden.
6. **`test_pagination_limit_offset`** (línea 151-168): no verifica que los items devueltos sean los esperados, solo el conteo. Un bug que devuelva items duplicados o repaginados pasaría.
7. **No hay tests de:**
   - Rate limiting (no aplica, no hay).
   - Stress (concurrencia).
   - Migración (alembic upgrade head es hot path en arranque y no se prueba).
   - `/ready` con DB caída (test:242 valida happy-path solo).
   - PATCH con payload vacío (¿bumps `updated_at`? Sí, pero no se testea).
   - Filtros combinados (`role=admin&active=false`).
   - Boundary de paginación (`limit=200`, `offset` mayor a `total`).
   - UUID v4 vs v7.
8. **`event_loop` fixture (conftest.py:19-23)** — ya está deprecated en `pytest-asyncio>=0.21`. Con `pytest-asyncio 1.3.0` (pyproject), redefinir `event_loop` con scope=session puede chocar con el modo `auto`. No vi error, pero es código frágil.
9. **`auth_headers` fixture (conftest.py:61-63)** — definida pero **nunca usada** en `test_users_endpoints.py`. Dead fixture.
10. **No hay tests de OpenAPI**: ¿el schema generado tiene 401 documentado? ¿Los `responses=COMMON_RESPONSES` se materializan? No se verifica.

### Asincronía

- `pytest-asyncio` modo `auto` configurado en `pyproject.toml:48`. Bien.
- Pero también se aplica `pytestmark = pytest.mark.asyncio` redundantemente en cada archivo. No daña, pero es ruido.

**Score: 5/10.** La cobertura es ancha pero superficial. SQLite-en-memoria como sustituto de Postgres invalida buena parte del valor de los tests E2E. Cero pruebas de concurrencia donde están los bugs reales.

---

## 8. Diseño de API

### REST hygiene

- Status codes: 201 Created, 204 No Content, 200, 401, 404, 409, 422, 503. Todos correctos.
- Pagination: envelope `{items, total, limit, offset}`. **Suficiente para CRUD básico, pero NO devuelve `Link` headers RFC 8288** ni `next`/`prev` URLs. Para "REST best practices" hay margen de mejora.
- Falta `Content-Range` header.

### PATCH semantics

- `UserUpdate` (`schemas/user.py:34-46`) es PATCH parcial. **Pero no distingue "no enviado" vs "enviado como `null`"**. En Pydantic v2, ambos llegan como `None`. Esto significa que un cliente NO puede setear un campo a null explícitamente — pero todos los campos son no-nulables, así que no aplica. Para campos opcionales, sería ambiguo.
- `UpdateUserCommand` propaga el mismo problema. Patrón conocido: usar `Field(default=PydanticUndefined)` o `model_dump(exclude_unset=True)`. El código no lo hace.
- `PUT` no implementado. Para CRUD completo, REST exige PUT (replace) además de PATCH (merge). **Falta**.

### Idempotencia

- `POST /users` no es idempotente (esperado para create).
- `DELETE /users/{id}` devuelve 404 cuando el usuario no existe — **violación común de idempotencia**: REST puro recomienda 204 también para "ya borrado" (segundo DELETE debería ser idempotente). El test `test_returns_404_when_missing` (línea 230-232) consagra el comportamiento incorrecto.

### OpenAPI

- Tags definidos. Bien.
- `summary` por endpoint. Bien.
- `responses=` por endpoint con modelos `ErrorResponse`. Bien.
- `examples` solo en `UserCreate` y `UserUpdate` (`schemas/user.py:13-22, 35-37`). **Falta** examples en `UserRead`, `UserList`.
- `description` por query param solo para algunos. `limit`, `offset` no tienen descripción humana.
- No se documenta `X-Request-ID`. Los clientes no saben que pueden enviarlo o que se devuelve.

### Versioning

- `prefix="/api/v1"`. Bien. Pero `health`/`ready` están fuera del prefijo, mezclando conventions. Aceptable (Kubernetes-style).

### Validación de entrada

- `username` regex: `^[a-zA-Z0-9_.-]+$`. Permite `--` y `..` consecutivos. Permite `_` solo. Permite `.` al inicio/final. Para usernames públicos, esto es laxo (twitter/github los prohíben).
- `email` via `EmailStr`. Bien.
- `first_name`/`last_name` solo limitan longitud (1-100), no caracteres. Permite control chars, emoji, etc. Defendible (i18n) pero no documentado.

**Score: 6/10.** REST básico cumplido. Falta PUT, idempotencia de DELETE incorrecta, sin Link headers, OpenAPI a medio documentar. No es "REST best practices" como dice el README.

---

## 9. Observabilidad

### Logs

- `logging/setup.py:9-24` configura JSON via `python-json-logger`. **OK.**
- Campos: `timestamp`, `level`, `logger`, `message` + extras. Razonable.
- Pero: el `request_id` se loggea en `middleware.py:42-50` via `extra={...}`, lo cual va al `JsonFormatter`. Sin embargo, **logs disparados desde dentro del request** (e.g. `routers/users.py:67 logger.info("user.created", extra={"user_id": ...})`) **no tienen `request_id` correlacionado**. No hay `contextvars` ni `LoggerAdapter` propagando el request_id. Esto rompe la trazabilidad end-to-end que el README promete.
- `uvicorn.access` se silencia (línea 23-24). OK.
- No hay `logger.debug` en repo (no hay logs en repository calls como CLAUDE.md sugiere "Log at boundaries: ... repository call").

### Tracing

- **Cero**. Sin OpenTelemetry, sin Jaeger, sin spans. Para un challenge OK, pero "production-ready" implica al menos un hook.

### Metrics

- **Cero**. Sin Prometheus, sin counters de errores 4xx/5xx, sin histograma de latencia. El middleware mide `elapsed_ms` pero solo lo loggea, no lo expone.

### Health/Ready

- `/health`: liveness sin checks. Correcto.
- `/ready`: hace `SELECT 1` (`routers/health.py:19-26`). Correcto.
- **Bug menor**: `/ready` abre una sesión nueva con `database.session()` (línea 20), que bajo el `Database.session()` hace commit al salir del context manager. Hacer commit de un `SELECT 1` no es problemático, pero es ruido. Mejor usar `engine.connect()` directo.
- `/ready` no chequea Alembic alignment (¿estoy en `head`?). En multi-réplica con migración pendiente, una réplica puede estar `READY` con schema viejo.

**Score: 5/10.** JSON logs sí, pero `request_id` no se propaga end-to-end. Sin métricas, sin tracing. Lo mínimo para "production-ready" no se cumple.

---

## 10. Despliegue y Operaciones

### Dockerfile

- **Multi-stage**: sí (línea 3 builder, línea 24 runtime). Bien.
- **Non-root**: sí (línea 34 `useradd app`, línea 44 `USER app`). Bien.
- **Signal handling**: `CMD ["sh", "-c", "exec uvicorn ..."]` (línea 51). El `exec` propaga señales. **OK, pero**: usa `sh -c` para resolver `${PORT}`. Eso ya es válido con exec. Aceptable.
- **Healthcheck**: línea 48-49 usa `curl`. `curl` se instala explícitamente en runtime (línea 32). Razonable.
- **Tamaño de imagen**: usa `python:3.12-slim`, no `distroless` ni `alpine`. Aceptable, ~150MB. Aceptable para un challenge.
- **No usa `.python-version` ni multi-arch builds.** Aceptable.

### `.dockerignore`

- Línea 17 ignora `tests/`, línea 18-19 ignora `*.md` excepto README. Línea 23-26 ignora compose, dockerfile, dockerignore. **Bien**.
- Ignora `.env*` excepto `.env.example`. Bien.
- **NO ignora `alembic.ini`** ni `alembic/versions`, lo cual está OK porque sí se necesitan en runtime.

### Cloud Build

- Pasos: install → lint → tests (cov-fail-under=85) → build → push → deploy. **Bien.**
- **PERO**: no hay vulnerability scan (Trivy, Grype, Container Analysis API), ni SBOM, ni firma (Cosign).
- `--allow-unauthenticated` (cloudbuild.yaml:70) — el endpoint queda abierto a internet, protegido solo por API key. Para una API pública es esperado, pero combinado con la falta de rate limit es delicado.
- `min-instances=0` significa cold starts. Para un servicio con migración en arranque + alembic upgrade, los cold starts pueden ser de varios segundos. Sin warm-up.
- `max-instances=5` es bajo, pero más importante: **5 instancias corriendo `alembic upgrade head` simultáneamente** en el primer deploy con migración nueva. Race documentada en §5.
- No usa Workload Identity / Service Account específica — usa la default de Cloud Build.
- No hay step de `gcloud run services describe` post-deploy para validar que el deploy quedó READY. Cloud Build da exit 0 cuando `gcloud run deploy` retorna, pero "deploy iniciado" ≠ "deploy saludable".

### Migraciones en arranque

- Ya tratado en §5. Resumen: **inseguro en multi-réplica**. Esta es la decisión arquitectónica más débil del proyecto.
- `auto_migrate_on_startup=true` por default. Para producción debería ser opt-in y la migración ejecutarse como Job pre-deploy.

### `.env.example`

- Tiene `API_KEY=change-me-to-a-long-random-string` y comentarios útiles. Bien.

### Dokploy

- README detalla el setup. No se valida en CI que el Dockerfile funcione standalone fuera de Cloud Run.

**Score: 6/10.** Dockerfile decente, multi-stage, non-root. Cloud Build cubre el flujo. Migraciones en arranque + multi-instance es el lastre.

---

## 11. Calidad de Código

- **Naming**: consistente, snake_case en Python, clases en CamelCase. OK.
- **Type hints**: `from __future__ import annotations` en todos los módulos, `mypy strict` configurado. Buena disciplina.
- **Imports**: ordenados (ruff `I`), sin imports relativos. Bien.
- **Comentarios**: mínimos, en su mayoría docstrings de una línea. Hay un comment "no value" en `app.py:24` (`# local import: alembic is heavy`) — ese sí aporta. Otros como `entities/user.py:11` `_utcnow` no lo necesitan.
- **Dead code**:
  - `auth_headers` fixture sin usar (`conftest.py:61`).
  - `api/v1/__init__.py`, `api/__init__.py`, `application/__init__.py`, `domain/__init__.py`, `domain/entities/__init__.py`, etc. **todos vacíos**. Aceptable como markers.
  - `dependencies.py:48,52` — `get_update_user`, `get_delete_user` correctamente usados. OK.
- **Configuración**: `pyproject.toml` tiene config de `pyrefly` (línea 39-41) y `pyright` (línea 43-45) además de mypy. **¿Por qué tres type-checkers?** Tres herramientas que hacen lo mismo, sin documentar cuál es la canónica. Ruido innecesario.
- **`pytest.ini_options.markers`** declara `integration` (línea 51-53), pero **no hay tests con ese marker** en todo el repo. Marker huérfano.
- **`exclude_lines` en coverage** incluye `\\.\\.\\.` (línea 64) — ignora bodies con sólo `...`. Esto **infla coverage** de los métodos abstractos del puerto: cada `async def add(self, user: User) -> User: ...` cuenta como cubierto sin un solo test. El 93% es un poco generoso.
- **`db_pool_size=5`, `db_max_overflow=10`** (settings.py). Para Cloud Run con concurrency default (80), 5+10=15 conexiones por instancia × 5 instancias = 75 conexiones. Postgres default `max_connections=100`. Razonable, pero no documentado ni dimensionado.
- **`pyproject.toml` ruff línea 78**: ignora `N818` (excepciones sin sufijo `Error`). Documentado como "DDD convention". Aceptable.
- **`InvalidUserData(DomainError)` con docstring "Raised when invariants on a User are violated."** — no acepta detalles estructurados (qué campo, qué valor). Pobre para programación-contra-error.
- **`Settings.api_key` con `min_length=8`**: Pydantic *validará* que la clave del env es ≥8 chars, lo cual rompería el arranque si alguien setea una clave corta. Bien. Pero el default `"change-me-in-env"` (16 chars) **pasa la validación**, así que es indistinguible de una clave real configurada. Sin sentinel para "no configurada".

**Score: 7/10.** Estilo limpio, mypy estricto, ruff configurado bien. Penalizaciones por dead code, tres type-checkers, marker huérfano, y coverage report que ignora abstract methods.

---

## 12. ¿Qué diría un revisor senior en 30 segundos?

- "El dominio promete pureza pero valida emails con un `partition('@')` que acepta basura — y la API delega en Pydantic, así que la 'arquitectura hexagonal' tiene la lógica de validación en la capa equivocada."
- "Crear dos usuarios con el mismo username en paralelo devuelve 500, no 409. Hay un check-then-add sin manejo de `IntegrityError`."
- "Migración en arranque con `max-instances=5` en Cloud Run es una landmine: el primer deploy con una migración no trivial mete pods en crashloop."

---

## 13. Top 5 cosas que arreglar ANTES de entrega

1. **`src/application/use_cases/create_user.py:14-17`** + **`src/infrastructure/persistence/sqlalchemy/user_repository.py:29-34`** — Race condition: capturar `sqlalchemy.exc.IntegrityError` en `add()`/`update()` del repositorio y traducir a `UsernameAlreadyExists`/`EmailAlreadyExists` en función del constraint violado. Sin esto, hay 500s garantizados en concurrencia.

2. **`src/domain/entities/user.py:80-82`** — Reemplazar la validación de email casera por `email_validator.validate_email` (la librería ya está en deps). Si el dominio realmente es la fuente de verdad, no puede ser más laxo que la API. Idealmente extraer un `Email` value object.

3. **`src/api/app.py:38-48` + `cloudbuild.yaml`** — Migraciones NO deben correr en startup en multi-réplica. Mover a un step de Cloud Build (`gcloud run jobs execute migrate-job`) antes del deploy, o envolver `command.upgrade(cfg, "head")` en un advisory lock de Postgres (`SELECT pg_advisory_lock(...)`). Default de `auto_migrate_on_startup` debería ser `False` y solo `True` en local/test.

4. **`tests/conftest.py:31`** — Sustituir SQLite-en-memoria por testcontainers + Postgres real. Hoy los E2E mienten: validan contra un motor distinto al de producción. Como mínimo, marcar los tests como "smoke", añadir `tests/integration/` real con Postgres, y bloquear merge si no corren.

5. **`src/api/error_handlers.py`** — Añadir handler para `Exception` y para `sqlalchemy.exc.IntegrityError` (este último mapeado a 409 con `code="integrity_violation"`). Hoy cualquier error no-dominio devuelve 500 sin contrato de error. Romper este contrato nulo con un envelope consistente.

---

## 14. Top 3 cosas sorprendentemente bien hechas

1. **Wiring de FastAPI muy limpio.** `api/v1/dependencies.py` separa responsabilidades (Database → Session → Repository → UseCase) en una pirámide DI legible. Es de los mejores ejemplos de "composition root" que se ven en challenges.
2. **`hmac.compare_digest` para la API key, con `auto_error=False` y mensaje uniforme** — el candidato sí entendió timing attacks y la diferencia entre 401 con detalle vs sin detalle (`"Invalid or missing API key"` cubre ambos casos sin revelar cuál falló). Pequeño detalle, profesional.
3. **mypy strict + ruff con `B`, `SIM`, `RUF`, `UP`, `N`, `PT`** + tipado consistente con `from __future__ import annotations`. Disciplina por encima del promedio para un challenge.

---

## 15. Veredicto

### Score compuesto

| Sección | Peso | Nota | Aporte |
|---------|------|------|--------|
| 1. Arquitectura | 12 | 7 | 8.4 |
| 2. SOLID | 8 | 6 | 4.8 |
| 3. Dominio | 12 | 5 | 6.0 |
| 4. Errores | 10 | 4 | 4.0 |
| 5. Persistencia | 12 | 5 | 6.0 |
| 6. Seguridad | 10 | 5 | 5.0 |
| 7. Tests | 12 | 5 | 6.0 |
| 8. API | 8 | 6 | 4.8 |
| 9. Observabilidad | 6 | 5 | 3.0 |
| 10. Despliegue | 6 | 6 | 3.6 |
| 11. Calidad | 4 | 7 | 2.8 |
| **Total** | **100** | — | **54.4** |

**Final: 54/100.**

### ¿Lo contrataría?

**Junior+/Mid no, Senior no.** Para un rol Mid en una consultora exigente, **lo dejaría pasar a una segunda ronda técnica condicionada**: el candidato demuestra que conoce los nombres de los conceptos (hexagonal, SOLID, DI, JSON logs, multi-stage Docker, Alembic, async SQLAlchemy) y los aplica correctamente en superficie, pero la implementación se cae en cuanto se rasca la concurrencia, la validación de invariantes en el dominio, o la consistencia entre lo prometido en el README y lo que el código hace. La race condition de `CreateUser` no manejada y el email-validator casero son fallos que un Principal Engineer detecta en 60 segundos y que muestran que el candidato no ha trabajado un sistema con tráfico real. La elección de SQLite para "tests E2E" mientras se promete cobertura de Postgres en README es sintomática de la misma raíz: **arquitectura como decoración, no como propiedad operativa**.

Para una posición Senior, **no**. Para una posición Mid con mentoría, **sí, en una segunda vuelta**. La actitud está; la profundidad no, todavía.
