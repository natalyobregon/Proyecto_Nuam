"""Gestión de usuarios y corredoras (pantallas propias, rol administrador). Seguridad, validaciones y bitácora."""
import re

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from calificaciones.models import Corredora, RegistroAuditoria, Usuario

CLAVE = 'ClaveSegura#2025'


def datos_usuario(**extra):
    base = {'email': 'ana@ejemplo.cl', 'first_name': 'Ana', 'last_name': 'Pérez',
            'rol': Usuario.ROL_OPERADOR, 'is_active': 'on', 'password1': CLAVE, 'password2': CLAVE}
    base.update(extra)
    return base


class GestionBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.andes = Corredora.objects.create(nombre='Andes S.A.', rut='76.111.111-1')
        cls.pacifico = Corredora.objects.create(nombre='Pacifico S.A.', rut='76.222.222-2')
        cls.bolsa = Corredora.objects.create(nombre='Bolsa', rut='90.000.000-0', es_bolsa=True)
        cls.admin = Usuario.objects.create_user('adm', password=CLAVE, email='adm@nuam.cl', rol=Usuario.ROL_ADMIN,
                                                is_staff=True)
        cls.tecnico = Usuario.objects.create_superuser('tecnico', password=CLAVE, email='tecnico@nuam.cl',
                                                       rol=Usuario.ROL_ADMIN)
        cls.op = Usuario.objects.create_user('op_andes', password=CLAVE, email='op_andes@andes.cl',
                                             rol=Usuario.ROL_OPERADOR, corredora=cls.andes)

    def setUp(self):
        self.client.force_login(self.admin)

    def ultimo_registro(self):
        return RegistroAuditoria.objects.order_by('-id_registro').first()


class AccesoTests(GestionBase):
    RUTAS = ['cuentas:usuario_lista', 'cuentas:usuario_nuevo', 'cuentas:corredora_lista', 'cuentas:corredora_nueva']

    def test_el_administrador_entra_a_todas_las_pantallas(self):
        for nombre in self.RUTAS:
            self.assertEqual(self.client.get(reverse(nombre)).status_code, 200, nombre)

    def test_el_operador_recibe_acceso_denegado_y_queda_registrado(self):
        self.client.force_login(self.op)
        for nombre in self.RUTAS:
            self.assertEqual(self.client.get(reverse(nombre)).status_code, 403, nombre)
        self.assertEqual(self.client.get(reverse('cuentas:usuario_editar', args=[self.op.pk])).status_code, 403)
        self.assertTrue(RegistroAuditoria.objects.filter(usuario=self.op, detalle__evento='acceso_denegado').exists())

    def test_sin_sesion_pide_login(self):
        self.client.logout()
        for nombre in self.RUTAS:
            r = self.client.get(reverse(nombre))
            self.assertEqual(r.status_code, 302, nombre)
            self.assertIn('?next=', r['Location'])

    def test_no_existen_rutas_de_eliminacion(self):
        for sufijo in ('eliminar/', 'borrar/', 'delete/'):
            self.assertEqual(self.client.post(f'/gestion/usuarios/{self.op.pk}/{sufijo}').status_code, 404)
            self.assertEqual(self.client.post(f'/gestion/corredoras/{self.andes.pk}/{sufijo}').status_code, 404)

    def test_las_pantallas_no_usan_el_diseno_de_django(self):
        for nombre in self.RUTAS:
            html = self.client.get(reverse(nombre)).content.decode()
            self.assertIn('barra-nuam', html, nombre)
            self.assertIn('css/nuam.css', html, nombre)
            self.assertNotIn('admin/css', html, nombre)
            self.assertNotIn('style="', html, nombre)       # la política CSP bloquea estilos en línea


