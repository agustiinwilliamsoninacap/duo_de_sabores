# mermeladas/ventas/management/commands/sync_stock_from_lotes.py
from django.core.management.base import BaseCommand
from django.db import models
from mermeladas.ventas.models import Producto

class Command(BaseCommand):
    help = "Sincroniza Producto.stock con la suma de lotes (cantidad>0)."
    def handle(self, *args, **kwargs):
        fixed = 0
        for p in Producto.objects.all():
            total = p.lotes.filter(cantidad__gt=0).aggregate(s=models.Sum("cantidad"))["s"] or 0
            if p.stock != total:
                old = p.stock
                p.stock = total
                p.save(update_fields=["stock"])
                self.stdout.write(f"[FIX] {p} {old} -> {total}")
                fixed += 1
        self.stdout.write(self.style.SUCCESS(f"Ajustados: {fixed}"))
