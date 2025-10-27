# mermeladas/ventas/views.py
import json  # <-- CAMBIO 1: Importar json
from django.shortcuts import render, redirect, get_object_or_404
from django.views.generic import ListView, CreateView, UpdateView
from django.urls import reverse_lazy
from django.contrib import messages
from django.http import HttpResponse
from django.template.loader import get_template
from django.db import transaction
from django.db.models import Prefetch, F, Sum, ExpressionWrapper, IntegerField
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.timezone import now
from xhtml2pdf import pisa
from datetime import timedelta

# --- Modelos ---
from .models import (
    Producto,
    Cliente,
    Venta,
    VentaItem,
    Receta,
    MateriasPrimas,
    LoteProducto
)

# --- Formularios ---
from .forms import (
    ClienteForm,
    VentaForm,
    VentaItemFormSet,
    MateriasPrimasDeltaForm
)

# --- Servicios ---
from .services import (
    calcular_rendimiento,
    consumir_insumos_y_agregar_stock,
    SABORES,
    descontar_por_lotes
)


def home(request):
    return render(request, "home.html")

# --- Productos ---

class ProductoListView(ListView):
    model = Producto
    template_name = "productos_list.html"
    context_object_name = "productos"

    def get_queryset(self):
        return (
            Producto.objects.all()
            .prefetch_related(
                Prefetch(
                    "lotes",
                    queryset=LoteProducto.objects.filter(cantidad__gt=0).order_by("fecha_caducidad", "id"),
                )
            )
        )

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["today"] = timezone.now().date()
        return ctx

# --- Clientes ---

class ClienteListView(ListView):
    model = Cliente
    template_name = "clientes_list.html"
    context_object_name = "clientes"


class ClienteCreateView(CreateView):
    model = Cliente
    form_class = ClienteForm
    template_name = "clientes_form.html"
    success_url = reverse_lazy("clientes_list")


class ClienteUpdateView(UpdateView):
    model = Cliente
    form_class = ClienteForm
    template_name = "clientes_form.html"
    success_url = reverse_lazy("clientes_list")

# --- Ventas ---

class VentaListView(ListView):
    model = Venta
    template_name = "ventas_list.html"
    context_object_name = "ventas"
    ordering = ["-id"]

def ventas_list(request):
    qs = Venta.objects.select_related("cliente").prefetch_related("items__producto").order_by("-fecha", "-id")

    desde_str = request.GET.get("desde") or ""
    hasta_str = request.GET.get("hasta") or ""
    d = parse_date(desde_str)
    h = parse_date(hasta_str)
    if d:
        qs = qs.filter(fecha__gte=d)
    if h:
        qs = qs.filter(fecha__lte=h)

    subtotal_expr = ExpressionWrapper(F("items__precio_unitario") * F("items__cantidad"), output_field=IntegerField())
    qs = qs.annotate(total_calc=Sum(subtotal_expr))
    total_periodo = sum((v.total_calc or 0) for v in qs)

    return render(request, "ventas_list.html", {
        "ventas": qs,
        "desde": desde_str,
        "hasta": hasta_str,
        "total": total_periodo,
    })


def venta_create(request):
    venta = Venta()
    prefix = "items"

    # --- CAMBIO 2: Preparar el JSON de productos para el JavaScript ---
    # El JS del template necesita esto para construir los <select>
    productos_qs = Producto.objects.filter(stock__gt=0).order_by("nombre").values(
        'id', 'nombre', 'stock', 'precio_clp'
    )
    productos_json = json.dumps(list(productos_qs))
    # -----------------------------------------------------------------

    def ctx(vform, formset):
        return {
            "vform": vform,
            "formset": formset,
            "prefix": prefix,
            "productos": productos_json  # <-- CAMBIO 2 (continuación)
        }

    if request.method == "POST":
        vform = VentaForm(request.POST, instance=venta)
        formset = VentaItemFormSet(request.POST, instance=venta, prefix=prefix)
    else:
        vform = VentaForm(instance=venta)
        formset = VentaItemFormSet(instance=venta, prefix=prefix)

    # Asegura queryset en TODOS los forms del formset (para validación backend)
    qs_prod_backend = Producto.objects.filter(stock__gt=0).order_by("sabor", "formato", "nombre")
    for f in formset.forms:
        if "producto" in f.fields:
            f.fields["producto"].queryset = qs_prod_backend
            f.fields["producto"].empty_label = "— seleccione —"

    # Si es GET, renderiza y listo
    if request.method != "POST":
        return render(request, "ventas_form.html", ctx(vform, formset))

    # POST
    if not (vform.is_valid() and formset.is_valid()):
        return render(request, "ventas_form.html", ctx(vform, formset))

    try:
        with transaction.atomic():
            venta = vform.save(commit=False)
            items = formset.save(commit=False)

            for it in items:
                it.precio_unitario = it.producto.precio_clp
                if it.cantidad > it.producto.stock:
                    messages.error(request, f"Stock insuficiente para {it.producto} (stock {it.producto.stock}).")
                    return render(request, "ventas_form.html", ctx(vform, formset))

            venta.save()

            for it in items:
                it.venta = venta
                it.save()
                descontar_por_lotes(it.producto, it.cantidad)

            for obj in formset.deleted_objects:
                obj.delete()

        messages.success(request, "Venta registrada correctamente")
        return redirect("ventas_list")

    except ValueError as e:
        messages.error(request, str(e))
        return render(request, "ventas_form.html", ctx(vform, formset))


