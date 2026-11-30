"""Barra de navegacion rediseñada: enlaces segun el rol, seccion activa y cumplimiento de la politica CSP."""
import re

from django.test import TestCase
from django.urls import reverse

from calificaciones.models import Corredora, Usuario


class NavegacionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.corredora = Corredora.objects.create(nombre='Corredora A', rut='76.111.111-1')
        cls.operador = Usuario.objects.create_user(
            'operador_a', password='Ventana123$', rol=Usuario.ROL_OPERADOR, corredora=cls.corredora)
        cls.admin = Usuario.objects.create_user('admin_a', password='Ventana123$', rol=Usuario.ROL_ADMIN)

    def barra(self, usuario, url_name='grilla'):
        self.client.force_login(usuario)
        r = self.client.get(reverse(url_name))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        return html[html.index('<nav class="navbar barra-nuam"'):html.index('</nav>')], html

    def test_el_operador_ve_calificaciones_y_carga_masiva(self):
        barra, _ = self.barra(self.operador)
        self.assertIn('>Calificaciones</a>', barra)
        self.assertIn('>Carga masiva</a>', barra)
        self.assertNotIn('Bitácora', barra)
        self.assertNotIn('Usuarios', barra)
        self.assertNotIn('Corredoras', barra)

    def test_el_administrador_ve_bitacora_usuarios_y_corredoras_pero_no_carga_masiva(self):
        barra, _ = self.barra(self.admin)
        self.assertIn('>Bitácora</a>', barra)
        self.assertIn('>Usuarios</a>', barra)
        self.assertIn('>Corredoras</a>', barra)
        self.assertNotIn('/admin/', barra)          # el panel técnico de Django no se enlaza
        self.assertNotIn('Carga masiva', barra)

    def test_la_seccion_activa_se_marca_con_aria_current(self):
        barra, _ = self.barra(self.operador, 'grilla')
        self.assertRegex(barra, r'class="enlace-barra activo"[^>]*aria-current="page">Calificaciones<')
        barra, _ = self.barra(self.operador, 'carga_masiva')
        self.assertRegex(barra, r'class="enlace-barra activo"[^>]*aria-current="page">Carga masiva<')
        self.assertEqual(barra.count('aria-current="page"'), 1)
        barra, _ = self.barra(self.admin, 'bitacora')
        self.assertRegex(barra, r'class="enlace-barra activo"[^>]*aria-current="page">Bitácora<')
        barra, _ = self.barra(self.admin, 'cuentas:usuario_lista')
        self.assertRegex(barra, r'class="enlace-barra activo"[^>]*aria-current="page">Usuarios<')
        barra, _ = self.barra(self.admin, 'cuentas:corredora_lista')
        self.assertRegex(barra, r'class="enlace-barra activo"[^>]*aria-current="page">Corredoras<')

    def test_ingresar_pertenece_a_la_seccion_calificaciones(self):
        barra, _ = self.barra(self.operador, 'ingresar')
        self.assertRegex(barra, r'activo"[^>]*aria-current="page">Calificaciones<')

    def test_muestra_usuario_rol_y_corredora(self):
        barra, _ = self.barra(self.operador)
        self.assertIn('operador_a', barra)
        self.assertIn('Operador · Corredora A', barra)

    def test_la_pantalla_de_login_no_tiene_barra_de_navegacion(self):
        html = self.client.get(reverse('cuentas:login')).content.decode()
        self.assertNotIn('barra-nuam', html)
        self.assertIn('name="username"', html)
        self.assertIn('name="password"', html)
        self.assertIn('Inicio de sesión', html)

    def test_hay_un_enlace_para_saltar_al_contenido(self):
        _, html = self.barra(self.operador)
        self.assertIn('href="#contenido"', html)
        self.assertIn('id="contenido"', html)

    def test_las_pantallas_rediseñadas_respetan_la_csp_sin_estilos_ni_scripts_en_linea(self):
        self.client.force_login(self.admin)
        paginas = [self.client.get(reverse(n)).content.decode() for n in ('grilla', 'bitacora')]
        self.client.logout()
        paginas.append(self.client.get(reverse('cuentas:login')).content.decode())
        self.client.force_login(self.operador)
        paginas += [self.client.get(reverse(n)).content.decode() for n in ('grilla', 'ingresar', 'carga_masiva')]
        for html in paginas:
            self.assertNotRegex(html, r'\sstyle=')
            self.assertNotRegex(html, r'<script(?![^>]*\bsrc=)[^>]*>')
            self.assertNotRegex(html, r'\son(click|change|submit|load)=')

    def test_la_pagina_de_acceso_denegado_conserva_la_barra(self):
        self.client.force_login(self.operador)
        r = self.client.get(reverse('bitacora'))
        self.assertEqual(r.status_code, 403)
        self.assertIn('barra-nuam', r.content.decode())