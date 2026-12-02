"""Prueba de rendimiento R01: cuánto demora el sistema con el volumen máximo permitido (2.000 filas).

CÓMO CORRERLA (usa una base de pruebas temporal «test_...»: NO toca tus datos reales):
    python manage.py test calificaciones.test_rendimiento
(con la base MySQL del proyecto, sin --settings=nuam.settings_test). Imprime una tabla con los tiempos.

CRITERIOS:
    - R01 (plan de pruebas EV2, RNF05): cargar un CSV y medir el tiempo hasta mostrar la previsualización;
      resultado esperado: menos de 10 s para 1.000 filas. Aquí se mide con 2.000 filas (el doble).
    - Carga completa (con grabado) y recarga: sin umbral en el plan; límite de referencia = 60 s (tiempo máximo de gunicorn).
    - Pantallas (grilla, bitácora): criterio propio del equipo, menos de 2 s (mediana de 5 medidas).
"""
import shutil
import statistics
import tempfile
import time

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from calificaciones import cargas
from calificaciones.calculos import calcular_factores_desde_montos
from calificaciones.models import Calificacion, CargaMasiva, Corredora, RegistroAuditoria, Usuario
from calificaciones.tests import MONTOS_HDU, csv_bytes, fila_csv

N_FILAS = cargas.MAX_FILAS            # 2.000: el máximo que admite el sistema
LIMITE_R01_S = 10                     # Plan de pruebas EV2: previsualización en menos de 10 s
LIMITE_CARGA_S = 60                   # referencia (coincide con el tiempo máximo de gunicorn)
LIMITE_PANTALLA_S = 2                 # criterio propio del equipo
REPETICIONES = 5

_TMP = tempfile.mkdtemp(prefix='cargas_rend_')


def medir(funcion):
    inicio = time.perf_counter()
    resultado = funcion()
    return time.perf_counter() - inicio, resultado