class UsuariosTests(GestionBase):
    def test_la_lista_oculta_al_superusuario(self):
        html = self.client.get(reverse('cuentas:usuario_lista')).content.decode()
        self.assertIn('op_andes@andes.cl', html)
        self.assertNotIn('tecnico', html)

    def test_filtros_por_rol_corredora_y_estado(self):
        Usuario.objects.create_user('op_pac', password=CLAVE, email='op_pac@pac.cl', rol=Usuario.ROL_OPERADOR,
                                    corredora=self.pacifico, is_active=False)
        Usuario.objects.create_user('op_bloq', password=CLAVE, email='op_bloq@andes.cl', rol=Usuario.ROL_OPERADOR,
                                    corredora=self.andes,
                                    bloqueado_hasta=timezone.now() + timezone.timedelta(minutes=10))
        url = reverse('cuentas:usuario_lista')
        h = self.client.get(url, {'estado': 'inactivo'}).content.decode()
        self.assertIn('op_pac@pac.cl', h); self.assertNotIn('op_bloq@', h); self.assertNotIn('op_andes@', h)
        h = self.client.get(url, {'estado': 'bloqueado'}).content.decode()
        self.assertIn('op_bloq@andes.cl', h); self.assertNotIn('op_andes@', h)
        h = self.client.get(url, {'estado': 'activo'}).content.decode()
        self.assertIn('op_andes@andes.cl', h); self.assertNotIn('op_bloq@', h); self.assertNotIn('op_pac@', h)
        h = self.client.get(url, {'corredora': self.pacifico.pk}).content.decode()
        self.assertIn('op_pac@pac.cl', h); self.assertNotIn('op_andes@', h)
        h = self.client.get(url, {'rol': 'administrador'}).content.decode()
        self.assertIn('adm@nuam.cl', h); self.assertNotIn('op_andes@', h)
        h = self.client.get(url, {'q': 'zzzz'}).content.decode()
        self.assertIn('No se encontraron usuarios para los filtros seleccionados.', h)

    def test_crear_usuario_queda_sin_acceso_tecnico_y_con_clave_valida(self):
        r = self.client.post(reverse('cuentas:usuario_nuevo'), datos_usuario(corredora=self.andes.pk))
        self.assertRedirects(r, reverse('cuentas:usuario_lista'))
        u = Usuario.objects.get(email='ana@ejemplo.cl')
        self.assertEqual(u.username, 'ana@ejemplo.cl')        # nombre interno = correo
        self.assertFalse(u.is_staff); self.assertFalse(u.is_superuser)
        self.assertTrue(u.check_password(CLAVE))
        self.assertEqual(u.corredora, self.andes)

    def test_crear_usuario_registra_en_bitacora_sin_la_clave(self):
        self.client.post(reverse('cuentas:usuario_nuevo'), datos_usuario(corredora=self.andes.pk))
        r = self.ultimo_registro()
        self.assertEqual((r.accion, r.usuario), ('crear', self.admin))
        self.assertEqual(r.detalle['objetivo'], 'ana@ejemplo.cl')
        self.assertEqual(r.detalle['corredora_id'], self.andes.pk)
        self.assertEqual(r.detalle['despues']['rol'], 'Operador')
        self.assertNotIn(CLAVE, str(r.detalle))
        self.assertNotIn('password', str(r.detalle).lower())

    def test_un_operador_sin_corredora_se_rechaza(self):
        r = self.client.post(reverse('cuentas:usuario_nuevo'), datos_usuario())
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Un operador debe pertenecer a una corredora.')
        self.assertFalse(Usuario.objects.filter(email='ana@ejemplo.cl').exists())

    def test_un_administrador_no_puede_tener_corredora(self):
        r = self.client.post(reverse('cuentas:usuario_nuevo'),
                             datos_usuario(rol=Usuario.ROL_ADMIN, corredora=self.andes.pk))
        self.assertContains(r, 'no pertenece a ninguna corredora')

    def test_la_corredora_bolsa_no_se_ofrece_para_usuarios(self):
        html = self.client.get(reverse('cuentas:usuario_nuevo')).content.decode()
        self.assertIn('Andes S.A.', html)
        self.assertNotIn('>Bolsa<', html)

    def test_claves_debiles_o_distintas_se_rechazan(self):
        url = reverse('cuentas:usuario_nuevo')
        r = self.client.post(url, datos_usuario(corredora=self.andes.pk, password1='corta', password2='corta'))
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.context['form'].errors['password1'])
        r = self.client.post(url, datos_usuario(corredora=self.andes.pk, password2='OtraClave#2025x'))
        self.assertContains(r, 'Las contraseñas no coinciden.')
        self.assertFalse(Usuario.objects.filter(email='ana@ejemplo.cl').exists())

    def test_correo_repetido_sin_distinguir_mayusculas(self):
        r = self.client.post(reverse('cuentas:usuario_nuevo'),
                             datos_usuario(email='OP_ANDES@Andes.CL', corredora=self.andes.pk))
        self.assertContains(r, 'Ya existe una cuenta con ese correo.')

    def test_el_correo_es_obligatorio_y_no_se_pide_nombre_de_usuario(self):
        r = self.client.post(reverse('cuentas:usuario_nuevo'), datos_usuario(email='', corredora=self.andes.pk))
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.context['form'].errors['email'])
        self.assertNotIn('name="username"', self.client.get(reverse('cuentas:usuario_nuevo')).content.decode())

    def test_el_correo_se_guarda_en_minusculas(self):
        self.client.post(reverse('cuentas:usuario_nuevo'),
                         datos_usuario(email='  Maria.Lopez@Ejemplo.CL ', corredora=self.andes.pk))
        self.assertTrue(Usuario.objects.filter(email='maria.lopez@ejemplo.cl').exists())

    def test_editar_registra_antes_y_despues(self):
        url = reverse('cuentas:usuario_editar', args=[self.op.pk])
        r = self.client.post(url, {'first_name': 'Luis', 'last_name': '', 'email': 'op_andes@andes.cl',
                                   'rol': 'operador', 'corredora': self.pacifico.pk, 'is_active': 'on'})
        self.assertRedirects(r, reverse('cuentas:usuario_lista'))
        self.op.refresh_from_db()
        self.assertEqual(self.op.corredora, self.pacifico)
        reg = self.ultimo_registro()
        self.assertEqual(reg.accion, 'modificar')
        self.assertEqual(reg.detalle['cambios']['corredora'], {'antes': 'Andes S.A.', 'despues': 'Pacifico S.A.'})
        self.assertEqual(reg.detalle['cambios']['nombre'], {'antes': '', 'despues': 'Luis'})
        self.assertNotIn('rol', reg.detalle['cambios'])

    def test_guardar_sin_cambios_no_registra(self):
        antes = RegistroAuditoria.objects.count()
        self.client.post(reverse('cuentas:usuario_editar', args=[self.op.pk]), {
            'first_name': '', 'last_name': '', 'email': 'op_andes@andes.cl', 'rol': 'operador',
            'corredora': self.andes.pk, 'is_active': 'on'})
        self.assertEqual(RegistroAuditoria.objects.count(), antes)

    def test_cambiar_el_correo_no_toca_el_nombre_interno_y_no_puede_repetirse(self):
        url = reverse('cuentas:usuario_editar', args=[self.op.pk])
        base = {'first_name': '', 'last_name': '', 'rol': 'operador', 'corredora': self.andes.pk, 'is_active': 'on',
                'username': 'otro_nombre'}
        r = self.client.post(url, {**base, 'email': 'adm@nuam.cl'})            # ya lo usa otra cuenta
        self.assertContains(r, 'Ya existe una cuenta con ese correo.')
        self.client.post(url, {**base, 'email': 'nuevo.correo@andes.cl'})
        self.op.refresh_from_db()
        self.assertEqual((self.op.email, self.op.username), ('nuevo.correo@andes.cl', 'op_andes'))
        self.assertEqual(self.ultimo_registro().detalle['cambios']['correo'],
                         {'antes': 'op_andes@andes.cl', 'despues': 'nuevo.correo@andes.cl'})

    def test_una_cuenta_antigua_sin_correo_obliga_a_completarlo_al_editar(self):
        vieja = Usuario.objects.create_user('vieja', password=CLAVE, rol=Usuario.ROL_OPERADOR, corredora=self.andes)
        r = self.client.post(reverse('cuentas:usuario_editar', args=[vieja.pk]), {
            'first_name': '', 'last_name': '', 'email': '', 'rol': 'operador',
            'corredora': self.andes.pk, 'is_active': 'on'})
        self.assertTrue(r.context['form'].errors['email'])

    def test_desactivar_a_otro_usuario_le_impide_iniciar_sesion(self):
        self.client.post(reverse('cuentas:usuario_editar', args=[self.op.pk]), {
            'first_name': '', 'last_name': '', 'email': 'op_andes@andes.cl', 'rol': 'operador',
            'corredora': self.andes.pk})
        self.op.refresh_from_db()
        self.assertFalse(self.op.is_active)
        self.assertEqual(self.ultimo_registro().detalle['cambios']['activo'], {'antes': 'Sí', 'despues': 'No'})

    def test_no_puede_desactivarse_ni_cambiar_su_propio_rol(self):
        self.client.post(reverse('cuentas:usuario_editar', args=[self.admin.pk]), {
            'first_name': 'Yo', 'last_name': '', 'email': 'adm@nuam.cl', 'rol': 'operador',
            'corredora': self.andes.pk})
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
        self.assertEqual(self.admin.rol, Usuario.ROL_ADMIN)
        self.assertIsNone(self.admin.corredora_id)
        self.assertEqual(self.admin.first_name, 'Yo')          # el resto sí se puede editar

    def test_el_superusuario_no_se_puede_ver_ni_tocar(self):
        for nombre in ('cuentas:usuario_editar', 'cuentas:usuario_clave'):
            self.assertEqual(self.client.get(reverse(nombre, args=[self.tecnico.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('cuentas:usuario_clave', args=[self.tecnico.pk]),
                                          {'password1': 'Otra#Clave2025x', 'password2': 'Otra#Clave2025x'}).status_code, 404)
        self.assertEqual(self.client.post(reverse('cuentas:usuario_desbloquear', args=[self.tecnico.pk])).status_code, 404)
        self.tecnico.refresh_from_db()
        self.assertTrue(self.tecnico.check_password(CLAVE))

    def test_no_puede_darse_poder_tecnico_enviando_campos_extra(self):
        self.client.post(reverse('cuentas:usuario_editar', args=[self.admin.pk]), {
            'first_name': '', 'last_name': '', 'email': 'adm@nuam.cl', 'rol': 'administrador',
            'is_superuser': 'on', 'is_staff': 'on', 'is_active': 'on'})
        self.admin.refresh_from_db()
        self.assertFalse(self.admin.is_superuser)

    def test_restablecer_clave_desbloquea_registra_sin_la_clave_y_cierra_sesiones(self):
        Usuario.objects.filter(pk=self.op.pk).update(
            intentos_fallidos=3, bloqueado_hasta=timezone.now() + timezone.timedelta(minutes=10))
        self.op.refresh_from_db()
        hash_anterior = self.op.get_session_auth_hash()
        nueva = 'NuevaClave#2026ab'
        r = self.client.post(reverse('cuentas:usuario_clave', args=[self.op.pk]),
                             {'password1': nueva, 'password2': nueva})
        self.assertRedirects(r, reverse('cuentas:usuario_lista'))
        self.op.refresh_from_db()
        self.assertTrue(self.op.check_password(nueva))
        self.assertIsNone(self.op.bloqueado_hasta)
        self.assertEqual(self.op.intentos_fallidos, 0)
        self.assertNotEqual(self.op.get_session_auth_hash(), hash_anterior)
        reg = self.ultimo_registro()
        self.assertEqual(reg.detalle['evento'], 'usuario_clave_restablecida')
        self.assertNotIn(nueva, str(reg.detalle))

    def test_restablecer_clave_exige_clave_valida(self):
        r = self.client.post(reverse('cuentas:usuario_clave', args=[self.op.pk]),
                             {'password1': '12345678901', 'password2': '12345678901'})
        self.assertEqual(r.status_code, 200)
        self.op.refresh_from_db()
        self.assertTrue(self.op.check_password(CLAVE))

    def test_cambiar_la_propia_clave_no_cierra_la_sesion(self):
        nueva = 'NuevaClave#2026ab'
        self.client.post(reverse('cuentas:usuario_clave', args=[self.admin.pk]),
                         {'password1': nueva, 'password2': nueva})
        self.assertEqual(self.client.get(reverse('cuentas:usuario_lista')).status_code, 200)

    def test_desbloquear_solo_por_post_y_queda_registrado(self):
        Usuario.objects.filter(pk=self.op.pk).update(
            intentos_fallidos=2, bloqueado_hasta=timezone.now() + timezone.timedelta(minutes=10))
        url = reverse('cuentas:usuario_desbloquear', args=[self.op.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url)
        self.op.refresh_from_db()
        self.assertIsNone(self.op.bloqueado_hasta)
        self.assertEqual(self.ultimo_registro().detalle['evento'], 'usuario_desbloqueado')

    def test_el_boton_desbloquear_solo_aparece_si_la_cuenta_esta_bloqueada(self):
        url = reverse('cuentas:usuario_lista')
        self.assertNotIn('Desbloquear', self.client.get(url).content.decode())
        Usuario.objects.filter(pk=self.op.pk).update(bloqueado_hasta=timezone.now() + timezone.timedelta(minutes=10))
        self.assertIn('Desbloquear', self.client.get(url).content.decode())

    def test_el_formulario_exige_csrf(self):
        from django.test import Client
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.admin)
        self.assertEqual(c.post(reverse('cuentas:usuario_nuevo'), datos_usuario(corredora=self.andes.pk)).status_code, 403)


class CorredorasTests(GestionBase):
    def test_la_lista_muestra_bolsa_primero_y_cuenta_usuarios(self):
        html = self.client.get(reverse('cuentas:corredora_lista')).content.decode()
        self.assertLess(html.index('Bolsa'), html.index('Andes S.A.'))
        self.assertIn('Solo lectura', html)
        fila = html[html.index('Andes S.A.'):]
        self.assertRegex(fila, r'<td>1</td>')

    def test_crear_corredora_y_registrar(self):
        r = self.client.post(reverse('cuentas:corredora_nueva'),
                             {'nombre': '  Nueva   Corredora ', 'rut': '76.333.333-k', 'activa': 'on'})
        self.assertRedirects(r, reverse('cuentas:corredora_lista'))
        c = Corredora.objects.get(rut='76.333.333-K')
        self.assertEqual(c.nombre, 'Nueva Corredora')
        self.assertFalse(c.es_bolsa)
        reg = self.ultimo_registro()
        self.assertEqual((reg.accion, reg.detalle['corredora_id']), ('crear', c.pk))

    def test_rut_con_formato_invalido_o_repetido_se_rechaza(self):
        url = reverse('cuentas:corredora_nueva')
        self.assertContains(self.client.post(url, {'nombre': 'X', 'rut': '123', 'activa': 'on'}), 'formato')
        r = self.client.post(url, {'nombre': 'Otra', 'rut': self.andes.rut, 'activa': 'on'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Corredora.objects.filter(rut=self.andes.rut).count(), 1)

    def test_nombre_repetido_se_rechaza(self):
        r = self.client.post(reverse('cuentas:corredora_nueva'),
                             {'nombre': 'andes s.a.', 'rut': '76.444.444-4', 'activa': 'on'})
        self.assertContains(r, 'Ya existe una corredora con ese nombre.')

    def test_no_se_puede_crear_otra_bolsa_enviando_el_campo(self):
        self.client.post(reverse('cuentas:corredora_nueva'),
                         {'nombre': 'Falsa Bolsa', 'rut': '76.555.555-5', 'activa': 'on', 'es_bolsa': 'on'})
        self.assertFalse(Corredora.objects.get(rut='76.555.555-5').es_bolsa)

    def test_editar_y_desactivar_registra_el_cambio_y_avisa(self):
        r = self.client.post(reverse('cuentas:corredora_editar', args=[self.andes.pk]),
                             {'nombre': 'Andes S.A.', 'rut': self.andes.rut}, follow=True)
        self.assertContains(r, 'nadie de esta corredora podrá iniciar sesión')
        self.andes.refresh_from_db()
        self.assertFalse(self.andes.activa)
        self.assertEqual(self.ultimo_registro().detalle['cambios']['activa'], {'antes': 'Sí', 'despues': 'No'})

    def test_la_bolsa_no_se_edita(self):
        url = reverse('cuentas:corredora_editar', args=[self.bolsa.pk])
        self.assertRedirects(self.client.get(url), reverse('cuentas:corredora_lista'))
        self.client.post(url, {'nombre': 'Hackeada', 'rut': '1.111.111-1', 'activa': 'on'})
        self.bolsa.refresh_from_db()
        self.assertEqual(self.bolsa.nombre, 'Bolsa')

    def test_filtros(self):
        Corredora.objects.filter(pk=self.pacifico.pk).update(activa=False)
        url = reverse('cuentas:corredora_lista')
        h = self.client.get(url, {'estado': 'inactiva'}).content.decode()
        self.assertIn('Pacifico', h); self.assertNotIn('Andes', h)
        h = self.client.get(url, {'q': '76.111'}).content.decode()
        self.assertIn('Andes', h); self.assertNotIn('Pacifico', h)


class BitacoraDeGestionTests(GestionBase):
    def test_la_bitacora_muestra_los_cambios_de_gestion_y_se_filtra_por_corredora(self):
        self.client.post(reverse('cuentas:usuario_editar', args=[self.op.pk]), {
            'first_name': 'Luis', 'last_name': '', 'email': 'op_andes@andes.cl', 'rol': 'operador',
            'corredora': self.andes.pk, 'is_active': 'on'})
        html = self.client.get(reverse('bitacora'), {'corredora': self.andes.pk}).content.decode()
        self.assertIn('Usuario op_andes@andes.cl: 1 campo modificado', html)
        reg = self.ultimo_registro()
        det = self.client.get(reverse('bitacora_detalle', args=[reg.pk])).content.decode()
        self.assertIn('Nombre', det)
        self.assertIn('Luis', det)

    def test_resumen_de_clave_y_creacion(self):
        self.client.post(reverse('cuentas:usuario_clave', args=[self.op.pk]),
                         {'password1': 'NuevaClave#2026ab', 'password2': 'NuevaClave#2026ab'})
        html = self.client.get(reverse('bitacora')).content.decode()
        self.assertIn('Usuario op_andes@andes.cl: contraseña restablecida', html)
        self.assertNotIn('NuevaClave', html)


class InicioDeSesionPorCorreoTests(GestionBase):
    def entrar(self, identificador, clave=CLAVE):
        self.client.logout()
        return self.client.post(reverse('cuentas:login'), {'username': identificador, 'password': clave})

    def test_se_entra_con_el_correo_sin_distinguir_mayusculas(self):
        for escrito in ('op_andes@andes.cl', 'OP_Andes@ANDES.cl', '  op_andes@andes.cl '):
            r = self.entrar(escrito)
            self.assertEqual(r.status_code, 302, escrito)
            self.assertEqual(int(self.client.session['_auth_user_id']), self.op.pk)

    def test_las_cuentas_antiguas_siguen_entrando_con_su_nombre_de_usuario(self):
        self.assertEqual(self.entrar('op_andes').status_code, 302)

    def test_clave_incorrecta_con_correo_cuenta_el_intento_y_bloquea(self):
        from django.conf import settings
        for _ in range(settings.LOGIN_MAX_INTENTOS):
            r = self.entrar('op_andes@andes.cl', 'incorrecta')
            self.assertEqual(r.status_code, 200)
        self.op.refresh_from_db()
        self.assertIsNotNone(self.op.bloqueado_hasta)
        self.assertEqual(self.entrar('op_andes@andes.cl').status_code, 200)       # bloqueada aunque la clave sea buena

    def test_correo_inexistente_da_el_mismo_mensaje_generico(self):
        a = self.entrar('nadie@ejemplo.cl').content.decode()
        b = self.entrar('op_andes@andes.cl', 'incorrecta').content.decode()
        mensaje = re.search(r'role="alert"[^>]*>\s*(.*?)\s*<', a, re.S).group(1)
        self.assertIn(mensaje, b)

    def test_si_dos_cuentas_comparten_correo_no_se_adivina_cual(self):
        Usuario.objects.create_user('copia', password='OtraClave#2026x', email='OP_ANDES@andes.cl',
                                    rol=Usuario.ROL_OPERADOR, corredora=self.andes)
        self.assertEqual(self.entrar('op_andes@andes.cl').status_code, 200)

    def test_un_usuario_creado_en_gestion_entra_con_su_correo_y_clave_temporal(self):
        self.client.post(reverse('cuentas:usuario_nuevo'), datos_usuario(corredora=self.andes.pk))
        r = self.entrar('ana@ejemplo.cl', CLAVE)
        self.assertEqual(r.status_code, 302)

    def test_la_pantalla_de_login_pide_correo(self):
        self.client.logout()
        html = self.client.get(reverse('cuentas:login')).content.decode()
        self.assertIn('Correo electrónico', html)
        self.assertNotIn('>Usuario</label>', html)