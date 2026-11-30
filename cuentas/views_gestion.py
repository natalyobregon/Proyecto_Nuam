"""Gestión de usuarios y corredoras para el administrador de Nuam (permiso ADMINISTRAR_USUARIOS).

Pantallas propias de la aplicación (no el panel de Django). Reglas de seguridad:
- Se verifican en el servidor; ocultar el botón no basta.
- No existe eliminar: las cuentas y corredoras se desactivan, para que la bitácora conserve a su autor.
- Las cuentas superusuario no se ven ni se tocan desde aquí.
- Cada cambio queda en la bitácora con el antes y el después. Las contraseñas NUNCA se registran.
"""
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import urlencode
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from calificaciones.models import Corredora, Usuario

from .forms_gestion import ClaveForm, CorredoraForm, UsuarioForm
from .permisos import ADMINISTRAR_USUARIOS, permiso_requerido
from .servicios import auditar

POR_PAGINA = 25
ESTADOS_USUARIO = [('activo', 'Activo'), ('bloqueado', 'Bloqueado'), ('inactivo', 'Inactivo')]
ESTADOS_CORREDORA = [('activa', 'Activa'), ('inactiva', 'Inactiva')]


def _si_no(valor):
    return 'Sí' if valor else 'No'


def _foto_usuario(u):
    return {'correo': u.email or u.username, 'nombre': u.first_name, 'apellido': u.last_name,
            'rol': u.get_rol_display(), 'corredora': u.corredora.nombre if u.corredora_id else '',
            'activo': _si_no(u.is_active)}


def _foto_corredora(c):
    return {'nombre': c.nombre, 'rut': c.rut, 'activa': _si_no(c.activa)}


def _cambios(antes, despues):
    return {k: {'antes': antes[k], 'despues': despues[k]} for k in despues if antes.get(k) != despues[k]}


def _usuarios_gestionables():
    """Todo salvo las cuentas superusuario (técnicas)."""
    return Usuario.objects.filter(is_superuser=False).select_related('corredora')


def _pagina(request, consulta):
    return Paginator(consulta, POR_PAGINA).get_page(request.GET.get('page'))


def _bloqueado(usuario, ahora):
    return bool(usuario.bloqueado_hasta and usuario.bloqueado_hasta > ahora)


def _detalle_usuario(u, **extra):
    return {'entidad': 'usuario', 'objetivo': u.email or u.username, 'objetivo_id': u.pk,
            'corredora_id': u.corredora_id, 'corredora': u.corredora.nombre if u.corredora_id else '', **extra}


def _detalle_corredora(c, **extra):
    return {'entidad': 'corredora', 'objetivo': c.nombre, 'objetivo_id': c.pk,
            'corredora_id': c.pk, 'corredora': c.nombre, **extra}


# ------------------------------------------------------------------------------------------------ usuarios
@never_cache
@permiso_requerido(ADMINISTRAR_USUARIOS)
def usuario_lista(request):
    f = {k: (request.GET.get(k) or '').strip()[:60] for k in ('q', 'rol', 'corredora', 'estado')}
    ahora = timezone.now()
    consulta = _usuarios_gestionables().order_by('email', 'username')
    if f['q']:
        consulta = consulta.filter(Q(email__icontains=f['q']) | Q(first_name__icontains=f['q'])
                                   | Q(last_name__icontains=f['q']) | Q(username__icontains=f['q']))
    if f['rol'] in dict(Usuario.ROLES):
        consulta = consulta.filter(rol=f['rol'])
    else:
        f['rol'] = ''
    if f['corredora'].isdigit():
        consulta = consulta.filter(corredora_id=int(f['corredora']))
    else:
        f['corredora'] = ''
    if f['estado'] == 'inactivo':
        consulta = consulta.filter(is_active=False)
    elif f['estado'] == 'bloqueado':
        consulta = consulta.filter(is_active=True, bloqueado_hasta__gt=ahora)
    elif f['estado'] == 'activo':
        consulta = consulta.filter(is_active=True).exclude(bloqueado_hasta__gt=ahora)
    else:
        f['estado'] = ''

    pagina = _pagina(request, consulta)
    filas = [{'u': u, 'bloqueado': _bloqueado(u, ahora)} for u in pagina.object_list]
    activos = {k: v for k, v in f.items() if v}
    return render(request, 'cuentas/gestion/usuarios.html', {
        'filas': filas, 'pagina': pagina, 'total': pagina.paginator.count, 'f': f,
        'hay_filtros': bool(activos), 'querystring': urlencode(activos),
        'roles': Usuario.ROLES, 'estados': ESTADOS_USUARIO,
        'corredoras': Corredora.objects.filter(es_bolsa=False).order_by('nombre')})


@never_cache
@permiso_requerido(ADMINISTRAR_USUARIOS)
def usuario_nuevo(request):
    form = UsuarioForm(request.POST or None, editor=request.user)
    if request.method == 'POST' and form.is_valid():
        u = form.save()
        auditar(request, 'crear', request.user, **_detalle_usuario(u, despues=_foto_usuario(u)))
        messages.success(request, f'Usuario «{u.email}» creado. Entréguele la contraseña temporal por un canal seguro.')
        return redirect('cuentas:usuario_lista')
    return render(request, 'cuentas/gestion/usuario_form.html', {'form': form, 'modo': 'nuevo'})


