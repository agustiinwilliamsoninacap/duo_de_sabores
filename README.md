# Duo Sabores - Gestión de Inventario y Ventas
Sistema de gestión para la producción y venta de mermeladas artesanales, construido con Django. Este proyecto permite llevar un control detallado del inventario (materias primas y producto terminado), gestionar clientes y registrar ventas, incluyendo la generación de boletas en PDF.

⚠️ Estado del Proyecto
Este proyecto es un trabajo en desarrollo. Actualmente, utiliza la base de datos db.sqlite3 por defecto de Django, ideal para el desarrollo local y pruebas.

Nota Importante: La conexión a una base de datos de producción en la nube (como Amazon RDS con MySQL o similar) aún no ha sido implementada.

🚀 Características y Fragmentos de Código
El sistema permite realizar un seguimiento completo del negocio.

## 1. Control de Lotes (FEFO) y Stock
El inventario de productos terminados se gestiona por lotes con fechas de caducidad. Esto permite implementar una estrategia FEFO (First-Expired, First-Out), asegurando que se vendan primero los productos más próximos a vencer.

models.py - Definición del Lote

Python

class LoteProducto(models.Model):
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="lotes")
    cantidad = models.PositiveIntegerField(default=0)
    fecha_produccion = models.DateField(default=timezone.now)
    fecha_caducidad = models.DateField()

    class Meta:
        ordering = ["fecha_caducidad", "fecha_produccion", "id"]

    @property
    def expirado(self):
        return timezone.now().date() > self.fecha_caducidad
## 2. Módulo de Ventas
El núcleo del sistema. Permite registrar ventas, descontar stock de forma inteligente y reponerlo en caso de anulación.

views.py - Creación de Venta y Descuento de Stock En la vista venta_create, se utiliza una transacción atómica para asegurar que la venta solo se guarde si el stock se puede descontar correctamente por lotes (usando descontar_por_lotes de un módulo de servicios).

Python

from .services import descontar_por_lotes

def venta_create(request):
    # ... (lógica de formularios) ...

    if not (vform.is_valid() and formset.is_valid()):
        return render(request, "ventas_form.html", ctx(vform, formset))

    try:
        # 💡 Transacción atómica: o todo o nada
        with transaction.atomic():
            venta = vform.save()
            items = formset.save(commit=False)

            for it in items:
                # ... (validaciones de stock) ...
                it.venta = venta
                it.save()
                
                # 💡 Llama al servicio que descuenta por lotes (FEFO)
                descontar_por_lotes(it.producto, it.cantidad)

            messages.success(request, "Venta registrada correctamente")
            return redirect("ventas_list")

    except ValueError as e:
        messages.error(request, str(e))
        return render(request, "ventas_form.html", ctx(vform, formset))
views.py - Eliminación de Venta y Reposición de Stock La vista venta_delete_view realiza la operación inversa: usa el servicio reponer_stock (que escribimos) para devolver los productos al inventario antes de eliminar el registro de la venta.

Python

from .services import reponer_stock

def venta_delete_view(request, pk):
    venta = get_object_or_404(
        Venta.objects.prefetch_related('items__producto'), 
        pk=pk
    )
    
    if request.method == "POST":
        try:
            with transaction.atomic():
                # 1. Reponer el stock de cada item ANTES de borrar
                for item in venta.items.all():
                    reponer_stock(item.producto, item.cantidad)
                
                # 2. Ahora sí, eliminar la venta
                venta_id = venta.id
                venta.delete()
                
            messages.success(request, f"Venta N° {venta_id} eliminada. El stock ha sido repuesto.")
        
        except Exception as e:
            messages.error(request, f"Error al eliminar la venta: {e}")

        return redirect("ventas_list")

    return render(request, "ventas_confirm_delete.html", {"venta": venta})
