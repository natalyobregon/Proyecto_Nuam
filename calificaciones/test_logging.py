"""Logging tecnico y de seguridad (Paso 9): se registran los eventos y nunca datos sensibles."""
from django.conf import settings
from django.test import TestCase
from django.urls import reverse

from calificaciones.models import Corredora, Usuario
from calificaciones.tests import MONTOS_HDU


class LoggingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.corredora = Corredora.objects.create(nombre='Corredora A', rut='76.111.111-1')
        cls.operador = Usuario.objects.create_user(
            'operador_a', password='Ventana123$', rol=Usuario.ROL_OPERADOR, corredora=cls.corredora)

    def test_la_configuracion_define_los_registros_y_archivos_rotativos(self):
        self.assertIn('nuam.seguridad', settings.LOGGING['loggers'])
        self.assertIn('nuam', settings.LOGGING['loggers'])
        self.assertIn('django', settings.LOGGING['loggers'])
        for logger in settings.LOGGING['loggers'].values():
            self.assertFalse(logger['propagate'])          # sin duplicados en consola

    def test_login_fallido_queda_en_el_log_de_seguridad_sin_datos_sensibles(self):
        with self.assertLogs('nuam.seguridad', level='WARNING') as capturado:
            self.client.post(reverse('cuentas:login'),
                             {'username': 'operador_a', 'password': 'ClaveMala#999'})
        texto = '\n'.join(capturado.output)
        self.assertIn('evento=login_fallido', texto)
        self.assertIn(f'usuario_id={self.operador.pk}', texto)
        self.assertNotIn('ClaveMala#999', texto)           # nunca la contraseña
        self.assertNotIn('operador_a', texto)              # ni el nombre de usuario tecleado

    def test_login_con_usuario_inexistente_no_escribe_lo_tecleado(self):
        with self.assertLogs('nuam.seguridad', level='WARNING') as capturado:
            self.client.post(reverse('cuentas:login'), {'username': 'MiClaveSecreta1', 'password': 'x'})
        texto = '\n'.join(capturado.output)
        self.assertIn('usuario_id=None', texto)
        self.assertNotIn('MiClaveSecreta1', texto)

    def test_login_correcto_se_registra_como_info(self):
        with self.assertLogs('nuam.seguridad', level='INFO') as capturado:
            self.client.post(reverse('cuentas:login'), {'username': 'operador_a', 'password': 'Ventana123$'})
        self.assertIn('evento=login ', '\n'.join(capturado.output))
        self.assertNotIn('Ventana123$', '\n'.join(capturado.output))

    def test_acceso_denegado_se_registra_con_usuario_y_ruta(self):
        self.client.force_login(self.operador)
        with self.assertLogs('nuam.seguridad', level='WARNING') as capturado:
            r = self.client.get(reverse('bitacora'))           # el operador no puede ver la bitácora
        self.assertEqual(r.status_code, 403)
        texto = '\n'.join(capturado.output)
        self.assertIn('evento=acceso_denegado', texto)
        self.assertIn(f'usuario_id={self.operador.pk}', texto)
        self.assertIn(reverse('bitacora'), texto)

    def test_acceso_denegado_sin_sesion_registra_usuario_vacio(self):
        with self.assertLogs('nuam.seguridad', level='WARNING') as capturado:
            from cuentas.views import acceso_denegado
            from django.test import RequestFactory
            from django.contrib.auth.models import AnonymousUser
            peticion = RequestFactory().get('/calificaciones/bitacora/')
            peticion.user = AnonymousUser()
            acceso_denegado(peticion)
        self.assertIn('usuario_id=None', '\n'.join(capturado.output))

    def test_crear_una_calificacion_queda_en_el_log_sin_los_montos(self):
        self.client.force_login(self.operador)
        datos = {'mercado': 'ACN', 'instrumento': 'COPEC', 'secuencia_evento': '10001', 'dividendo': '0',
                 'tipo_sociedad': 'A', 'fecha_pago': '2025-05-15', 'valor_historico': '0',
                 'ejercicio': '2025', 'accion': 'guardar',
                 **{f'monto_{c}': str(MONTOS_HDU.get(c, 0)) for c in range(8, 38)}}
        with self.assertLogs('nuam.calificaciones', level='INFO') as capturado:
            self.client.post(reverse('ingresar'), datos)
        texto = '\n'.join(capturado.output)
        self.assertIn('accion=crear', texto)
        self.assertIn(f'corredora_id={self.corredora.pk}', texto)
        self.assertNotIn('192770580', texto)               # los montos no van al log