# Apto

**Expedientes ambientales completos, trazables y a tiempo, antes de llegar a MiAmbiente.**

Apto es una plataforma web para que las consultoras ambientales de Panamá preparen, aprueben y den seguimiento a los expedientes de sus estudios de impacto ambiental. Es el producto del **Caso 8 · Permisos Ambientales** de *Tópicos Especiales I* (Universidad Tecnológica de Panamá). Flask 3 + MySQL 8, frontend en HTML y JavaScript, empaquetado con Docker y desplegado en Railway.

| Estado al cierre del Sprint 10 | |
|---|---|
| Criterios de aceptación | **31 de 31** |
| Pruebas automáticas | **540**: 333 unitarias, 198 de Robot Framework y 9 de navegador (Playwright) |
| Seguridad | **0** vulnerabilidades medias o altas (OpenVAS y OWASP ZAP) |
| Rendimiento | p95 de **313 ms** con 20 usuarios simultáneos |
| Backend | Paquete `permisos/` de 38 módulos (antes, un archivo de 1 041 líneas) |

## Contenido

1. [Qué es Apto y qué no es](#qué-es-apto-y-qué-no-es)
2. [Arquitectura](#arquitectura): [componentes](#componentes) · [capas del backend](#capas-del-backend) · [modelo de datos](#modelo-de-datos) · [despliegue](#despliegue-en-producción) · [pipeline](#pipeline-de-integración-y-entrega)
3. [Diagramas de flujo](#diagramas-de-flujo): [vida de un expediente](#vida-de-un-expediente) · [subida de un documento](#subida-de-un-documento) · [alta de cuentas](#alta-de-cuentas-y-acceso) · [consulta de estado](#consulta-de-estado-del-cliente) · [plazo en días hábiles](#plazo-en-días-hábiles-hu-08)
4. [Correr en local](#correr-en-local)
5. [Variables de entorno](#variables-de-entorno)
6. [Despliegue en Railway](#despliegue-en-railway)
7. [Datos y cuentas de demostración](#datos-y-cuentas-de-demostración)
8. [Pruebas](#pruebas)
9. [Reglas de negocio y funcionalidades](#reglas-de-negocio-y-funcionalidades)
10. [Referencia de la API](#referencia-de-la-api)
11. [Historia del proyecto](#historia-del-proyecto)

---

## Qué es Apto y qué no es

Apto es una herramienta **privada** para consultoras ambientales y sus clientes: ordena el expediente antes de presentarlo (documentos por categoría, verificación, aprobación interna, versiones con huella y plazos) y da visibilidad del avance.

**No está afiliada a MiAmbiente ni a ninguna institución pública**, no reemplaza los sistemas oficiales de presentación (e-SEVIA) ni el criterio técnico de quien evalúa. Por eso los plazos y las listas de documentos se presentan como **referencia** (los plazos se ajustan con `PLAZOS_REFERENCIA`), y la página que ve el cliente se llama «Consulta de estado», para no confundirla con la consulta ciudadana que establece la ley.

**Quién usa Apto**

| Rol | Qué hace |
|---|---|
| **Director de proyectos** (`jefe`) | Aprueba internamente, devuelve con observaciones, administra el equipo y la configuración de su consultora |
| **Consultor ambiental** (`consultor`) | Crea expedientes, sube documentos y somete; ve solo lo suyo |
| **Cliente / promotor** (`promotor`) | Consulta el estado de su expediente; no ve comentarios internos ni el Índice de Preparación |
| **Administrador de la plataforma** (`admin`) | Crea consultoras, administra respaldos, suscripciones y cupones; no ve expedientes |

---

## Arquitectura

### Componentes

Una sola aplicación Flask sirve la API y las páginas estáticas; MySQL guarda los datos y los archivos van a disco o a un bucket compatible con S3.

```mermaid
flowchart LR
    subgraph Cliente["Navegador"]
        P["Páginas HTML + JS<br/>static/"]
    end

    subgraph App["Contenedor Docker · Gunicorn"]
        A["app.py<br/>crea la aplicación Flask"]
        R["Rutas (blueprints)<br/>permisos/rutas/"]
        N["Reglas de negocio<br/>reglas · inspección · calendario · tiempos"]
        S["Seguridad<br/>sesión · CSRF · roles · 2 pasos · límite de intentos"]
        T["Tareas en segundo plano<br/>respaldo diario · cobro simulado"]
    end

    DB[("MySQL 8<br/>datos y auditoría")]
    FS[("Archivos<br/>volumen o bucket S3")]
    BK[("Respaldos<br/>ZIP con huella")]

    P -- "HTTPS · JSON · X-Requested-With" --> R
    A --> R
    R --> S
    R --> N
    R --> DB
    R --> FS
    T --> DB
    T --> BK
    FS -. "copia de cada respaldo" .-> BK
```

### Capas del backend

`app.py` solo crea la aplicación; todo lo demás vive en el paquete `permisos/`. Las rutas son delgadas: validan la petición y llaman a las reglas; las reglas puras no tocan la base de datos.

```mermaid
flowchart TB
    subgraph Rutas["permisos/rutas/ · un blueprint por área"]
        direction LR
        r1["auth · cuenta · invitaciones"]
        r2["organizaciones · empresa · plan"]
        r3["expedientes · documentos · flujo"]
        r4["historial · colaboracion · equipo"]
        r5["dashboard · publico"]
        r6["plataforma · administradores · cobros"]
    end

    subgraph Dominio["Reglas de negocio"]
        direction LR
        d1["reglas.py<br/>semáforo · IPE · verificación · contraseñas"]
        d2["inspeccion.py<br/>PDF y ZIP seguros"]
        d3["calendario.py<br/>días hábiles · feriados · .ics"]
        d4["tiempos.py<br/>Mis tiempos"]
        d5["planes.py · suscripciones.py<br/>pasarela.py"]
    end

    subgraph Transversal["Transversal"]
        direction LR
        t1["seguridad.py<br/>sesión · CSRF · roles"]
        t2["totp.py · limitador.py"]
        t3["errores.py · registro_errores.py"]
        t4["auditoria.py"]
    end

    subgraph Infra["Infraestructura"]
        direction LR
        i1["bd.py<br/>MySQL"]
        i2["almacenamiento.py<br/>disco · S3 con firma SigV4"]
        i3["respaldos.py"]
        i4["config.py<br/>variables de entorno"]
    end

    Rutas --> Dominio
    Rutas --> Transversal
    Rutas --> Infra
    Dominio --> Infra
```

| Archivo | Qué tiene |
|---|---|
| `permisos/config.py` | Variables de entorno y constantes (categorías, plazos, roles) |
| `permisos/reglas.py` | Reglas puras: semáforo, Índice de Preparación, verificación de documentos, política de contraseñas |
| `permisos/inspeccion.py` | Revisión de PDF y ZIP: rechaza contenido activo y compresión anómala |
| `permisos/calendario.py` | Días hábiles con feriados de Panamá y calendario `.ics` |
| `permisos/tiempos.py` | Métricas de «Mis tiempos» |
| `permisos/bd.py` | Conexión a MySQL, consultas compartidas y preparación de la base al arrancar |
| `permisos/seguridad.py` | Sesión, protección CSRF y permisos por rol; el aislamiento entre empresas vive aquí (`puede_ver`, `exigir_gestion`, `exigir_jefe_de`, `filtro_de`) |
| `permisos/totp.py` | Verificación en dos pasos (TOTP, RFC 6238) y códigos de recuperación |
| `permisos/limitador.py` | Límite de intentos fallidos (login, recuperación, invitaciones) |
| `permisos/errores.py`, `registro_errores.py` | Forma única de los errores, cabeceras de seguridad y registro con identificador de petición |
| `permisos/auditoria.py` | Rastro de accesos y cambios de cuenta |
| `permisos/almacenamiento.py` | Archivos en disco local o en un servicio compatible con S3 (firma SigV4 propia) |
| `permisos/respaldos.py` | Respaldos (base + archivos) con verificación, retención y restauración |
| `permisos/planes.py`, `pasarela.py`, `suscripciones.py` | Planes y cobro **simulado** |
| `permisos/utiles.py` | Lectura de la petición, formato de salida y archivos subidos |
| `permisos/rutas/` | `auth`, `cuenta`, `invitaciones`, `organizaciones`, `empresa`, `plan`, `plataforma`, `administradores`, `cobros`, `colaboracion`, `dashboard`, `expedientes`, `documentos`, `flujo`, `historial`, `equipo`, `publico` |

Fuera del paquete: `schema.sql` (esquema), `scripts/` (`init_db.py`, `demo_produccion.py`, `migrar_archivos.py`), `sql/` (planes B manuales), `static/` (páginas, JS, CSS y tipografías propias), `tests/`, `k8s/` (histórico, ver [Historia](#historia-del-proyecto)) y `docs/`.

### Modelo de datos

Cada **organización** (consultora) tiene sus usuarios y expedientes; ninguna ve lo de otra. Un documento nunca se borra: cada subida es una versión nueva.

```mermaid
erDiagram
    organizaciones ||--o{ usuarios : "tiene"
    organizaciones ||--o{ expedientes : "es dueña de"
    organizaciones ||--o{ invitaciones : "emite"
    organizaciones ||--o| suscripciones : "contrata"
    organizaciones ||--o{ facturas : "recibe"
    cupones ||--o{ cupon_canjes : "se canjea en"
    organizaciones ||--o{ cupon_canjes : "usa"

    usuarios ||--o{ expedientes : "es responsable de"
    usuarios ||--o{ codigos_recuperacion : "guarda"
    usuarios ||--o{ eventos_cuenta : "registra"
    usuarios ||--o{ vistas_guardadas : "guarda"

    expedientes ||--o{ documentos : "contiene"
    documentos ||--o{ documento_versiones : "versiona"
    expedientes ||--o{ aprobaciones : "aprueba"
    expedientes ||--o{ resoluciones : "resuelve"
    expedientes ||--o{ observaciones : "devuelve con"
    expedientes ||--o{ comentarios : "comenta"
    expedientes ||--o{ historial_expediente : "audita"

    expedientes {
        int id PK
        string codigo UK
        string proyecto
        enum categoria "I, II, III"
        enum estado "pendiente, aprobado_interno, evaluacion, aprobado, rechazado"
        date fecha_ingreso
        date fecha_sometimiento "desde aquí corre el plazo"
        bool acceso_publico
    }
    documento_versiones {
        int version
        string sha256
        string codigo_trazabilidad UK
    }
    usuarios {
        int id PK
        string email UK
        enum rol "jefe, consultor, promotor, admin"
        bool activo
    }
```

### Despliegue en producción

```mermaid
flowchart LR
    U(["Persona usuaria"]) -- HTTPS --> D["Dominio de Railway<br/>proxy con X-Forwarded-For"]

    subgraph Railway["Proyecto de Railway"]
        direction TB
        W["Servicio web<br/>Dockerfile · Gunicorn 1 proceso, 8 hilos"]
        M[("MySQL 8")]
        V[("Volumen /data<br/>o Bucket S3")]
        W --> M
        W --> V
    end

    D --> W
    G["GitHub · rama main"] -- "despliegue automático" --> W
    G -- "Pre-Deploy: python scripts/init_db.py" --> M
    W -- "GET /health" --> W
```

Una sola réplica a propósito: el límite de intentos y el respaldo diario viven en la memoria del proceso. El mismo `Dockerfile` y el mismo `init_db.py` corren en local, en el CI y en Railway.

### Pipeline de integración y entrega

`main` está protegido: solo se integra con un Pull Request y el pipeline en verde.

```mermaid
flowchart LR
    C["Cambio en una rama"] --> PR["Pull Request hacia main"]
    PR --> CI

    subgraph CI["GitHub Actions · job test"]
        direction TB
        s1["MySQL 8 de servicio + schema.sql + init_db.py + seed"]
        s2["Levanta la app Flask"]
        s3["333 pruebas unitarias"]
        s4["12 suites de Robot Framework"]
        s5["Playwright · pruebas de navegador"]
        s1 --> s2 --> s3 --> s4 --> s5
    end

    CI -- "todo en verde" --> M["Merge a main"]
    M --> B["Job build · Docker Buildx"]
    B --> GH["Imagen en GHCR<br/>ghcr.io/…:latest"]
    M --> RW["Railway despliega main"]
    RW --> PD["Pre-Deploy · init_db.py"]
    PD --> OK["Producción"]
```

---

## Diagramas de flujo

### Vida de un expediente

Los estados internos son cinco; el cliente solo ve tres textos (*Pendiente de subsanación*, *En evaluación*, *Aprobado*, y *Rechazado* cuando corresponde).

```mermaid
stateDiagram-v2
    [*] --> pendiente : Crear expediente (consultor o jefe)
    pendiente --> aprobado_interno : Aprobar internamente, solo el director y con todos los documentos
    aprobado_interno --> pendiente : Devolver con observaciones, solo el director
    aprobado_interno --> evaluacion : Someter (corre el plazo en días hábiles)
    evaluacion --> aprobado : Registrar resolución, con número y fecha
    evaluacion --> rechazado : Registrar resolución, con número y fecha
    aprobado --> [*]
    rechazado --> [*]

    note right of pendiente
        El cliente ve «Pendiente de subsanación»
        (también en aprobado_interno)
    end note
```

Cada cambio de estado se escribe en el **historial** en la misma transacción, y la actualización es condicional (`WHERE estado = …`): si dos personas actúan a la vez, solo una cambia el estado.

### Subida de un documento

```mermaid
sequenceDiagram
    actor C as Consultor
    participant W as Navegador
    participant API as API Flask
    participant I as inspeccion.py
    participant FS as Almacenamiento
    participant DB as MySQL

    C->>W: Elige el archivo de una carpeta del expediente
    W->>API: POST /expedientes/{código}/documentos/{carpeta}/subir
    API->>API: Sesión, CSRF y permiso sobre el expediente
    API->>I: Solo PDF o ZIP, y la extensión debe coincidir con el contenido
    alt Contenido activo, ejecutable, ruta insegura o shapefile incompleto
        I-->>API: Rechazado
        API-->>W: 400 con el motivo
    else Archivo válido
        I-->>API: Aceptado
        API->>FS: Guarda el archivo
        API->>DB: Nueva versión con SHA-256 y código de trazabilidad
        API->>DB: Historial «subió nueva versión»
        alt Falla la base de datos
            API->>FS: Borra el archivo recién guardado
            API-->>W: 500
        else Todo bien
            API-->>W: 200 con versión y código de trazabilidad
        end
    end
```

El código de trazabilidad es `<expediente>-D<documento>-V<versión>-<8 primeros del SHA-256>`.

### Alta de cuentas y acceso

No hay registro abierto: todas las cuentas nacen de una invitación de un solo uso (vence en 72 h y solo se guarda su SHA-256).

```mermaid
flowchart TD
    A["Administrador de la plataforma<br/>/admin"] -- "crea la consultora" --> E["Enlace de invitación para el director"]
    E -- "se registra" --> J["Director de proyectos"]
    J -- "Equipo → invita" --> L["Enlace para cada consultor"]
    L -- "se registra" --> K["Consultor"]
    K -- "crea el acceso del cliente" --> P["Cliente / promotor<br/>contraseña temporal"]
    P -- "debe cambiarla en su primer ingreso" --> Q["Mi cuenta"]
```

```mermaid
sequenceDiagram
    actor U as Persona
    participant API as API Flask
    participant L as limitador.py
    participant DB as MySQL

    U->>API: POST /login (correo y contraseña)
    API->>L: ¿Más de 5 fallos en 1 minuto para este correo e IP?
    alt Excedió el límite
        L-->>API: Bloqueado
        API-->>U: 429
    else Puede intentar
        API->>DB: Verifica el hash de la contraseña
        opt Tiene dos pasos activos (obligatorios para administradores en producción)
            API-->>U: Pide el código TOTP
            U->>API: Código de 6 dígitos (cada código sirve una vez)
        end
        API-->>U: Cookie de sesión firmada (vence por inactividad)
    end
```

### Consulta de estado del cliente

```mermaid
flowchart TD
    A["Cliente abre /consulta/&lt;código&gt;<br/>sin cuenta"] --> B{"¿El expediente tiene<br/>acceso público?"}
    B -- "No" --> C["403: no se entrega ningún dato<br/>ni el PDF"]
    B -- "Sí" --> D["Estado público de 3 textos,<br/>consultor responsable y semáforo del plazo"]
    D --> E["Marca y contacto de la consultora"]
    D --> F["Resumen en PDF"]
    G["Solo el director cambia el acceso<br/>POST /expedientes/&lt;código&gt;/acceso-publico"] -.-> B
```

### Plazo en días hábiles (HU-08)

```mermaid
flowchart LR
    S["Someter<br/>fecha_sometimiento = hoy"] --> C["Cuenta de lunes a viernes,<br/>sin feriados nacionales"]
    C --> R{"Referencia por categoría<br/>I: 20 · II: 40 · III: 80 días"}
    R -- "Más del 25 % restante" --> V["En plazo"]
    R -- "Último 25 %" --> A["Por vencer<br/>aviso al equipo y al cliente"]
    R -- "Pasó el plazo" --> X["Vencido"]
    V --> I["Calendario .ics<br/>para la agenda"]
    A --> I
    X --> I
```

---

## Correr en local

**Requisitos:** Docker Desktop (con Docker Compose) y Git.

1. Clonar el repositorio: `git clone https://github.com/topicos127/Caso-8---Permisos-ambientales.git`
2. Copiar `.env.example` como `.env` y poner los valores. El equipo comparte el `.env` por el grupo; no se sube a GitHub.
3. En una terminal, en la carpeta del proyecto: `.\start.ps1` (con `-Demo` carga además 7 expedientes de demostración). Si Windows dice que la ejecución de scripts está deshabilitada, antes: `Set-ExecutionPolicy -Scope Process Bypass`.
4. Abrir `http://localhost:5000`.

Para bajar los cambios más recientes: `git pull` y `docker compose up -d --build`.

Sin Docker: `python seed_usuarios.py --demo` sobre una base MySQL ya creada con `schema.sql` (variables `DB_HOST`, `DB_PASSWORD`, `DB_NAME`).

---

## Variables de entorno

| Variable | Para qué |
|---|---|
| `MYSQL_ROOT_PASSWORD` | Contraseña de MySQL local |
| `MYSQL_DATABASE` | Nombre de la base (`permisos_ambientales`) |
| `SECRET_KEY` | Firma la cookie de sesión. Sin ella las sesiones se pierden al reiniciar |
| `SESSION_COOKIE_SECURE` | `true` solo en el despliegue con HTTPS |
| `JEFE_EMAIL` / `JEFE_PASSWORD` / `JEFE_NOMBRE` | Usuario jefe que se crea al arrancar si no existe (opcional; por defecto `jefe1@ejemplo.com` / `Jefe2026*`) |
| `SEED_DEMO` | `true` solo para cargar los datos de prueba con `scripts/init_db.py` (una vez). **Nunca en producción** |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` / `ADMIN_NOMBRE` | Primer administrador de la plataforma, que se crea al arrancar si no existe (por defecto `admin@ejemplo.com` / `Admin2026*`). **En el despliegue, definir una contraseña propia.** Los demás administradores se invitan desde `/admin` → «Administradores» |
| `ADMIN_DOMINIOS` | Dominios de correo permitidos para los administradores, separados por coma (por ejemplo `apto.com.pa`). Vacío = cualquiera. En producción la app no arranca si `ADMIN_EMAIL` no cumple |
| `ADMIN_EXIGE_2FA` | Obliga a los administradores a activar los dos pasos al entrar. Por defecto `true` en producción y `false` en local |
| `ORG_POR_DEFECTO` | Empresa que recibe los datos anteriores a la separación por empresa (por defecto `Consultora Demo`) |
| `SESION_MINUTOS` | Minutos de inactividad antes de cerrar la sesión (120) |
| `INVITACION_HORAS` | Vigencia de un enlace de invitación (72) |
| `ALMACENAMIENTO` | `local` (volumen, por defecto) o `s3` |
| `S3_ENDPOINT` / `S3_BUCKET` / `S3_REGION` / `S3_ACCESS_KEY` / `S3_SECRET_KEY` | Servicio compatible con S3 (Cloudflare R2, Backblaze B2, MinIO, AWS) cuando `ALMACENAMIENTO=s3` |
| `UPLOADS_DIR` / `BACKUP_DIR` | Carpetas de archivos y de respaldos (`/app/uploads`, `/app/respaldos`) |
| `PLAZOS_REFERENCIA` | Plazos de referencia por categoría, en días hábiles desde el sometimiento (por defecto `I=20,II=40,III=80`). Son una guía, no una fuente oficial |
| `COBRO_AUTOMATICO` | Renovación, reintentos y gracia de las suscripciones simuladas (cada 30 min). `false` lo apaga |
| `RESPALDO_AUTOMATICO` / `RESPALDO_HORA` / `RESPALDOS_CONSERVAR` | Respaldo diario (hora de Panamá, 2 a. m. por defecto) y cuántos se conservan (14) |
| `LOGIN_MAX_FALLOS` / `LOGIN_VENTANA_SEGUNDOS` | Límite de intentos fallidos de login (5 por 60 s) |
| `DB_HOST` / `DB_PORT` / `DB_USER` / `DB_PASSWORD` / `DB_NAME` | Conexión a MySQL en el despliegue. `DB_SSL_CA` apunta al `ca.pem` si la base externa exige SSL |
| `PROXY_SALTOS` | Cantidad de proxies delante de la app (`1` en Railway) |

---

## Despliegue en Railway

La aplicación y la base de datos corren en el mismo proyecto de Railway, con el `Dockerfile` del repositorio. Railway ya no permite `railway.json` en servicios nuevos, así que todo se configura desde el panel.

1. **Proyecto:** crear el proyecto con **Database → MySQL** (queda vacío: `init_db.py` crea las tablas) y, si se quiere guardar archivos y respaldos fuera del servidor, un **Bucket**. Después **GitHub Repository**, rama `main`; Railway detecta el `Dockerfile`.
2. **Variables de la app** (pestaña *Variables*). La base se enlaza con variables de referencia al servicio `MySQL`, sin copiar contraseñas:

   | Variable | Valor |
   |---|---|
   | `DB_HOST` | `${{MySQL.MYSQLHOST}}` |
   | `DB_PORT` | `${{MySQL.MYSQLPORT}}` |
   | `DB_USER` | `${{MySQL.MYSQLUSER}}` |
   | `DB_PASSWORD` | `${{MySQL.MYSQLPASSWORD}}` |
   | `DB_NAME` | `${{MySQL.MYSQLDATABASE}}` |
   | `SECRET_KEY` | texto aleatorio de 32 caracteres o más |
   | `SESSION_COOKIE_SECURE` | `true` |
   | `PROXY_SALTOS` | `1` (la IP real llega en `X-Forwarded-For`; sin esto el límite de intentos y el registro de accesos usarían la IP del proxy) |
   | `ADMIN_EMAIL`, `ADMIN_PASSWORD` | el administrador de la plataforma, con contraseña propia |

   - Con `SESSION_COOKIE_SECURE=true` la app **se niega a arrancar** si `SECRET_KEY` es corta o si `ADMIN_PASSWORD` sigue con la contraseña de prueba.
   - En producción la app crea **solo al primer administrador**; los demás se invitan desde `/admin` → «Administradores» con un enlace de un solo uso. Todos tienen los mismos permisos, nadie puede desactivarse a sí mismo y la plataforma nunca se queda sin un administrador activo. Cada administrador debe activar los **dos pasos en su primer ingreso** (tenga a mano una app de autenticación y guarde los códigos de recuperación). Si alguien pierde el acceso, otro puede «Restablecer acceso» desde la misma pestaña.
   - Las empresas y sus directores se crean desde `/admin`. `JEFE_EMAIL`, `JEFE_PASSWORD` y `ORG_POR_DEFECTO` no se usan salvo que se fuerce `JEFE_INICIAL=true` (pensado para local y pruebas).
   - **No use `SEED_DEMO=true` en producción:** crearía las cuentas de prueba.
3. **Archivos y respaldos.** Un servicio de Railway admite un solo volumen. Elegir una opción:
   - **Volumen:** montarlo en `/data` y definir `UPLOADS_DIR=/data/uploads` y `BACKUP_DIR=/data/respaldos`. Sencillo, pero archivos y respaldos viven en el mismo disco.
   - **Bucket (recomendado):** `ALMACENAMIENTO=s3` con `S3_ENDPOINT`, `S3_BUCKET`, `S3_REGION`, `S3_ACCESS_KEY` y `S3_SECRET_KEY`. Los documentos van al bucket y cada respaldo se copia allí también.
4. **Settings → Deploy → Pre-Deploy Command:** `python scripts/init_db.py` (aplica `schema.sql`; es idempotente).
5. **Settings → Deploy → Healthcheck Path:** `/health`.
6. **Una sola réplica.**
7. **Settings → Networking → Generate Domain** para la URL pública. El administrador entra por `/admin`.

Después del primer despliegue: abrir `/estado`, entrar a `/admin`, crear la primera empresa y usar su enlace de invitación para registrar al director de proyectos; con esa cuenta invitar al equipo, subir un documento y, en «Respaldos» (administrador), hacer uno y pulsar «Verificar».

---

## Datos y cuentas de demostración

### Demostración en producción

`scripts/demo_produccion.py` carga **dos consultoras ficticias** con todo lo necesario para presentar la plataforma: *Consultora Ambiental Istmo* (12 expedientes, 3 clientes) y *EcoGestión del Pacífico* (8 expedientes, 2 clientes, con otro color y logo). Cada una tiene 2 directores de proyectos y 3 consultores. Hay expedientes en los cinco estados y en las tres categorías, con plazos vencidos, por vencer y en plazo, documentos reales descargables (con versiones y huella), historial, comentarios internos, una devolución con observaciones y un rastro de accesos.

En Railway, en la pestaña **Console** del servicio de la app:

```
DEMO_PASSWORD='SuClaveDeDemo1' python scripts/demo_produccion.py
```

- Todas las cuentas usan la contraseña de `DEMO_PASSWORD` (mínimo 8 caracteres, con mayúscula y número); no queda escrita en el repositorio. Los correos son `direccion@istmo.demo`, `consultor1@istmo.demo`, `cliente1@istmo.demo`, `direccion@pacifico.demo`… (el script imprime la lista completa).
- Volver a ejecutarlo **rehace** los datos con fechas nuevas (conviene antes de cada presentación). `--borrar` elimina las dos empresas y todo lo suyo, archivos incluidos.
- Solo toca empresas con RUC `DEMO-…`: nunca datos reales.
- Mientras no presente, desactive las dos empresas desde **Empresas** (bloquea el acceso sin borrar nada) o bórrelas.
- Es distinto de `SEED_DEMO=true`, que crea cuentas con contraseñas conocidas y **no debe usarse en producción**.

### Cuentas de prueba (solo en local)

| Cuenta | Correo / contraseña |
|---|---|
| Jefe | `jefe1@ejemplo.com` / `Jefe2026*` (lo crea la app al arrancar) |
| Consultor | `consultor1@ejemplo.com` / `Clave123` · `consultor2@ejemplo.com` / `Clave2026` |
| Promotor | `promotor1@ejemplo.com` / `Clave456` |
| Administrador de la plataforma | `admin@ejemplo.com` / `Admin2026*`. Entra por su propia URL, `http://localhost:5000/admin` (no se enlaza desde la página pública, y no ve expedientes) |
| Segunda empresa («Ambiental del Pacífico») | jefe `jefe2@ejemplo.com` / `Jefe2026*` y consultor `consultor3@ejemplo.com` / `Clave2026`. Sirve para comprobar que una consultora no ve lo de otra |

Si tu base local se creó antes de la política de contraseñas del Sprint 9, vuelve a correr el seed (`.\start.ps1` lo hace). Con `.\start.ps1 -Demo` se cargan además 7 expedientes de demostración con fechas relativas a hoy (para uno en riesgo, abre el `SP-A8-2026-107`).

---

## Pruebas

Las **pruebas unitarias** no necesitan base de datos (y conviene correrlas **sin** las variables `DB_*` puestas: simulan la base, y con una al alcance algunas pruebas de equipo y de sesión cambian de comportamiento):

```
pip install -r requirements-test.txt
python -m unittest tests/test_semaforo.py tests/test_sprint9.py tests/test_ipe.py tests/test_ipe_api.py tests/test_documentos.py tests/test_equipo.py tests/test_sprint10.py tests/test_plataforma.py tests/test_sigv4_botocore.py tests/test_demo_produccion.py tests/test_plurales.py tests/test_sitio.py tests/test_planes.py tests/test_schema.py tests/test_fuentes.py tests/test_tiempos.py tests/test_posicionamiento.py
```

Las de **Robot Framework** necesitan la app corriendo en `http://localhost:5000` con la base recién sembrada (registran usuarios y crean expedientes; **nunca correrlas contra Railway**):

```
robot --outputdir resultados tests/login tests/sprint4 tests/sprint5 tests/sprint6 tests/sprint7 tests/sprint8 tests/sprint9 tests/sprint10 tests/plataforma tests/consultora tests/planes tests/tiempos
```

Las **pruebas de navegador (Playwright)** recorren lo que ve una persona: el sitio público, las tipografías, entrar y crear un expediente, suscribirse con una tarjeta de prueba, un cobro rechazado hasta el solo lectura y el menú en el celular. Crean su propia consultora, así que no tocan los datos sembrados:

```
pip install -r requirements-test.txt && python -m playwright install chromium
python -m unittest tests/e2e/test_flujos.py -v
```

Con `E2E_CANAL=msedge` (o `chrome`) usan el navegador ya instalado en vez de Chromium.

El pipeline de GitHub Actions corre todo en cada Pull Request hacia `main` y en cada push a `main`. Las pruebas de Robot inician sesión con los keywords de `tests/recursos/sesion.resource`.

---

## Reglas de negocio y funcionalidades

### Documentos (HU-01): solo PDF y ZIP, revisados y versionados

- La extensión debe coincidir con el contenido. Un **PDF** se rechaza si trae JavaScript, acciones `/Launch`, archivos incrustados o multimedia activa (también dentro de objetos comprimidos o con nombres camuflados con `#xx`). Un **ZIP** se rechaza si trae ejecutables o scripts (por extensión o por firma), rutas con `..`, enlaces simbólicos, contraseña, otros comprimidos o una compresión anómala; sus PDF se revisan igual.
- En la carpeta **Cartografía**, el ZIP debe traer `.shp`, `.shx` y `.dbf`.
- **Un documento nunca se elimina** (`.../eliminar` responde 405). Cada subida es una versión nueva con su huella SHA-256 y un código de trazabilidad único; las versiones anteriores se conservan y se descargan.
- Fecha real de vencimiento opcional y aviso a 15, 30 o 45 días (HU-05).
- El ZIP de todo el expediente se descarga como `<codigo>_<AAAA-MM-DD>.zip` (HU-06).

### Índice de Preparación del Expediente (HU-15)

`IPE = 0,5 × D + 0,3 × P + 0,2 × V`, de 0 a 100, redondeado con las mitades hacia arriba:

| Componente | Cálculo |
|---|---|
| D · documentos | recibidos ÷ requeridos por la categoría × 100 |
| P · plazo | en plazo o resuelto 100 · por vencer 50 · vencido 0 (el semáforo de HU-07) |
| V · vigencia | 100 menos 25 por cada documento que vence en menos de 30 días (mínimo 0) |

Bandas: **Listo** desde 80, **En preparación** de 50 a 79, **En riesgo** por debajo de 50. Un expediente nuevo sin documentos vale 50. `GET /expedientes/<codigo>` devuelve el valor, la banda, el desglose y las **próximas acciones**; `GET /expedientes?orden=ipe` ordena de menor a mayor y `GET /dashboard` trae las 5 prioridades. Solo la consultora lo recibe: para el promotor no existe.

### Plazos y semáforo (HU-07, HU-08)

El plazo corre **desde el sometimiento**, en días hábiles (lunes a viernes, sin los feriados nacionales de Panamá). El semáforo muestra *en plazo*, *por vencer* (último 25 %) y *vencido*; hay aviso en pantalla y un calendario `.ics` para la agenda. Los plazos de referencia (`I=20`, `II=40`, `III=80`) se ajustan con `PLAZOS_REFERENCIA` y son una guía: confirme el reglamento vigente de MiAmbiente.

### Mis tiempos

Panel de la consultora, solo para su equipo: días de preparación (del ingreso al sometimiento), días hábiles de respuesta (del sometimiento a la resolución registrada), devoluciones internas por expediente, documentos reentregados y aprobación, por categoría y por mes de ingreso. Se calcula con lo que Apto ya guarda; sirve para medir el efecto de usar la plataforma comparando antes y después. El consultor ve lo suyo y el director, lo de toda la consultora.

### Resolución y devolución (HU-13)

El director registra la resolución de MiAmbiente (aprobado o rechazado, con número y fecha) o **devuelve con observaciones** un expediente que aún no se ha sometido: si estaba aprobado internamente vuelve a *pendiente*; si ya estaba pendiente, las observaciones quedan registradas. Solo el director aprueba internamente; un consultor que lo intenta recibe 403.

### Historial (HU-14)

La tabla `historial_expediente` registra `creó`, `subió documento`, `subió nueva versión`, `aprobó`, `sometió`, `registró aprobación` o `rechazo de MiAmbiente`, `devolvió con observaciones`, `reasignó`, `cambió el responsable`, `cambió acceso público` y `creó cuenta del promotor`, con el usuario de la sesión y la fecha y hora de Panamá, en la misma transacción que la acción. El jefe ve todo, el consultor solo lo de sus expedientes y el promotor recibe 403. Es de solo lectura (`POST`, `PUT`, `PATCH` y `DELETE` responden 405).

### Plataforma multiempresa

Cada **empresa** tiene sus usuarios y sus expedientes, y ninguna ve lo de otra. La regla vive en un solo lugar (`permisos/seguridad.py`); un expediente de otra empresa responde 404, como si no existiera. Las bases anteriores se migran solas al arrancar: sus usuarios y expedientes pasan a la empresa por defecto.

- **Cuentas.** Sin servicio de correo, la recuperación funciona con **códigos de recuperación** (se muestran una sola vez); si no los tiene, su jefe le genera una contraseña temporal (al jefe, el administrador). Las contraseñas temporales y los códigos cierran las sesiones abiertas.
- **Seguridad de la cuenta.** Verificación en dos pasos opcional (TOTP compatible con Google/Microsoft Authenticator, Authy y 1Password; el secreto se guarda cifrado y cada código sirve una vez), «cerrar sesión en los demás dispositivos», sesión que vence por inactividad, límite de intentos, aceptación de términos y privacidad, y cabeceras de seguridad con una política de contenido sin scripts en línea. `Strict-Transport-Security` y la cookie `Secure` se activan con `SESSION_COOKIE_SECURE=true`.
- **Sesión y CSRF.** La sesión vive en una cookie firmada. Los `POST` con sesión deben llevar `X-Requested-With: fetch`; `apiFetch` de `static/js/api.js` la agrega sola.
- **Archivos y respaldos.** Con `ALMACENAMIENTO=s3` los documentos van a un bucket (para pasar los que ya hay en disco: `python scripts/migrar_archivos.py --simular` y luego sin `--simular`). Los respaldos (`/plataforma` → «Respaldos») traen la base completa y los documentos en un ZIP con su huella; se pueden verificar, descargar y restaurar (antes de restaurar se guarda uno del estado actual). Con `RESPALDO_AUTOMATICO=true` se hace uno cada día. `/estado` y `/health` muestran si la base y los archivos responden; `/plataforma/errores` guarda los últimos errores con un código que la persona afectada puede citar.
- **Trabajo en equipo.** Responsable de cada expediente, comentarios internos (el promotor no los ve), vistas guardadas de filtros, búsqueda global con `Ctrl+K`, exportación de la cartera a Excel y del historial a CSV (sin inyección de fórmulas), marca propia por empresa (nombre, color y logo, que también salen en el PDF y en la consulta pública) y guía de primeros pasos.
- **Mi consultora (director).** Siete pestañas: *Marca*, *Datos de la empresa*, *Políticas* (dos pasos obligatorios para el equipo, cierre por inactividad propio de 15 a 120 minutos), *Uso*, *Mis datos* (ZIP con cartera, historial, comentarios, equipo y todos los documentos con su índice SHA-256), *Accesos* y *Titularidad*. No hay feriados propios por empresa a propósito: cambiarlos distorsionaría el vencimiento legal.
- **Equipo de consultores (HU-16).** El jefe da de **alta** (contraseña temporal que se muestra una vez), da de **baja** (el consultor ya no entra, pero sus expedientes e historial se conservan) y **reasigna** los expedientes de un consultor desactivado a otro.
- **Uso en el celular (HU-12).** En pantallas de 820 px o menos el menú se abre con el botón **Menú** y las listas se muestran como tarjetas, sin desplazamiento horizontal.
- **Qué no cubre, a propósito.** No hay dominio propio ni avisos por correo. Los textos de términos y privacidad son una base de trabajo y **deben revisarse con asesoría legal** antes de su uso comercial. La firma S3 se verificó contra botocore y contra un servicio S3 emulado, no contra un proveedor real: pruebe con su bucket antes de depender de él.

### Planes y cobro simulado

Apto se cobra **por consultora** (no por persona). Es un proyecto académico: **ningún cobro es real**, todo pasa dentro de la aplicación y la pantalla lo dice.

| Plan | Mes | Año (10 meses) | Equipo | Expedientes activos | Almacenamiento | Incluye además |
|---|---|---|---|---|---|---|
| Inicio | US$ 49 | US$ 490 | 3 | 15 | 5 GB | — |
| Profesional | US$ 99 | US$ 990 | 10 | 60 | 25 GB | exportar todos los datos, dos pasos obligatorios para el equipo |
| Empresa | US$ 199 | US$ 1,990 | 25 | sin tope práctico | 100 GB | soporte prioritario, acompañamiento de arranque |

- **Prueba:** una consultora nueva empieza con 14 días del plan Profesional, sin tarjeta. Las anteriores a los planes quedan en **cortesía**.
- **Cobro:** suscripción automática, con ITBMS (7 %). Subir de plan se cobra al momento descontando lo que sobraba; bajar entra al renovar y solo si el uso cabe en el plan menor.
- **Cupón:** `LANZAMIENTO20` (20 % durante 12 meses, 5 usos; una consultora lo usa una sola vez).
- **Si el cobro falla:** aviso, 3 días de gracia con un reintento diario y después **solo lectura** (se puede consultar y descargar todo, no crear ni cambiar). **Nunca se borran datos.**
- **Límites blandos:** se avisa al llegar al 80 % y solo se bloquea *crear*; lo ya cargado siempre se ve y se descarga.
- **Tarjetas de prueba** (cualquier fecha futura y CVC): `4242 4242 4242 4242` y `5555 5555 5555 4444` aprobadas · `4000 0000 0000 0002` rechazada · `4000 0000 0000 9995` fondos insuficientes. El número y el CVC se validan y se descartan: solo se guarda la marca, los últimos 4 dígitos y un identificador opaco.
- **Quién cambia qué:** cualquier director ve «Plan y facturación»; cambiar de plan, la tarjeta o cancelar es solo del titular.
- **Administración → «Suscripciones»:** ingreso mensual simulado, consultoras por plan y estado, avisos y cupones. Para demostraciones, `POST /plataforma/suscripciones/<empresa>/simular {"dias": 31}` corre el cobro como si hubieran pasado esos días.
- **Coherencia con el sitio:** `tests/test_planes.py` compara precios, límites y cupón de `planes.html` e `index.html` con `permisos/planes.py`; si se cambia uno sin el otro, falla.

---

## Referencia de la API

Todas las respuestas son JSON. Las rutas con sesión devuelven 401 sin sesión y 403 sin permiso.

**Expedientes y flujo**

| Endpoint | Quién | Qué hace |
|---|---|---|
| `GET /expedientes`, `GET /expedientes/<codigo>` | jefe, consultor (lo suyo) | Lista y detalle, con IPE y próximas acciones |
| `POST /expedientes/<codigo>/documentos/<carpeta>/subir` | jefe, consultor | Sube una versión nueva |
| `GET .../versiones`, `GET .../versiones/<n>/descargar` | jefe, consultor | Versiones de un documento |
| `GET /documentos/trazabilidad/<codigo>` | jefe, consultor | Busca por código de trazabilidad |
| `POST /expedientes/<codigo>/aprobar` | **solo jefe** | Aprobación interna (motivo obligatorio) |
| `POST /expedientes/<codigo>/devolver` | **solo jefe** | Devuelve con observaciones |
| `POST /expedientes/<codigo>/someter` | jefe, consultor | Somete a MiAmbiente; corre el plazo |
| `POST /expedientes/<codigo>/resolucion` | jefe | Registra aprobado o rechazado, con número y fecha |
| `POST /expedientes/<codigo>/acceso-publico` | **solo jefe** | Activa o desactiva la consulta pública |
| `GET /expedientes/<codigo>/pdf` | jefe, consultor | Resumen en PDF |
| `GET /expedientes/<codigo>/historial`, `GET /historial` | jefe (todo), consultor (lo suyo) | Historial |

**Equipo**

| Endpoint | Jefe | Consultor | Promotor | Sin sesión |
|---|---|---|---|---|
| `GET /consultores` | 200 | 403 | 403 | 401 |
| `POST /consultores` (`nombre`, `email`, `password` opcional) | 201 (400 clave débil, 409 correo repetido) | 403 | 403 | 401 |
| `POST /consultores/<id>/desactivar` · `/activar` | 200 (409 si ya está así) | 403 | 403 | 401 |
| `POST /consultores/<id>/reasignar` (`destino_id`) | 200 (409 si el consultor sigue activo) | 403 | 403 | 401 |

**Público**

| Endpoint | Qué hace |
|---|---|
| `GET /health` | Verificación de servicio (la usa Railway) |
| `GET /estado` | Estado de la base y los archivos |
| `GET /consulta/<codigo>` | Consulta de estado; 403 si el expediente no tiene acceso público |

---

## Historia del proyecto

| Sprint | Fechas | Entrega principal |
|---|---|---|
| 0 a 3 | 29 ago – 19 sep | Backlog, historias de usuario, contenedores, prototipo navegable con MySQL y contraseñas con hash |
| 4 | oct | Subida real de documentos, roles, verificación de requisitos por categoría (Kubernetes con Tilt) |
| 5 | 13 oct | Panel de plazos y semáforo, flujo de estados, pipeline de CI/CD con Robot Framework |
| 6 | 23 oct | Docker Compose, buscador, alertas, PDF, `.env`, diseño para celular (Render y Aiven) |
| 7 | 10 nov | Sesión real, permisos por expediente, semáforo HU-07 (entra el equipo de Ismael y Louis) |
| 8 | 15 nov | Rol de jefe (HU-13) e historial (HU-14) |
| 9 | 22 nov | Backend reorganizado en `permisos/`, IPE (HU-15), equipo de consultores, celular, Railway (entra Helio como Product Owner) |
| 10 | 30 nov – 4 dic | Plazos en días hábiles (HU-08), multiempresa, vencimientos, resolución y devolución, planes, «Mis tiempos», auditoría de seguridad, pruebas de navegador y entrega |

Notas de diseño:

- **Kubernetes** (`k8s/`) es histórico: el despliegue real es Railway. Se conserva como evidencia del Sprint 4.
- Los planes B de las migraciones, si la app no pudo preparar la base al arrancar, están en `sql/sprint8_manual.sql`, `sql/sprint9_manual.sql` y `sql/sprint10_manual.sql`.
- Los documentos del proyecto (planes de sprint, informes, guías, facturas) están en la rama [`context`](../../tree/context/docs), separados del código.

**Equipo:** Helio Castillo (Product Owner y Scrum Master) · Ismael Ramos (Backend y DevOps) · Louis Wiltshire (Calidad y Seguridad). Equipo fundador, del Sprint 0 al 6: Nathaly, José y Abdiel. Profesora: María Félix Mosquera.