@never_cache
@permiso_requerido(ADMINISTRAR_USUARIOS)
def usuario_editar(request, pk):
    u = get_object_or_404(_usuarios_gestionables(), pk=pk)
    antes = _foto_usuario(u)                 # foto ANTES de enlazar el formulario (que modifica la instancia)
    form = UsuarioForm(request.POST or None, instance=u, editor=request.user)
    if request.method == 'POST' and form.is_valid():
        u = form.save()
        cambios = _cambios(antes, _foto_usuario(u))
        if cambios:
            auditar(request, 'modificar', request.user, **_detalle_usuario(u, cambios=cambios))
            messages.success(request, f'Usuario «{u.email or u.username}» actualizado.')
        else:
            messages.info(request, 'No hubo cambios que guardar.')
        return redirect('cuentas:usuario_lista')
    return render(request, 'cuentas/gestion/usuario_form.html', {
        'form': form, 'modo': 'editar', 'objetivo': u, 'bloqueado': _bloqueado(u, timezone.now())})


@never_cache
@permiso_requerido(ADMINISTRAR_USUARIOS)
def usuario_clave(request, pk):
    u = get_object_or_404(_usuarios_gestionables(), pk=pk)
    form = ClaveForm(u, request.POST or None)
    if request.method == 'POST' and form.is_valid():
        u.set_password(form.cleaned_data['password1'])
        u.intentos_fallidos = 0
        u.bloqueado_hasta = None
        u.save(update_fields=['password', 'intentos_fallidos', 'bloqueado_hasta'])
        if u.pk == request.user.pk:
            update_session_auth_hash(request, u)    # no cerrar la sesión de quien cambia su propia clave
        auditar(request, 'modificar', request.user, **_detalle_usuario(u, evento='usuario_clave_restablecida'))
        messages.success(request, f'Contraseña de «{u.email or u.username}» restablecida. Sus sesiones abiertas se cerraron.')
        return redirect('cuentas:usuario_lista')
    return render(request, 'cuentas/gestion/usuario_clave.html', {'form': form, 'objetivo': u})


@require_POST
@permiso_requerido(ADMINISTRAR_USUARIOS)
def usuario_desbloquear(request, pk):
    u = get_object_or_404(_usuarios_gestionables(), pk=pk)
    Usuario.objects.filter(pk=u.pk).update(bloqueado_hasta=None, intentos_fallidos=0)
    auditar(request, 'modificar', request.user, **_detalle_usuario(u, evento='usuario_desbloqueado'))
    messages.success(request, f'Cuenta «{u.email or u.username}» desbloqueada.')
    return redirect('cuentas:usuario_lista')


# ---------------------------------------------------------------------------------------------- corredoras
@never_cache
@permiso_requerido(ADMINISTRAR_USUARIOS)
def corredora_lista(request):
    f = {k: (request.GET.get(k) or '').strip()[:60] for k in ('q', 'estado')}
    consulta = Corredora.objects.annotate(
        n_usuarios=Count('usuarios', filter=Q(usuarios__is_superuser=False))).order_by('-es_bolsa', 'nombre')
    if f['q']:
        consulta = consulta.filter(Q(nombre__icontains=f['q']) | Q(rut__icontains=f['q']))
    if f['estado'] == 'activa':
        consulta = consulta.filter(activa=True)
    elif f['estado'] == 'inactiva':
        consulta = consulta.filter(activa=False)
    else:
        f['estado'] = ''
    pagina = _pagina(request, consulta)
    activos = {k: v for k, v in f.items() if v}
    return render(request, 'cuentas/gestion/corredoras.html', {
        'pagina': pagina, 'filas': pagina.object_list, 'total': pagina.paginator.count, 'f': f,
        'hay_filtros': bool(activos), 'querystring': urlencode(activos), 'estados': ESTADOS_CORREDORA})


@never_cache
@permiso_requerido(ADMINISTRAR_USUARIOS)
def corredora_nueva(request):
    form = CorredoraForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        c = form.save()
        auditar(request, 'crear', request.user, **_detalle_corredora(c, despues=_foto_corredora(c)))
        messages.success(request, f'Corredora «{c.nombre}» creada.')
        return redirect('cuentas:corredora_lista')
    return render(request, 'cuentas/gestion/corredora_form.html', {'form': form, 'modo': 'nueva'})


@never_cache
@permiso_requerido(ADMINISTRAR_USUARIOS)
def corredora_editar(request, pk):
    c = get_object_or_404(Corredora, pk=pk)
    if c.es_bolsa:
        messages.error(request, 'La corredora «Bolsa» es la fuente oficial de calificaciones y no se edita aquí.')
        return redirect('cuentas:corredora_lista')
    antes = _foto_corredora(c)
    form = CorredoraForm(request.POST or None, instance=c)
    if request.method == 'POST' and form.is_valid():
        c = form.save()
        cambios = _cambios(antes, _foto_corredora(c))
        if cambios:
            auditar(request, 'modificar', request.user, **_detalle_corredora(c, cambios=cambios))
            aviso = ' Mientras esté inactiva, nadie de esta corredora podrá iniciar sesión.' if not c.activa else ''
            messages.success(request, f'Corredora «{c.nombre}» actualizada.{aviso}')
        else:
            messages.info(request, 'No hubo cambios que guardar.')
        return redirect('cuentas:corredora_lista')
    return render(request, 'cuentas/gestion/corredora_form.html', {'form': form, 'modo': 'editar', 'objetivo': c})