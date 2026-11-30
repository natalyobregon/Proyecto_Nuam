from django.urls import path

from . import views, views_gestion

app_name = 'cuentas'

urlpatterns = [
    path('', views.login_view, name='login'),
    path('salir/', views.logout_view, name='logout'),
    # Gestión (rol administrador): no hay rutas de eliminación a propósito.
    path('gestion/usuarios/', views_gestion.usuario_lista, name='usuario_lista'),
    path('gestion/usuarios/nuevo/', views_gestion.usuario_nuevo, name='usuario_nuevo'),
    path('gestion/usuarios/<int:pk>/', views_gestion.usuario_editar, name='usuario_editar'),
    path('gestion/usuarios/<int:pk>/clave/', views_gestion.usuario_clave, name='usuario_clave'),
    path('gestion/usuarios/<int:pk>/desbloquear/', views_gestion.usuario_desbloquear, name='usuario_desbloquear'),
    path('gestion/corredoras/', views_gestion.corredora_lista, name='corredora_lista'),
    path('gestion/corredoras/nueva/', views_gestion.corredora_nueva, name='corredora_nueva'),
    path('gestion/corredoras/<int:pk>/', views_gestion.corredora_editar, name='corredora_editar'),
]