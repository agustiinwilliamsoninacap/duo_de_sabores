from django.urls import path
from . import views

urlpatterns = [
    # Página principal
    path("", views.home, name="home"),

    # Productos
    path("productos/", views.ProductoListView.as_view(), name="productos_list"),

    # Clientes
    path("clientes/", views.ClienteListView.as_view(), name="clientes_list"),
    path("clientes/nuevo/", views.ClienteCreateView.as_view(), name="clientes_create"),
    path("clientes/<int:pk>/editar/", views.ClienteUpdateView.as_view(), name="clientes_update"),

    # Ventas
    path("ventas/", views.ventas_list, name="ventas_list"),
    path("ventas/nueva/", views.venta_create, name="venta_create"),
    path("ventas/<int:pk>/pdf/", views.venta_pdf, name="venta_pdf"),

    # Materias primas
    path("materias-primas/", views.materias_primas_view, name="materias_primas"),
    path("materias-primas/editar/", views.materias_primas_editar, name="materias_primas_editar"),
    path("materias-primas/calcular/", views.calcular_produccion_view, name="calcular_produccion"),

    # Recetas
    path("recetas/", views.recetas_view, name="recetas"),

    #eliminar
    path("ventas/<int:pk>/eliminar/", views.venta_delete_view, name="venta_delete"),
]
