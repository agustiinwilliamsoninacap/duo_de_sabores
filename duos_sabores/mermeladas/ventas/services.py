from dataclasses import dataclass
from typing import Dict, Tuple
from .models import MateriasPrimas, Receta, Producto
from django.utils import timezone
from datetime import timedelta
from .models import MateriasPrimas, Receta, Producto, LoteProducto

import math


@dataclass
class Rendimiento:
    producibles_500: int
    producibles_1k: int


SABORES = ["frutilla", "frambuesa", "mora", "damasco", "arandano"]

FRUTA_FIELD = {
    "frutilla": "fruta_frutilla_kg",
    "frambuesa": "fruta_frambuesa_kg",
    "mora": "fruta_mora_kg",
    "damasco": "fruta_damasco_kg",
    "arandano": "fruta_arandano_kg",
}


def calcular_rendimiento(mp: MateriasPrimas) -> Dict[str, Rendimiento]:
    """Cuántos frascos de 500g y 1kg puedo fabricar por sabor."""
    recetas = {r.sabor: r for r in Receta.objects.all()}
    result: Dict[str, Rendimiento] = {}
    for sabor in SABORES:
        r = recetas[sabor]
        fruta = getattr(mp, FRUTA_FIELD[sabor])

        max_500_por_fruta = math.floor(fruta / r.fruta_kg_500)
        max_500_por_azucar = math.floor(mp.azucar_kg / r.azucar_kg_500) if r.azucar_kg_500 else 10**9
        max_500_por_agua = math.floor(mp.agua_l / r.agua_l_500) if r.agua_l_500 else 10**9
        max_500_por_frasco = mp.frascos_500
        producibles_500 = max(0, min(max_500_por_fruta, max_500_por_azucar, max_500_por_agua, max_500_por_frasco))

        max_1k_por_fruta = math.floor(fruta / r.fruta_kg_1k)
        max_1k_por_azucar = math.floor(mp.azucar_kg / r.azucar_kg_1k) if r.azucar_kg_1k else 10**9
        max_1k_por_agua = math.floor(mp.agua_l / r.agua_l_1k) if r.agua_l_1k else 10**9
        max_1k_por_frasco = mp.frascos_1k
        producibles_1k = max(0, min(max_1k_por_fruta, max_1k_por_azucar, max_1k_por_agua, max_1k_por_frasco))

        result[sabor] = Rendimiento(producibles_500, producibles_1k)
    return result


def consumir_insumos_y_agregar_stock(plan: Dict[str, Tuple[int, int]]):
    mp = MateriasPrimas.objects.first()
    if not mp:
        mp = MateriasPrimas.objects.create()

    recetas = {r.sabor: r for r in Receta.objects.all()}
    rend = calcular_rendimiento(mp)

    # 1) Verificación
    for sabor, (q500, q1k) in plan.items():
        if q500 > rend[sabor].producibles_500 or q1k > rend[sabor].producibles_1k:
            raise ValueError(f"No hay insumos suficientes para {sabor}")

    # 2) Consumir insumos y crear lotes + sumar stock
    hoy = timezone.now().date()
    cad = hoy + timedelta(days=270)

    for sabor, (q500, q1k) in plan.items():
        r = recetas[sabor]
        fruta_field = FRUTA_FIELD[sabor]

        # consumir insumos
        setattr(mp, fruta_field, getattr(mp, fruta_field) - q500 * r.fruta_kg_500 - q1k * r.fruta_kg_1k)
        mp.azucar_kg -= q500 * r.azucar_kg_500 + q1k * r.azucar_kg_1k
        mp.agua_l -= q500 * r.agua_l_500 + q1k * r.agua_l_1k
        mp.frascos_500 -= q500
        mp.frascos_1k -= q1k

        # productos
        p500 = Producto.objects.get(sabor=sabor, formato="500g")
        p1k = Producto.objects.get(sabor=sabor, formato="1kg")

        # crear lotes (si se produce algo)
        if q500 > 0:
            LoteProducto.objects.create(
                producto=p500,
                cantidad=q500,
                fecha_produccion=hoy,
                fecha_caducidad=cad,
            )
            p500.stock += q500
            p500.save()

        if q1k > 0:
            LoteProducto.objects.create(
                producto=p1k,
                cantidad=q1k,
                fecha_produccion=hoy,
                fecha_caducidad=cad,
            )
            p1k.stock += q1k
            p1k.save()

    mp.save()


from django.db import models

def descontar_por_lotes(producto, cantidad):
    if cantidad <= 0:
        return

    total_lotes = producto.lotes.filter(cantidad__gt=0)\
                    .aggregate(s=models.Sum("cantidad"))["s"] or 0
    if total_lotes < cantidad:
        # Este ValueError se captura en la vista para no hacer 500
        raise ValueError(f"Stock por lotes insuficiente para {producto}")

    restante = cantidad
    for lote in producto.lotes.filter(cantidad__gt=0).order_by("fecha_caducidad", "id"):
        if restante == 0:
            break
        take = min(lote.cantidad, restante)
        lote.cantidad -= take
        lote.save(update_fields=["cantidad"])
        restante -= take

    # mantener consistencia con stock global
    producto.stock = max(0, producto.stock - cantidad)
    producto.save(update_fields=["stock"])



from .models import LoteProducto, Producto
from django.db.models import Sum, F

def reponer_stock(producto: Producto, cantidad: int):
    if cantidad <= 0:
        return

    # Busca el lote con la fecha de vencimiento más lejana (el "más nuevo")
    lote = LoteProducto.objects.filter(producto=producto).order_by('-fecha_caducidad').first()

    if lote:
        # Si existe un lote, suma la cantidad
        lote.cantidad = F('cantidad') + cantidad
        lote.save(update_fields=['cantidad'])
    else:
        # Si no hay lotes para este producto (!), crea uno nuevo.
        # El modelo LoteProducto se encarga de poner la fecha de caducidad por defecto.
        LoteProducto.objects.create(producto=producto, cantidad=cantidad)

    # Finalmente, sincroniza el stock total del producto (igual que en descontar_por_lotes)
    stock_total = LoteProducto.objects.filter(producto=producto).aggregate(
        total=Sum('cantidad')
    )['total'] or 0

    producto.stock = stock_total
    producto.save(update_fields=['stock'])