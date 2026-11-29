"""Configuracion de gunicorn para Nuam (servidor Linux detras de nginx).

    gunicorn nuam.wsgi:application -c deploy/gunicorn.conf.py

gunicorn no funciona en Windows: en WAMP se usa `python manage.py runserver` solo para desarrollo.
Todo se puede cambiar con variables de entorno, sin tocar este archivo.
"""
import multiprocessing
import os

# nginx le habla a gunicorn por un socket Unix (no queda ningun puerto abierto hacia afuera).
bind = os.getenv('GUNICORN_BIND', 'unix:/run/nuam/gunicorn.sock')
umask = 0o007                      # el socket solo lo leen el usuario del servicio y el grupo de nginx

workers = int(os.getenv('GUNICORN_WORKERS', min(multiprocessing.cpu_count() * 2 + 1, 5)))
threads = 1
timeout = 60                       # la carga masiva (hasta 2.000 filas) debe terminar antes de este plazo
graceful_timeout = 30
keepalive = 5
max_requests = 1000                # reinicia cada worker de forma escalonada para evitar fugas de memoria
max_requests_jitter = 100

# Solo se confia en las cabeceras X-Forwarded-* si vienen del nginx local.
forwarded_allow_ips = os.getenv('GUNICORN_FORWARDED_ALLOW_IPS', '127.0.0.1')
secure_scheme_headers = {'X-FORWARDED-PROTO': 'https'}

# Limites contra peticiones malformadas
limit_request_line = 4094
limit_request_fields = 100
limit_request_field_size = 8190

# Registros: por defecto a la salida estandar (systemd los guarda: journalctl -u nuam).
# Para archivos, definir GUNICORN_LOG_DIR (p. ej. /var/log/nuam).
_log_dir = os.getenv('GUNICORN_LOG_DIR')
accesslog = os.path.join(_log_dir, 'gunicorn-acceso.log') if _log_dir else '-'
errorlog = os.path.join(_log_dir, 'gunicorn-error.log') if _log_dir else '-'
loglevel = os.getenv('GUNICORN_LOG_NIVEL', 'info')
# Sin la cabecera Referer ni la query string en el registro de acceso (pueden traer datos del usuario).
access_log_format = '%(h)s "%(r)s" %(s)s %(b)s %(L)ss'

# gunicorn 26+ abre por defecto un socket de control en la carpeta personal del usuario; no se usa y el
# servicio no tiene carpeta personal escribible (ProtectHome), asi que se desactiva.
control_socket_disable = True

proc_name = 'nuam'