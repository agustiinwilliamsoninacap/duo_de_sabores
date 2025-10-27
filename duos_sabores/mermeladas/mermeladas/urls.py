from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("mermeladas.ventas.urls")),  # <- ruta completa a las urls de la app
]
