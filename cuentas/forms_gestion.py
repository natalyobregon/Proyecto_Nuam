"""Formularios de la gestión de usuarios y corredoras (pantallas propias de Nuam, rol administrador)."""
import re

from django import forms
from django.contrib.auth import password_validation
from django.db.models import Q

from calificaciones.models import Corredora, Usuario

RUT_FORMATO = re.compile(r'^\d{1,2}\.\d{3}\.\d{3}-[\dkK]$')


def _estilo_bootstrap(formulario):
    """Mismas clases que el resto de la aplicación (Bootstrap + nuam.css)."""
    for campo in formulario.fields.values():
        clase = {'checkbox': 'form-check-input', 'select': 'form-select'}.get(
            getattr(campo.widget, 'input_type', None), 'form-control')
        if isinstance(campo.widget, forms.Select):
            clase = 'form-select'
        campo.widget.attrs['class'] = f"{campo.widget.attrs.get('class', '')} {clase}".strip()


class ClaveTemporalMixin:
    """Dos campos de clave que se validan con las mismas reglas del sistema (largo, comunes, numéricas)."""

    def _agregar_campos_clave(self, etiqueta='Contraseña temporal'):
        self.fields['password1'] = forms.CharField(
            label=etiqueta, strip=False, widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
            help_text='Mínimo 10 caracteres, no puede ser una clave común ni solo números. '
                      'Compártala por un canal seguro; no queda registrada en ninguna parte.')
        self.fields['password2'] = forms.CharField(
            label='Repetir contraseña', strip=False,
            widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}))

    def _validar_clave(self, usuario):
        p1, p2 = self.cleaned_data.get('password1'), self.cleaned_data.get('password2')
        if p1 and p2 and p1 != p2:
            self.add_error('password2', 'Las contraseñas no coinciden.')
        elif p1:
            try:
                password_validation.validate_password(p1, usuario)
            except forms.ValidationError as error:
                self.add_error('password1', error)


class UsuarioForm(ClaveTemporalMixin, forms.ModelForm):
    class Meta:
        model = Usuario
        fields = ['email', 'first_name', 'last_name', 'rol', 'corredora', 'is_active']
        labels = {'email': 'Correo electrónico', 'first_name': 'Nombre', 'last_name': 'Apellido',
                  'rol': 'Rol', 'corredora': 'Corredora', 'is_active': 'Cuenta activa'}
        help_texts = {'email': 'Es el identificador con que la persona inicia sesión.',
                      'is_active': 'Una cuenta inactiva no puede iniciar sesión. Las cuentas no se eliminan: '
                                   'así la bitácora conserva quién hizo cada acción.'}

    def __init__(self, *args, editor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.editor = editor
        self.es_nuevo = self.instance.pk is None
        self.fields['corredora'].queryset = Corredora.objects.filter(es_bolsa=False).order_by('nombre')
        self.fields['corredora'].empty_label = 'Sin corredora (solo administradores)'
        self.fields['corredora'].required = False
        self.fields['email'].required = True
        self.fields['rol'].help_text = ('Operador: ingresa y modifica calificaciones de su corredora. '
                                        'Administrador: consulta, ve la bitácora y gestiona usuarios.')
        if self.es_nuevo:
            self.fields['is_active'].initial = True
            self._agregar_campos_clave()
        else:
            if editor is not None and editor.pk == self.instance.pk:
                for nombre in ('rol', 'is_active', 'corredora'):
                    self.fields[nombre].disabled = True
                self.fields['rol'].help_text = 'No puede cambiar su propio rol ni desactivar su propia cuenta.'
        _estilo_bootstrap(self)

    def clean_email(self):
        correo = self.cleaned_data['email'].strip().lower()
        repetido = Usuario.objects.filter(Q(email__iexact=correo) | Q(username__iexact=correo))
        if repetido.exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Ya existe una cuenta con ese correo.')
        return correo

    def clean(self):
        datos = super().clean()
        rol, corredora = datos.get('rol'), datos.get('corredora')
        if rol == Usuario.ROL_OPERADOR and corredora is None and 'rol' in datos:
            self.add_error('corredora', 'Un operador debe pertenecer a una corredora.')
        if rol == Usuario.ROL_ADMIN and corredora is not None:
            self.add_error('corredora', 'El administrador de Nuam no pertenece a ninguna corredora.')
        if self.es_nuevo:
            self._validar_clave(Usuario(username=datos.get('email', ''), email=datos.get('email', '')))
        return datos

    def save(self, commit=True):
        usuario = super().save(commit=False)
        if self.es_nuevo:
            usuario.username = usuario.email            # nombre interno: el sistema se maneja con el correo
            usuario.set_password(self.cleaned_data['password1'])
            usuario.is_staff = False          # el panel técnico de Django queda solo para el superusuario
            usuario.is_superuser = False
        if commit:
            usuario.save()
        return usuario


class ClaveForm(ClaveTemporalMixin, forms.Form):
    def __init__(self, usuario, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.usuario = usuario
        self._agregar_campos_clave('Nueva contraseña temporal')
        _estilo_bootstrap(self)

    def clean(self):
        datos = super().clean()
        self._validar_clave(self.usuario)
        return datos


class CorredoraForm(forms.ModelForm):
    class Meta:
        model = Corredora
        fields = ['nombre', 'rut', 'activa']
        labels = {'nombre': 'Nombre', 'rut': 'RUT', 'activa': 'Corredora activa'}
        help_texts = {'rut': 'Formato 76.123.456-7',
                      'activa': 'Si se desactiva, ninguna persona de esta corredora podrá iniciar sesión.'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['activa'].initial = True
        _estilo_bootstrap(self)

    def clean_nombre(self):
        nombre = ' '.join(self.cleaned_data['nombre'].split())
        if Corredora.objects.filter(nombre__iexact=nombre).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Ya existe una corredora con ese nombre.')
        return nombre

    def clean_rut(self):
        rut = self.cleaned_data['rut'].strip().upper()
        if not RUT_FORMATO.match(rut):
            raise forms.ValidationError('Use el formato 76.123.456-7 (con puntos y guion).')
        return rut