# PDF DE BOLETA
def venta_pdf(request, pk):
    venta = get_object_or_404(
        Venta.objects.select_related("cliente").prefetch_related("items__producto"),
        pk=pk
    )

    items = []
    total = 0
    for it in venta.items.all():
        precio = it.precio_unitario or 0
        cant = it.cantidad or 0
        sub = precio * cant
        items.append({
            "nombre": it.producto.nombre,
            "cantidad": cant,
            "precio_unitario": precio,
            "subtotal": sub,
        })
        total += sub

    template = get_template("ventas_pdf.html")
    html = template.render({"venta": venta, "items": items, "total": total})

    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="boleta_{venta.id}.pdf"'
    pisa_status = pisa.CreatePDF(html, dest=response)
    if pisa_status.err:
        return HttpResponse("Error al generar PDF.", status=500)
    return response


# --- Recetas y Materias Primas ---
# (El resto de tus vistas van aquí... no necesitan cambios)

def recetas_view(request):
    recetas = Receta.objects.all().order_by("sabor")
    productos = Producto.objects.all()
    return render(request, "recetas.html", {"recetas": recetas, "productos": productos})


def materias_primas_view(request):
    mp = MateriasPrimas.objects.first()
    if not mp:
        mp = MateriasPrimas.objects.create()
    rend = calcular_rendimiento(mp)
    return render(request, "materias_primas.html", {"mp": mp, "rend": rend, "sabores": SABORES})


def materias_primas_editar(request):
    mp, _ = MateriasPrimas.objects.get_or_create(pk=1)

    if request.method == "POST":
        form = MateriasPrimasDeltaForm(request.POST)
        if form.is_valid():
            def apply_delta(attr_name, delta):
                actual = getattr(mp, attr_name, 0)
                delta = delta or 0
                nuevo = actual + delta
                return max(0, nuevo)

            campos = [
                "frascos_500", "frascos_1k",
                "azucar_kg", "agua_l",
                "fruta_frutilla_kg", "fruta_frambuesa_kg",
                "fruta_mora_kg", "fruta_damasco_kg", "fruta_arandano_kg"
            ]

            for campo in campos:
                mp.__setattr__(campo, apply_delta(campo, form.cleaned_data.get(f"{campo}_delta")))

            mp.save()
            messages.success(request, "Materia prima actualizada correctamente.")
            return redirect("materias_primas_editar")
        else:
            messages.error(request, "Por favor revisa los valores ingresados.")
    else:
        form = MateriasPrimasDeltaForm()

    return render(request, "materias_primas_edit.html", {"mp": mp, "form": form})


def calcular_produccion_view(request):
    mp = MateriasPrimas.objects.first()
    if not mp:
        messages.error(request, "No hay registro de materias primas.")
        return redirect("materias_primas")

    rend = calcular_rendimiento(mp)

    if request.method == "POST":
        def safe_int(v, default=0):
            try:
                return int(v)
            except (TypeError, ValueError):
                return default

        fecha_cad = (now().date() + timedelta(days=30*9))

        try:
            with transaction.atomic():
                for sabor, caps in rend.items():
                    max500 = int(caps.producibles_500 or 0)
                    max1k  = int(caps.producibles_1k  or 0)

                    q500 = safe_int(request.POST.get(f"{sabor}_500"), 0)
                    q1k  = safe_int(request.POST.get(f"{sabor}_1k"),  0)

                    q500 = max(0, min(q500, max500))
                    q1k  = max(0, min(q1k,  max1k))

                    if q500 == 0 and q1k == 0:
                        continue

                    if q500 > 0:
                        p500 = Producto.objects.get(sabor=sabor, formato="500g")
                        LoteProducto.objects.create(
                            producto=p500, cantidad=q500, fecha_caducidad=fecha_cad
                        )
                        p500.stock = p500.lotes.aggregate(t=Sum("cantidad"))["t"] or 0
                        p500.save(update_fields=["stock"])

                    if q1k > 0:
                        p1k = Producto.objects.get(sabor=sabor, formato="1kg")
                        LoteProducto.objects.create(
                            producto=p1k, cantidad=q1k, fecha_caducidad=fecha_cad
                        )
                        p1k.stock = p1k.lotes.aggregate(t=Sum("cantidad"))["t"] or 0
                        p1k.save(update_fields=["stock"])

            messages.success(request, "Producción agregada al inventario.")
            return redirect("productos_list")

        except Exception as e:
            messages.error(request, f"Error al agregar producción: {e}")

    return render(request, "materias_primas.html", {"mp": mp, "rend": rend})


# mermeladas/ventas/views.py
# ... (tus otras importaciones) ...
from .services import reponer_stock  # <-- ¡Importa la nueva función!



def venta_delete_view(request, pk):
    """
    Vista para eliminar una Venta y reponer el stock.
    Muestra una página de confirmación en GET.
    Ejecuta la lógica en POST.
    """
    # Usamos prefetch_related para cargar los items y sus productos de una vez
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
                venta_id = venta.id  # Guardamos el ID para el mensaje
                venta.delete()

            messages.success(request, f"Venta N° {venta_id} eliminada. El stock ha sido repuesto.")

        except Exception as e:
            messages.error(request, f"Error al eliminar la venta: {e}")

        # Redirige de vuelta a la lista de ventas
        return redirect("ventas_list")

    # Si es GET, muestra la página de confirmación
    return render(request, "ventas_confirm_delete.html", {
        "venta": venta
    })

