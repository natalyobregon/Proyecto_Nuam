"""Logica de autenticacion: bloqueo por intentos fallidos y registro en la bitacora."""
import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login
from django.db.models import F
from django.utils import timezone

from calificaciones.models import RegistroAuditoria

MENSAJE_CREDENCIALES = 'Usuario o contraseña incorrectos.'

log_seguridad = logging.getLogger('nuam.seguridad')
log_calificaciones = logging.getLogger('nuam.calificaciones')


def mensaje_bloqueo():
    return (f'Demasiados intentos fallidos. Espere {settings.LOGIN_BLOQUEO_MINUTOS} minutos '
            'e intente nuevamente.')


def ip_cliente(request):
    """IP de origen. X-Forwarded-For solo se usa si hay un proxy de confianza (Nginx)."""
    if settings.CONFIAR_X_FORWARDED_FOR:
        reenviada = request.META.get('HTTP_X_FORWARDED_FOR', '')
        if reenviada:
            return reenviada.split(',')[-1].strip() or None   # el ultimo salto lo agrega Nginx
    return request.META.get('REMOTE_ADDR') or None


def auditar(request, accion, usuario=None, **detalle):
    ip = ip_cliente(request)
    RegistroAuditoria.objects.create(usuario=usuario, accion=accion, ip=ip, detalle=detalle or None)
    # Copia tecnica en seguridad.log. Nunca se escribe el usuario tecleado (puede traer una clave por error).
    nivel = logging.WARNING if accion == 'login_fallido' else logging.INFO
    log_seguridad.log(nivel, 'evento=%s usuario_id=%s ip=%s motivo=%s', accion,
                       usuario.pk if usuario else None, ip, detalle.get('motivo', '-'))


def auditar_acceso_denegado(request, recurso, pk):
    """Deja en la bitácora el intento de abrir un registro ajeno (o inexistente) por URL."""
    usuario = request.user if request.user.is_authenticated else None
    auditar(request, 'otro', usuario, evento='acceso_denegado', motivo='registro_ajeno_o_inexistente',
            recurso=recurso, id_solicitado=pk, ruta=request.path[:200])


CAMPOS_AUDITADOS = ['mercado', 'instrumento', 'ejercicio', 'secuencia_evento', 'numero_dividendo',
                    'dividendo', 'tipo_sociedad', 'isfut', 'fecha_pago', 'valor_historico', 'descripcion']


def _texto(valor):
    if valor is None:
        return None
    if hasattr(valor, 'isoformat'):
        return valor.isoformat()
    if isinstance(valor, bool):
        return valor
    if hasattr(valor, 'quantize'):          # Decimal sin notación científica
        return format(valor, 'f')
    return valor


def instantanea(calificacion, montos=None, factores=None):
    """Foto de una calificación para la bitácora (campos básicos y, si se pasan, montos/factores).

    montos / factores: dict {columna: Decimal}. Solo se guardan los distintos de 0 para no inflar el JSON.
    """
    foto = {campo: _texto(getattr(calificacion, campo)) for campo in CAMPOS_AUDITADOS}
    for prefijo, valores in (('monto', montos), ('factor', factores)):
        for col, valor in sorted((valores or {}).items()):
            foto[f'{prefijo}_{col}'] = _texto(valor)
    return foto


def registrar(request, accion, usuario, calificacion, antes=None, despues=None, **extra):
    """Bitácora de calificaciones: quién, cuándo, desde dónde, de qué corredora y qué cambió.

    - crear:     guarda `despues`.
    - modificar: guarda `antes`/`despues` y `cambios` (solo lo que cambió).
    - eliminar:  guarda `antes`.
    """
    detalle = {
        'corredora_id': calificacion.corredora_id,
        'corredora': calificacion.corredora.nombre,
        'instrumento': calificacion.instrumento,
        'ejercicio': calificacion.ejercicio,
        **extra,
    }
    if antes is not None and despues is not None:
        detalle['cambios'] = {
            clave: {'antes': antes.get(clave), 'despues': despues.get(clave)}
            for clave in sorted(set(antes) | set(despues))
            if antes.get(clave) != despues.get(clave)
        }
    elif antes is not None:
        detalle['antes'] = antes
    elif despues is not None:
        detalle['despues'] = despues
    ip = ip_cliente(request)
    RegistroAuditoria.objects.create(
        usuario=usuario, accion=accion, id_calificacion=calificacion.id_calificacion,
        ip=ip, detalle=detalle)
    log_calificaciones.info('accion=%s calificacion=%s corredora_id=%s usuario_id=%s ip=%s', accion,
                            calificacion.id_calificacion, calificacion.corredora_id,
                            usuario.pk if usuario else None, ip)