@override_settings(CARGAS_ROOT=_TMP)
class RendimientoR01Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.corr = Corredora.objects.create(nombre='Corredora Rendimiento', rut='76.999.999-9')
        cls.op = Usuario.objects.create_user('op_rend', password='x', rol=Usuario.ROL_OPERADOR, corredora=cls.corr)
        cls.admin = Usuario.objects.create_user('adm_rend', password='x', rol=Usuario.ROL_ADMIN, is_staff=True)

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(_TMP, ignore_errors=True)

    def archivo(self, historico='100'):
        filas = [fila_csv(instrumento=f'INS-{i:04d}', secuencia=10001 + i, ndiv=1 + i % 3, historico=historico)
                 for i in range(N_FILAS)]
        return csv_bytes(*filas)

    def subir_y_confirmar(self, cliente, contenido):
        t_subir, _ = medir(lambda: cliente.post(reverse('carga_masiva'), {
            'archivo': SimpleUploadedFile('rendimiento.csv', contenido, content_type='text/csv')}))
        carga = CargaMasiva.objects.latest('id_carga')
        t_confirmar, _ = medir(lambda: cliente.post(reverse('carga_confirmar', args=[carga.pk])))
        carga.refresh_from_db()
        return t_subir, t_confirmar, carga

    def mediana_pantalla(self, cliente, url, parametros=None):
        tiempos = []
        for _ in range(REPETICIONES):
            t, r = medir(lambda: cliente.get(url, parametros or {}))
            self.assertEqual(r.status_code, 200)
            tiempos.append(t)
        return statistics.median(tiempos)

    def test_r01_medicion_completa(self):
        tabla = []        # (medida, segundos, límite o None)

        def anotar(nombre, segundos, limite=None):
            tabla.append((nombre, segundos, limite))
            if limite is not None:
                self.assertLess(segundos, limite, f'{nombre}: {segundos:.2f} s supera el límite de {limite} s')

        # 1) Cálculo de factores de una calificación (30 columnas)
        t, _ = medir(lambda: [calcular_factores_desde_montos(MONTOS_HDU) for _ in range(1000)])
        anotar('Cálculo de factores de 1 calificación (promedio de 1.000)', t / 1000)

        # 2) Validar 2.000 filas sin escribir nada
        contenido = self.archivo()
        t, resultado = medir(lambda: cargas.validar_archivo(contenido))
        self.assertEqual((len(resultado['filas']), resultado['errores']), (N_FILAS, []))
        anotar(f'Validar archivo de {N_FILAS} filas (sin grabar)', t)

        # 3) Carga masiva completa: subir (validar + vista previa) y confirmar (grabar)
        cliente = self.client_class()
        cliente.force_login(self.op)
        t_subir, t_confirmar, carga = self.subir_y_confirmar(cliente, contenido)
        self.assertEqual(carga.estado, 'completada')
        self.assertEqual(Calificacion.objects.count(), N_FILAS)
        anotar(f'R01 - Previsualización de {N_FILAS} filas (subir y validar)', t_subir, LIMITE_R01_S)
        anotar(f'Carga masiva de {N_FILAS} filas: confirmar y grabar', t_confirmar)
        anotar(f'Carga masiva de {N_FILAS} filas: total con grabado', t_subir + t_confirmar, LIMITE_CARGA_S)

        # 4) Volver a cargar el mismo archivo (2.000 actualizaciones)
        t_subir, t_confirmar, carga = self.subir_y_confirmar(cliente, self.archivo(historico='200'))
        self.assertEqual(carga.detalle_errores, {'creadas': 0, 'actualizadas': N_FILAS})
        self.assertEqual(Calificacion.objects.count(), N_FILAS)
        anotar(f'Recarga de {N_FILAS} filas (actualizaciones): TOTAL', t_subir + t_confirmar, LIMITE_CARGA_S)

        # 5) Grilla con 2.000 calificaciones (25 por página)
        grilla = reverse('grilla')
        ultima = -(-N_FILAS // 25)
        anotar('Grilla: página 1', self.mediana_pantalla(cliente, grilla), LIMITE_PANTALLA_S)
        anotar(f'Grilla: última página ({ultima})', self.mediana_pantalla(cliente, grilla, {'page': ultima}),
               LIMITE_PANTALLA_S)
        anotar('Grilla: filtro por instrumento', self.mediana_pantalla(cliente, grilla, {'instrumento': 'INS-19'}),
               LIMITE_PANTALLA_S)
        anotar('Grilla: filtro por mercado y período',
               self.mediana_pantalla(cliente, grilla, {'mercado': 'ACN', 'periodo': '2025'}), LIMITE_PANTALLA_S)

        # 6) Bitácora con el historial de las dos cargas
        admin = self.client_class()
        admin.force_login(self.admin)
        n_registros = RegistroAuditoria.objects.count()
        bitacora = reverse('bitacora')
        anotar(f'Bitácora ({n_registros} registros): página 1', self.mediana_pantalla(admin, bitacora),
               LIMITE_PANTALLA_S)
        anotar('Bitácora: filtro por acción «carga»', self.mediana_pantalla(admin, bitacora, {'accion': 'carga'}),
               LIMITE_PANTALLA_S)
        anotar('Bitácora: filtro por corredora', self.mediana_pantalla(admin, bitacora, {'corredora': self.corr.pk}),
               LIMITE_PANTALLA_S)

        self.imprimir(tabla, n_registros)

    def imprimir(self, tabla, n_registros):
        from django.db import connection
        ancho = max(len(n) for n, _, _ in tabla)
        print('\n' + '=' * (ancho + 40))
        print(f'RENDIMIENTO R01  |  base: {connection.vendor} {connection.settings_dict["NAME"]}  |  '
              f'{N_FILAS} calificaciones, {n_registros} registros de bitácora')
        print('=' * (ancho + 40))
        for nombre, segundos, limite in tabla:
            estado = '' if limite is None else ('  OK  (límite %s s)' % limite)
            print(f'{nombre:<{ancho}}  {segundos:>9.4f} s{estado}')
        print('=' * (ancho + 40) + '\n')