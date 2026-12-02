"""El número de dividendo forma parte de la llave única: cada dividendo es una calificación distinta.

Llave: (corredora, mercado, instrumento, ejercicio, secuencia, número de dividendo, origen). Vacío = 0.
"""
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from calificaciones import cargas
from calificaciones.models import (CargaMasiva, Calificacion, Corredora, FactorCalificacion, MontoCalificacion,
                                   Usuario)
from calificaciones.tests import MONTOS_HDU, csv_bytes, fila_csv
from cuentas.alcance import calificaciones_visibles

_TMP = tempfile.mkdtemp(prefix='cargas_div_')


@override_settings(CARGAS_ROOT=_TMP)
class LlaveConNumeroDeDividendoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.bolsa = Corredora.objects.create(nombre='Bolsa', rut='99.999.999-9', es_bolsa=True)
        cls.corr = Corredora.objects.create(nombre='A', rut='76.111.111-1')
        cls.op = Usuario.objects.create_user('op', password='x', rol=Usuario.ROL_OPERADOR, corredora=cls.corr)

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(_TMP, ignore_errors=True)

    def setUp(self):
        self.client.force_login(self.op)

    # ---- ayudantes
    def cargar(self, *filas):
        contenido = csv_bytes(*filas)
        self.client.post(reverse('carga_masiva'), {
            'archivo': SimpleUploadedFile('c.csv', contenido, content_type='text/csv')})
        carga = CargaMasiva.objects.latest('id_carga')
        self.client.post(reverse('carga_confirmar', args=[carga.pk]))
        carga.refresh_from_db()
        return carga

    def ingresar(self, **extra):
        datos = {'mercado': 'ACN', 'instrumento': 'COPEC', 'secuencia_evento': '10001', 'dividendo': '0',
                 'tipo_sociedad': 'A', 'fecha_pago': '2025-05-15', 'valor_historico': '0', 'ejercicio': '2025',
                 'descripcion': '', 'accion': 'guardar',
                 **{f'monto_{c}': str(MONTOS_HDU.get(c, 0)) for c in range(8, 38)}}
        datos.update(extra)
        return self.client.post(reverse('ingresar'), datos)

    def crear(self, ndiv, corredora=None, origen='local_corredora', **extra):
        cal = Calificacion.objects.create(
            corredora=corredora or self.corr, ejercicio=2025, mercado='ACN', instrumento='COPEC',
            secuencia_evento=10001, numero_dividendo=ndiv, origen=origen, tipo_sociedad='A', **extra)
        for col in range(8, 38):
            MontoCalificacion.objects.create(calificacion=cal, numero_columna=col, valor=0)
            FactorCalificacion.objects.create(calificacion=cal, numero_columna=col, valor=0)
        return cal

    # ---- carga masiva
    def test_dos_dividendos_del_mismo_instrumento_son_dos_calificaciones(self):
        carga = self.cargar(fila_csv(ndiv=1), fila_csv(ndiv=2))
        self.assertEqual(carga.detalle_errores, {'creadas': 2, 'actualizadas': 0})
        self.assertEqual(sorted(Calificacion.objects.values_list('numero_dividendo', flat=True)), [1, 2])

    def test_mismo_dividendo_en_el_mismo_archivo_se_marca_repetido(self):
        r = cargas.validar_archivo(csv_bytes(fila_csv(ndiv=5), fila_csv(ndiv=5)))
        self.assertEqual(len(r['filas']), 1)
        self.assertEqual(r['errores'][0]['columna'], '(llave)')
        self.assertIn('número de dividendo', r['errores'][0]['error'])

    def test_distinto_dividendo_en_el_mismo_archivo_no_es_repetido(self):
        r = cargas.validar_archivo(csv_bytes(fila_csv(ndiv=5), fila_csv(ndiv=6)))
        self.assertEqual((len(r['filas']), r['errores']), (2, []))

    def test_recargar_un_dividendo_solo_actualiza_ese_dividendo(self):
        self.cargar(fila_csv(ndiv=1, historico='10'), fila_csv(ndiv=2, historico='20'))
        carga = self.cargar(fila_csv(ndiv=1, historico='99'))
        self.assertEqual(carga.detalle_errores, {'creadas': 0, 'actualizadas': 1})
        self.assertEqual(Calificacion.objects.count(), 2)
        self.assertEqual(Calificacion.objects.get(numero_dividendo=1).valor_historico, 99)
        self.assertEqual(Calificacion.objects.get(numero_dividendo=2).valor_historico, 20)

    def test_la_vista_previa_distingue_crear_y_actualizar_por_dividendo(self):
        self.cargar(fila_csv(ndiv=1))
        filas = cargas.marcar_operaciones(
            cargas.validar_archivo(csv_bytes(fila_csv(ndiv=1), fila_csv(ndiv=2)))['filas'], self.corr)
        self.assertEqual([f['operacion'] for f in filas], ['actualizar', 'crear'])

    def test_dividendo_vacio_equivale_a_cero(self):
        self.cargar(fila_csv(ndiv=''))
        self.assertEqual(Calificacion.objects.get().numero_dividendo, 0)
        carga = self.cargar(fila_csv(ndiv=0))
        self.assertEqual(carga.detalle_errores, {'creadas': 0, 'actualizadas': 1})
        self.assertEqual(Calificacion.objects.count(), 1)

    # ---- ingreso manual
    def test_ingreso_manual_acepta_dos_dividendos_y_rechaza_el_repetido(self):
        self.assertRedirects(self.ingresar(numero_dividendo='1'), reverse('grilla'))
        self.assertRedirects(self.ingresar(numero_dividendo='2'), reverse('grilla'))
        r = self.ingresar(numero_dividendo='2')
        self.assertContains(r, 'número de dividendo')
        self.assertEqual(Calificacion.objects.count(), 2)

    def test_ingreso_manual_con_dividendo_vacio_guarda_cero(self):
        self.ingresar(numero_dividendo='')
        self.assertEqual(Calificacion.objects.get().numero_dividendo, 0)

    def test_reingresar_una_eliminada_reactiva_solo_su_propio_dividendo(self):
        uno, dos = self.crear(1), self.crear(2)
        self.client.post(reverse('eliminar', args=[uno.pk]))
        self.ingresar(numero_dividendo='1')
        uno.refresh_from_db(); dos.refresh_from_db()
        self.assertFalse(uno.eliminado)
        self.assertFalse(dos.eliminado)
        self.assertEqual(Calificacion.objects.count(), 2)          # reactivó, no creó una tercera

    def test_modificar_el_dividendo_a_uno_ya_existente_avisa(self):
        self.crear(1)
        dos = self.crear(2)
        datos = {'mercado': 'ACN', 'instrumento': 'COPEC', 'secuencia_evento': '10001', 'dividendo': '0',
                 'tipo_sociedad': 'A', 'fecha_pago': '2025-05-15', 'valor_historico': '0', 'ejercicio': '2025',
                 'descripcion': '', 'accion': 'guardar', 'numero_dividendo': '1',
                 **{f'monto_{c}': '100' if c == 8 else '0' for c in range(8, 38)},
                 **{f'factor_{c}': '1.00000000' if c == 8 else '0.00000000' for c in range(8, 38)}}
        r = self.client.post(reverse('editar', args=[dos.pk]), datos)
        self.assertContains(r, 'número de dividendo')
        dos.refresh_from_db()
        self.assertEqual(dos.numero_dividendo, 2)

    # ---- visibilidad de la Bolsa
    def test_una_fila_propia_tapa_solo_el_mismo_dividendo_de_la_bolsa(self):
        of1 = self.crear(1, corredora=self.bolsa, origen='oficial_bolsa')
        of2 = self.crear(2, corredora=self.bolsa, origen='oficial_bolsa')
        propia1 = self.crear(1)
        visibles = set(calificaciones_visibles(self.op).values_list('pk', flat=True))
        self.assertEqual(visibles, {propia1.pk, of2.pk})
        self.assertNotIn(of1.pk, visibles)

    # ---- migración de datos y base
    def test_la_base_no_admite_dos_filas_con_la_misma_llave_completa(self):
        from django.db import IntegrityError, transaction
        self.crear(3)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.crear(3)

    def test_la_columna_ya_no_admite_nulos(self):
        self.assertFalse(Calificacion._meta.get_field('numero_dividendo').null)


