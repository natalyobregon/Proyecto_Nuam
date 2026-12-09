<p align="center">
  <img src="docs/img/portada_login.png" alt="Pantalla de inicio de sesión de Nuam" width="900">
</p>

# Nuam – Sistema de Calificaciones Tributarias

Aplicación web en Django para ingresar, consultar, modificar y eliminar (lógicamente) calificaciones
tributarias de instrumentos, con cálculo de factores, carga masiva por CSV y bitácora de auditoría.
Proyecto Integrado TIHV43, Unidad 3.

> **De montos a factores:** el operador de una corredora ingresa los 30 montos (columnas 8 a 37 del
> certificado SII N.º 70) y el sistema calcula los 30 factores con 8 decimales exactos.
> `factor = monto de la columna ÷ suma de los montos de las columnas 8 a 19`

## 🌐 Aplicación en línea

| | |
|---|---|
| **Instancia** | 👉 **[https://PEGAR-AQUI-EL-LINK-DE-LA-INSTANCIA](https://PEGAR-AQUI-EL-LINK-DE-LA-INSTANCIA)** |
| **Repositorio** | https://github.com/natalyobregon/Proyecto_Nuam |

Usuarios de prueba (solo para demostración; ver la sección [Usuarios de prueba](#usuarios-de-prueba)).

## Qué puede hacer

- **Inicio de sesión por rol** (operador y administrador), con bloqueo tras 5 intentos fallidos y sesión de 30 minutos.
- **Mantenedor** con filtros (instrumento, mercado, origen, período), factores 8 a 37 y mensaje «sin registros».
- **Ingreso en 3 pasos:** datos básicos, montos y factores. El cálculo es automático y se valida que la suma de los factores 8 a 19 no supere 1.
- **Modificar y eliminar** (eliminación lógica, con confirmación) solo sobre lo propio; lo oficial de la Bolsa es de solo lectura.
- **Carga masiva por CSV** con vista previa, errores por fila y columna, y actualización por llave única.
- **Bitácora de auditoría** inalterable, que el administrador puede consultar (usuario, fecha y hora, acción, IP, valor anterior y nuevo).
- **Aislamiento por corredora:** cada una ve solo sus calificaciones y, en solo lectura, las oficiales de la Bolsa.

## Capturas

<p align="center">
  <img src="docs/img/grilla.png" alt="Mantenedor de calificaciones del operador" width="800"><br>
  <em>Mantenedor del operador: filtros, grilla con origen y fuente, y acciones por fila.</em>
</p>

<p align="center">
  <img src="docs/img/bitacora.png" alt="Bitácora de auditoría del administrador" width="800"><br>
  <em>Bitácora de auditoría (vista del administrador).</em>
</p>

## Tecnologías

| Capa | Tecnología |
|---|---|
| Lenguaje y framework | Python 3.12+ y Django (arquitectura monolítica modular, patrón MVT) |
| Base de datos | MySQL 8 (decimales exactos con `DECIMAL`) |
| Servidor (producción) | Nginx + Gunicorn + systemd, con HTTPS |
| Interfaz | Plantillas de Django, CSS y JavaScript propios, Bootstrap local (sin CDN) |

## Descargar y usar el proyecto (resumen rápido)

Necesitas **Python 3.12+**, **Git** y **MySQL 8** (en Windows, con WAMP). El detalle y los problemas frecuentes están más abajo.

```powershell
# 1. Descargar el código
git clone https://github.com/natalyobregon/Proyecto_Nuam.git
cd Proyecto_Nuam
# git checkout Nataly        # solo si el código aún no está en main

# 2. Entorno virtual y dependencias
python -m venv .venv
.venv\Scripts\activate        # en Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt

# 3. Crear la base (en phpMyAdmin > SQL, o en el cliente de MySQL)
#    CREATE DATABASE nuam_calificaciones CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

# 4. Configuración: copiar .env.example a .env y completar SECRET_KEY y los datos de la base
copy .env.example .env       # en Linux/Mac: cp .env.example .env

# 5. Crear las tablas, el usuario de la aplicación y los datos de ejemplo
python manage.py migrate --database=admin
python manage.py permisos_db
python manage.py cargar_datos

# 6. Iniciar el sistema
python manage.py runserver
```

Abre **http://127.0.0.1:8000** e ingresa con alguno de los usuarios de prueba.

Para generar una `SECRET_KEY`: `python -c "import secrets; print(secrets.token_urlsafe(50))"`

## Equipo

| Integrante | Rol / aporte |
|---|---|
| _Nombre 1_ | _Completar_ |
| _Nombre 2_ | _Completar_ |
| _Nombre 3_ | _Completar_ |

---

## Instalación detallada

### Requisitos

- Windows con **WAMP** (MySQL 8.x y phpMyAdmin). Probado con MySQL 8.4.7.
- **Python 3.12 o superior** (probado con 3.14).
- Git.

### Instalación en Windows con WAMP

#### 1. Clonar el proyecto

```powershell
git clone https://github.com/natalyobregon/Proyecto_Nuam.git
cd Proyecto_Nuam
git checkout Nataly
```

#### 2. Entorno virtual y dependencias

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Si PowerShell bloquea la activación, ejecuta una vez:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

#### 3. Crear la base de datos

Con WAMP en verde, abre phpMyAdmin (`http://localhost/phpmyadmin`), pestaña **SQL**, y ejecuta:

```sql
CREATE DATABASE nuam_calificaciones
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
```

#### 4. Archivo `.env`

Copia `.env.example` a `.env` y complétalo. El archivo `.env` no se sube a git.

```
SECRET_KEY=<clave larga y aleatoria>
DEBUG=True
DB_NAME=nuam_calificaciones
DB_USER=nuam_app
DB_PASSWORD=
DB_ADMIN_USER=root
DB_ADMIN_PASSWORD=
DB_HOST=127.0.0.1
DB_PORT=3306
ALLOWED_HOSTS=localhost,127.0.0.1
```

- `DB_USER` / `DB_PASSWORD`: usuario con el que corre la aplicación (mínimo privilegio, se crea en el paso 5).
  `DB_PASSWORD` puede quedar vacío en desarrollo local; en el servidor de producción conviene ponerle una clave
  (y volver a ejecutar `permisos_db` para aplicarla).
- `DB_ADMIN_USER` / `DB_ADMIN_PASSWORD`: administrador de la base (el `root` de WAMP). Solo se usa para migrar
  y para crear el usuario de la aplicación. Si `root` tiene contraseña, escríbela en `DB_ADMIN_PASSWORD`.

Para generar una `SECRET_KEY`:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Variables opcionales: `LOGIN_MAX_INTENTOS` (5), `LOGIN_BLOQUEO_MINUTOS` (15), `SESION_MINUTOS` (30),
`CONFIAR_X_FORWARDED_FOR` (False).

#### 5. Crear las tablas y cargar datos de ejemplo

```powershell
python manage.py migrate --database=admin
python manage.py permisos_db
python manage.py cargar_datos
```

- `migrate --database=admin` crea las tablas con el administrador.
- `permisos_db` crea el usuario `nuam_app` con mínimo privilegio (ver "Seguridad de la base de datos").
- `cargar_datos` crea la Bolsa, dos corredoras y tres usuarios de prueba. Se puede repetir sin duplicar.

#### 6. Ejecutar

```powershell
python manage.py runserver
```

Abre `http://127.0.0.1:8000`.

## Usuarios de prueba

Todos tienen la clave `Ventana123$` (solo para desarrollo; cámbiala fuera de él).

| Usuario             | Rol           | Corredora            |
|---------------------|---------------|----------------------|
| `admin_nuam`        | Administrador | (ninguna)            |
| `operador_andes`    | Operador      | Corredora Andes S.A. |
| `operador_pacifico` | Operador      | Corredora Pacífico S.A. |

## Roles y permisos

El acceso se controla siempre en el servidor, con mínimo privilegio.

| Funcionalidad                              | Operador | Administrador |
|--------------------------------------------|:--------:|:-------------:|
| Consultar calificaciones                   | Sí (las de su corredora y las de la Bolsa, solo lectura) | Sí |
| Ingresar, modificar y eliminar calificaciones | Sí (solo las de su corredora) | No |
| Editar factores                            | Sí       | No            |
| Carga masiva por CSV                       | Sí       | No            |
| Consultar la bitácora                      | No       | Sí            |
| Administrar usuarios                       | No       | Sí            |

Un intento de acceso sin permiso muestra "Acceso denegado" (403) y queda registrado en la bitácora.

## Seguridad de la base de datos (bitácora de solo inserción)

La aplicación no se conecta como `root`. Usa `nuam_app`, que:

- no puede crear, modificar ni borrar tablas (sin `CREATE`, `ALTER`, `DROP`);
- tiene `SELECT`, `INSERT`, `UPDATE` y `DELETE` sobre las tablas de datos;
- tiene **solo `SELECT` e `INSERT`** sobre `registro_auditoria` (la bitácora).

Así, aunque alguien lograra ejecutar SQL desde la aplicación, no podría editar ni borrar la bitácora.
Esto se suma a la protección del modelo en Django (`save`/`delete` de la bitácora lanzan error).

```powershell
python manage.py permisos_db              # crea o actualiza el usuario y sus permisos
python manage.py permisos_db --dry-run    # muestra el SQL sin ejecutarlo
python manage.py permisos_db --verificar  # prueba con nuam_app: SELECT/INSERT sí, UPDATE/DELETE no
```

La verificación debe mostrar `SELECT` e `INSERT` permitidos y `UPDATE` y `DELETE` rechazados (error 1142).
Deja un registro `verificacion_permisos_db` en la bitácora; es normal, porque esa tabla no se puede borrar.

**Cuándo repetir `permisos_db`:** después de cada migración que cree tablas nuevas, para que `nuam_app`
tenga permisos sobre ellas. Las migraciones siempre se ejecutan con el administrador:

```powershell
python manage.py migrate --database=admin
python manage.py permisos_db
```

**Limitación conocida:** como la bitácora no se puede modificar, no se puede borrar un usuario que tenga
registros en ella (Django intentaría poner su referencia en `NULL`). Los usuarios se desactivan, no se eliminan.

## Registros (logs)

Además de la bitácora de la base de datos (quién hizo qué con las calificaciones), la aplicación escribe
registros técnicos en la carpeta `logs/` (o en `LOG_DIR`), con rotación automática (5 MB × 5 archivos):

| Archivo | Contenido |
|---------|-----------|
| `logs/nuam.log` | Errores de Django (500, problemas de configuración) y eventos de la aplicación. |
| `logs/seguridad.log` | `login`, `login_fallido`, `logout`, `acceso_denegado` y las altas, cambios y bajas de calificaciones. |

Cada línea trae fecha, nivel, usuario (id), IP y motivo. **Nunca** se escriben contraseñas, el usuario que se
tecleó en el login (podría traer una clave por error) ni los montos o factores ingresados. `LOG_NIVEL=DEBUG`
en el `.env` sube el detalle. Si un archivo de log no se puede escribir, la aplicación sigue funcionando y
avisa en la consola. Durante las pruebas no se escriben archivos.

## Despliegue en un servidor Linux (nginx + gunicorn)

Los archivos están en `deploy/`. gunicorn y nginx corren en Linux; en Windows/WAMP se usa `runserver` solo para
desarrollo.

| Archivo | Para qué |
|---------|----------|
| `deploy/gunicorn.conf.py` | Servidor de la aplicación: socket Unix, workers, tiempos y límites. |
| `deploy/nginx/nuam.conf` | HTTPS, redirección de http a https, archivos estáticos, límite de 6 MB para la carga masiva, freno a intentos de login y bloqueo de archivos ocultos. |
| `deploy/nginx/nuam_proxy.conf` | Cabeceras que nginx envía a gunicorn (protocolo e IP del cliente). |
| `deploy/systemd/nuam.service` | Servicio que arranca gunicorn al iniciar el servidor y lo reinicia si falla. |
| `deploy/verificar_despliegue.sh` | Comprueba el despliegue con peticiones HTTPS reales (27 verificaciones). |

**Pasos** (Ubuntu/Debian, proyecto en `/srv/nuam`, dominio `nuam.ejemplo.cl`):

```bash
# 1. Paquetes y usuario del servicio (sin shell ni contraseña)
sudo apt install python3-venv nginx
sudo useradd -r -s /usr/sbin/nologin -g www-data nuam

# 2. Código, entorno virtual y carpetas
sudo cp -r Proyecto_Nuam /srv/nuam && cd /srv/nuam
sudo python3 -m venv .venv && sudo .venv/bin/pip install -r requirements.txt
sudo mkdir -p /var/log/nuam archivos_cargas
sudo chown -R nuam:www-data /var/log/nuam archivos_cargas
```

3. Crear `/srv/nuam/.env` con valores de producción: una `SECRET_KEY` nueva, `DEBUG=False`,
   `ALLOWED_HOSTS=nuam.ejemplo.cl`, `CONFIAR_X_FORWARDED_FOR=True`, `LOG_DIR=/var/log/nuam`, y la base de datos
   (`DB_USER=nuam_app` con **una contraseña**, más `DB_ADMIN_USER` / `DB_ADMIN_PASSWORD`).

```bash
# 4. Base de datos y estáticos. Se ejecutan COMO el usuario del servicio, no como root:
#    si root crea los archivos de log, el servicio después no puede escribirlos.
sudo -u nuam .venv/bin/python manage.py migrate --database=admin
sudo -u nuam .venv/bin/python manage.py permisos_db
sudo -u nuam .venv/bin/python manage.py collectstatic --noinput
sudo -u nuam .venv/bin/python manage.py cargar_datos      # solo la primera vez, datos de ejemplo
sudo chmod -R o+rX /srv/nuam/staticfiles

# 5. Certificado. Con dominio real: sudo certbot certonly --nginx -d nuam.ejemplo.cl
#    Para pruebas, uno autofirmado:
sudo mkdir -p /etc/ssl/nuam
sudo openssl req -x509 -newkey rsa:2048 -nodes -days 90 -subj "/CN=nuam.ejemplo.cl" \
     -keyout /etc/ssl/nuam/nuam.key -out /etc/ssl/nuam/nuam.crt

# 6. nginx
sudo cp deploy/nginx/nuam_proxy.conf /etc/nginx/snippets/nuam_proxy.conf
sudo cp deploy/nginx/nuam.conf /etc/nginx/sites-available/nuam
sudo ln -s /etc/nginx/sites-available/nuam /etc/nginx/sites-enabled/nuam
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx

# 7. Servicio
sudo cp deploy/systemd/nuam.service /etc/systemd/system/nuam.service
sudo systemctl daemon-reload && sudo systemctl enable --now nuam

# 8. Verificar
HOST=nuam.ejemplo.cl IP=127.0.0.1 bash deploy/verificar_despliegue.sh
```

Si cambias el dominio o la ruta `/srv/nuam`, ajústalos en `deploy/nginx/nuam.conf` y en
`deploy/systemd/nuam.service`. Con certificado real, ejecuta el script con `INSEGURO=0`.

**Operación diaria**

```bash
sudo systemctl status nuam            # estado del servicio
sudo journalctl -u nuam -f            # registros de gunicorn en vivo
sudo tail -f /var/log/nuam/seguridad.log
sudo systemctl reload nuam            # aplicar cambios de código sin cortar conexiones
```

Tras una actualización que traiga migraciones: `migrate --database=admin`, luego `permisos_db`, `collectstatic`
y `systemctl reload nuam`.

**Avisos de `check --deploy`:** Django sugiere activar HSTS para subdominios y la lista de precarga
(`security.W005` y `W021`). Se dejan desactivados a propósito: son decisiones que afectan a todo el dominio.

## Carga masiva por CSV

Menú **Carga masiva**. Ahí se puede descargar una plantilla. Archivos de ejemplo en
`calificaciones/fixtures_csv/`:

- `carga_masiva_prueba_nuam.csv`: filas válidas, incluye el ejemplo del HDU.
- `carga_masiva_errores_nuam.csv`: mezcla filas válidas y con error, para probar el reporte de errores.

**Formato**

- Separador `;`, codificación UTF-8, con encabezado. Máximo 5 MB y 2.000 filas.
- Decimales con coma (`48,50`), sin separador de miles. Fechas `DD-MM-AAAA`.
- Columnas: `tipo_carga;ejercicio;mercado;instrumento;fecha_pago;secuencia;numero_dividendo;valor_historico;descripcion;c8;...;c37`.
- `tipo_carga` es `MONTOS` (el sistema calcula los factores) o `FACTORES` (se usan tal cual). Un archivo puede mezclar ambos.
- `c8` a `c37` son los 30 valores y no pueden ir vacíos: se informa `0` si no aplica.
- La llave única es (corredora, mercado, instrumento, ejercicio, secuencia de evento y origen): si ya existe, se actualiza en vez de duplicarse.

**Flujo**

1. Se sube el archivo y se muestra una vista previa con la validación.
2. Si no hay errores, se confirma y se carga todo.
3. Si hay errores, se informa cada fila y columna con problema. Se puede cargar solo las filas válidas.
4. Cada carga guarda el hash SHA-256 del archivo y queda registrada en la bitácora.

No edites los CSV con Excel: puede cambiar el separador o los decimales y la carga los rechazará.
Usa el Bloc de notas o VS Code.

## Pruebas

El proyecto incluye 178 pruebas automáticas.

```powershell
python manage.py test
```

Las pruebas crean y borran una base temporal `test_...`, algo que `nuam_app` no puede hacer (a propósito).
Para correrlas contra MySQL usa el administrador solo en esa ventana de PowerShell:

```powershell
$env:DB_USER='root'; $env:DB_PASSWORD=''
python manage.py test
Remove-Item Env:DB_USER, Env:DB_PASSWORD
```

Para correrlas sin MySQL, con SQLite en memoria:

```powershell
python manage.py test --settings=nuam.settings_test
```

## Solución de problemas

**`Plugin 'mysql_native_password' is not loaded` (error 1524)**
MySQL 8.4 o superior trae ese método de autenticación desactivado y el usuario `root` de WAMP lo usa.
Abre `my.ini` (menú de WAMP → MySQL → my.ini), agrega bajo `[mysqld]` la línea
`mysql_native_password=ON`, guarda y usa **Reiniciar todos los servicios**.

**`Access denied for user 'nuam_app'`**
El usuario todavía no existe o la clave del `.env` no coincide. Ejecuta `python manage.py permisos_db`
(vuelve a fijar la clave con la de `DB_PASSWORD`).

**`Access denied for user 'root'`**
Revisa `DB_ADMIN_USER` y `DB_ADMIN_PASSWORD` en `.env`. Si cambiaste la clave de `root` en WAMP, debe coincidir.

**`Falta la conexión de administrador`** (al ejecutar `permisos_db`)
Agrega `DB_ADMIN_USER` y `DB_ADMIN_PASSWORD` al `.env`.

**`'cryptography' package is required for sha256_password or caching_sha2_password`**
Falta la librería. Ejecuta `pip install -r requirements.txt`.

**`CREATE command denied` o `Access denied ... to database 'test_...'` al correr las pruebas**
Es lo esperado con `nuam_app`. Corre las pruebas como indica la sección "Pruebas".

**`Unknown database 'nuam_calificaciones'`**
Falta crear la base (paso 3) o `DB_NAME` en `.env` no coincide con el nombre creado.

**`Falta SECRET_KEY en el archivo .env`**
No existe `.env` o `SECRET_KEY` está vacía (paso 4).

**`Can't connect to MySQL server on '127.0.0.1'`**
WAMP no está en verde, o MySQL usa otro puerto. Revisa `DB_PORT`.

**El filtro de fechas de la Bitácora no devuelve resultados**
Ya está resuelto: el filtro compara rangos de fecha y no depende de las tablas de zona horaria de MySQL.

**`502 Bad Gateway` en nginx**
gunicorn no está corriendo o nginx no puede leer su socket. Revisa `sudo systemctl status nuam` y
`sudo journalctl -u nuam -n 50`.

**`AVISO: no se puede escribir /var/log/nuam/...`**
Algún comando de Django se ejecutó como root y creó los archivos de log con ese dueño. Corrige con
`sudo chown -R nuam:www-data /var/log/nuam` y ejecuta los comandos con `sudo -u nuam`.

**`unknown directive "http2"` al probar nginx**
Versión de nginx anterior a la 1.25.1. Usa `deploy/nginx/nuam.conf` tal como viene: ya declara
`listen 443 ssl http2;`, que funciona en versiones viejas y nuevas.

**`429 Too Many Requests` al iniciar sesión**
nginx limita el login a 10 envíos por minuto por IP. Espera un minuto.

**La carga masiva rechaza un CSV que antes funcionaba**
Probablemente se guardó con Excel. Vuelve a descargar la plantilla o usa los archivos de `fixtures_csv/`.

## Estructura

```
nuam/             configuración (settings.py, settings_test.py, urls.py)
cuentas/          login, bloqueo por intentos, permisos por rol, alcance por corredora
calificaciones/   modelos, cálculo de factores, carga masiva, bitácora, plantillas
static/           CSS y JavaScript propios, y Bootstrap local (sin CDN)
deploy/           gunicorn, nginx, systemd y script de verificación del despliegue
templates/        plantilla base y páginas de error
```