def _registrar_fallo(usuario):
    """Suma un intento fallido de forma atomica y bloquea al llegar al maximo."""
    Usuario = get_user_model()
    Usuario.objects.filter(pk=usuario.pk).update(intentos_fallidos=F('intentos_fallidos') + 1)
    usuario.refresh_from_db(fields=['intentos_fallidos'])
    if usuario.intentos_fallidos >= settings.LOGIN_MAX_INTENTOS:
        hasta = timezone.now() + timedelta(minutes=settings.LOGIN_BLOQUEO_MINUTOS)
        Usuario.objects.filter(pk=usuario.pk).update(bloqueado_hasta=hasta, intentos_fallidos=0)
        return True
    return False


def _buscar_cuenta(identificador):
    """Cuenta por correo (sin distinguir mayúsculas) o, si no, por nombre de usuario interno.

    El correo debe identificar a una sola cuenta; si hubiera dos iguales no se adivina cuál es.
    """
    Usuario = get_user_model()
    consulta = Usuario.objects.select_related('corredora')
    if '@' in identificador:
        coincidencias = list(consulta.filter(email__iexact=identificador)[:2])
        if len(coincidencias) == 1:
            return coincidencias[0]
        if len(coincidencias) > 1:
            return None
    return consulta.filter(username=identificador).first()


def iniciar_sesion(request, username, password):
    """Intenta autenticar. Devuelve (usuario | None, mensaje_de_error | None).

    - Se entra con el correo (o con el nombre de usuario interno de las cuentas antiguas).
    - Mismo mensaje para usuario inexistente y contrasena incorrecta (no revela cuentas).
    - Cuenta bloqueada: no se evalua la contrasena hasta que pase el plazo.
    - Corredora desactivada: no puede entrar nadie de esa corredora.
    - Todo intento (exitoso o no) queda en la bitacora con IP.
    """
    Usuario = get_user_model()
    username = (username or '').strip()
    candidato = _buscar_cuenta(username)
    ahora = timezone.now()

    if candidato and candidato.bloqueado_hasta and candidato.bloqueado_hasta > ahora:
        auditar(request, 'login_fallido', candidato, motivo='cuenta_bloqueada')
        return None, mensaje_bloqueo()

    # authenticate usa el nombre de usuario interno de la cuenta encontrada (quien teclea el correo no lo conoce).
    usuario = authenticate(request, username=candidato.username if candidato else username,
                           password=password)  # rechaza is_active=False

    if usuario and usuario.corredora_id and not usuario.corredora.activa:
        auditar(request, 'login_fallido', usuario, motivo='corredora_inactiva')
        return None, MENSAJE_CREDENCIALES

    if usuario is None:
        bloqueado_ahora = False
        if candidato:
            bloqueado_ahora = _registrar_fallo(candidato)
        auditar(request, 'login_fallido', candidato,
                usuario_intentado=username[:150], motivo='credenciales' if not bloqueado_ahora else 'bloqueo_aplicado')
        return None, (mensaje_bloqueo() if bloqueado_ahora else MENSAJE_CREDENCIALES)

    Usuario.objects.filter(pk=usuario.pk).update(intentos_fallidos=0, bloqueado_hasta=None)
    login(request, usuario)          # rota la clave de sesion (evita fijacion de sesion)
    auditar(request, 'login', usuario)
    return usuario, None