@override_settings(CARGAS_ROOT=_TMP)
class TodoONadaComoOpcionPrincipalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.corr = Corredora.objects.create(nombre='A', rut='76.111.111-1')
        cls.op = Usuario.objects.create_user('op', password='x', rol=Usuario.ROL_OPERADOR, corredora=cls.corr)

    def setUp(self):
        self.client.force_login(self.op)

    def subir(self, *filas):
        self.client.post(reverse('carga_masiva'), {
            'archivo': SimpleUploadedFile('c.csv', csv_bytes(*filas), content_type='text/csv')})
        return CargaMasiva.objects.latest('id_carga')

    def test_con_errores_no_hay_boton_de_confirmar_y_se_explica_todo_o_nada(self):
        carga = self.subir(fila_csv(ndiv=1), fila_csv(ndiv=2, secuencia=5))
        html = self.client.get(reverse('carga_detalle', args=[carga.pk])).content.decode()
        self.assertIn('todo o nada', html)
        self.assertNotIn('Confirmar carga', html)
        self.assertIn('Opción alternativa', html)
        self.assertIn('Cargar solo las 1 filas válidas', html)

    def test_confirmar_con_errores_no_carga_nada(self):
        carga = self.subir(fila_csv(ndiv=1), fila_csv(ndiv=2, secuencia=5))
        self.client.post(reverse('carga_confirmar', args=[carga.pk]))
        self.assertFalse(Calificacion.objects.exists())

    def test_sin_errores_se_confirma_y_la_vista_previa_muestra_el_dividendo(self):
        carga = self.subir(fila_csv(ndiv=7))
        html = self.client.get(reverse('carga_detalle', args=[carga.pk])).content.decode()
        self.assertIn('N.° dividendo', html)
        self.assertIn('Confirmar carga', html)
        self.assertNotIn('Opción alternativa', html)

    def test_la_pantalla_de_carga_explica_la_regla(self):
        html = self.client.get(reverse('carga_masiva')).content.decode()
        self.assertIn('Todo o nada', html)
        self.assertIn('número de dividendo', html)