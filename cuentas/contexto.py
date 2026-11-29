"""Datos de navegacion para la barra superior: que enlaces ve cada rol y cual seccion esta activa."""
from .permisos import ADMINISTRAR_USUARIOS, BITACORA, CARGA_MASIVA, CONSULTAR, tiene_permiso

SECCIONES = {
    'grilla': 'calificaciones', 'detalle': 'calificaciones', 'ingresar': 'calificaciones',
    'editar': 'calificaciones', 'eliminar': 'calificaciones',
    'carga_masiva': 'carga', 'carga_plantilla': 'carga', 'carga_detalle': 'carga', 'carga_confirmar': 'carga',
    'bitacora': 'bitacora', 'bitacora_detalle': 'bitacora',
}


def navegacion(request):
    usuario = getattr(request, 'user', None)
    if usuario is None or not usuario.is_authenticated:
        return {}
    coincidencia = getattr(request, 'resolver_match', None)
    return {
        'nav_calificaciones': tiene_permiso(usuario, CONSULTAR),
        'nav_carga_masiva': tiene_permiso(usuario, CARGA_MASIVA),
        'nav_bitacora': tiene_permiso(usuario, BITACORA),
        'nav_admin': tiene_permiso(usuario, ADMINISTRAR_USUARIOS),
        'nav_activa': SECCIONES.get(coincidencia.url_name) if coincidencia else None,
    }