ventas_form.html - Formulario Dinámico (JavaScript) La plantilla utiliza JavaScript para cargar un catálogo de productos (pasado desde la vista como JSON) y construir dinámicamente el formulario de "ítems", permitiendo añadir y quitar productos fácilmente.

HTML

<script id="productos-data" type="application/json">
  {{ productos|safe }}
</script>

<script>
(function() {
  let CATALOG = [];
  try { 
    CATALOG = JSON.parse(document.getElementById('productos-data').textContent); 
  } catch(e) { 
    CATALOG = []; 
  }

  function buildSelect(name, id) {
    const sel = document.createElement('select');
    // ...
    CATALOG.forEach(p => {
      const o = document.createElement('option');
      o.value = p.id;
      o.textContent = `${p.nombre} — stock ${p.stock}`;
      // ...
      sel.appendChild(o);
    });
    return sel;
  }
  
  // ... (lógica para añadir/eliminar filas) ...
})();
</script>
## 3. Generación de Reportes PDF
El sistema genera una boleta en PDF para cada venta utilizando la librería xhtml2pdf.

views.py - Vista de Generación de PDF La vista obtiene los datos de la venta, renderiza una plantilla HTML (ventas_pdf.html) con esos datos y la convierte en un documento PDF.

Python

from django.template.loader import get_template
from xhtml2pdf import pisa

def venta_pdf(request, pk):
    venta = get_object_or_404(
        Venta.objects.select_related("cliente").prefetch_related("items__producto"),
        pk=pk
    )
    
    # ... (lógica para calcular totales) ...

    template = get_template("ventas_pdf.html")
    html = template.render({"venta": venta, "items": items, "total": total})

    # Generar PDF
    response = HttpResponse(content_type="application/pdf")
    pisa_status = pisa.CreatePDF(html, dest=response)
    
    if pisa_status.err:
        return HttpResponse("Error al generar PDF.", status=500)
    return response
## 4. Gestión de Clientes (CRUD)
Utiliza Vistas Basadas en Clases (CBV) de Django para manejar el CRUD (Crear, Leer, Actualizar, Borrar) de la cartera de clientes.

views.py - Vista de Creación de Cliente Un ejemplo de VBC estándar para crear un nuevo cliente.

Python

from django.views.generic import CreateView
from django.urls import reverse_lazy

class ClienteCreateView(CreateView):
    model = Cliente
    form_class = ClienteForm
    template_name = "clientes_form.html"
    success_url = reverse_lazy("clientes_list")
💻 Tecnologías Utilizadas
Backend: Python 3, Django

Frontend: HTML5, CSS3, Bootstrap 5

JavaScript (Vanilla): Para la interactividad en el formulario de ventas.

Base de Datos (Desarrollo): db.sqlite3

Reportes: xhtml2pdf (para la generación de PDFs).

Gestión de Entorno: python-decouple (preparado para variables de entorno).

⚙️ Instalación y Puesta en Marcha
Clonar el repositorio:

Bash

git clone https://github.com/agustiinwilliamsoninacap/duo_de_sabores.git
cd duo_de_sabores
(Recomendado) Crear un entorno virtual:

Bash

python -m venv .venv
# En Windows
.venv\Scripts\activate
# En macOS/Linux
source .venv/bin/activate
Instalar dependencias: (Asegúrate de tener un archivo requirements.txt con todas las librerías).

Bash

pip install -r requirements.txt
(Si no lo tienes, puedes crearlo desde tu entorno local con: pip freeze > requirements.txt)

Aplicar migraciones: (Esto creará el archivo db.sqlite3 si no existe).

Bash

python manage.py migrate
Crear un superusuario (para el admin):

Bash

python manage.py createsuperuser
Ejecutar el servidor de desarrollo:

Bash

python manage.py runserver
La aplicación estará disponible en http://127.0.0.1:8000/.

## Integrantes : Javiera Elgueta , Fernanda Jara, Agustin Williamson 
Docente: Mario Alejandro Navarrete Vergara 
