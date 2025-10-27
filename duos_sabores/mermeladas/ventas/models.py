from django.db import models
from django.core.validators import MinValueValidator
from django.utils import timezone
class Producto(models.Model):
    SABORES = [
        ("frutilla", "Frutilla"),
        ("frambuesa", "Frambuesa"),
        ("mora", "Mora"),
        ("damasco", "Damasco"),
        ("arandano", "Arándano"),
    ]
    FORMATOS = [
        ("500g", "500 g"),
        ("1kg", "1 kg"),
    ]

    nombre = models.CharField(max_length=120)
    sabor = models.CharField(max_length=20, choices=SABORES)
    formato = models.CharField(max_length=10, choices=FORMATOS)
    precio_clp = models.PositiveIntegerField()
    stock = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = ("sabor", "formato")
        ordering = ["sabor", "formato"]

    def __str__(self):
        return f"{self.nombre} {self.get_formato_display()} ({self.get_sabor_display()})"

    def proxima_caducidad(self):
        """
        Retorna la fecha de caducidad más próxima de los lotes
        disponibles (con cantidad > 0) de este producto.
        Retorna None si no hay lotes con stock.
        """
        # Asume que tienes un modelo 'Lote' relacionado con 'Producto'
        # a través de una ForeignKey y un related_name='lotes'.
        # Ej: lote = models.ForeignKey(Producto, related_name='lotes', ...)

        lote = self.lotes.filter(cantidad__gt=0).order_by("fecha_caducidad", "id").first()
        return lote.fecha_caducidad if lote else None




class Cliente(models.Model):
    nombre = models.CharField(max_length=120)
    telefono = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)

    def __str__(self):
        return self.nombre


class Venta(models.Model):
    cliente = models.ForeignKey(Cliente, on_delete=models.SET_NULL, null=True, blank=True)
    fecha = models.DateField(default=timezone.now)

    @property
    def total(self):
        return sum(i.subtotal for i in self.items.all())


class VentaItem(models.Model):
    venta = models.ForeignKey(Venta, related_name="items", on_delete=models.CASCADE)
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT)
    cantidad = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    precio_unitario = models.PositiveIntegerField()

    @property
    def subtotal(self):
        return self.cantidad * self.precio_unitario


class Receta(models.Model):
    sabor = models.CharField(max_length=20, choices=Producto.SABORES, unique=True)
    descripcion = models.TextField()
    # consumo por frasco según formato
    fruta_kg_500 = models.FloatField()
    azucar_kg_500 = models.FloatField()
    agua_l_500 = models.FloatField()
    fruta_kg_1k = models.FloatField()
    azucar_kg_1k = models.FloatField()
    agua_l_1k = models.FloatField()

    def __str__(self):
        return f"Receta {self.get_sabor_display()}"


class MateriasPrimas(models.Model):
    frascos_500 = models.PositiveIntegerField(default=0)
    frascos_1k = models.PositiveIntegerField(default=0)
    azucar_kg = models.FloatField(default=0)
    agua_l = models.FloatField(default=0)
    fruta_frutilla_kg = models.FloatField(default=0)
    fruta_frambuesa_kg = models.FloatField(default=0)
    fruta_mora_kg = models.FloatField(default=0)
    fruta_damasco_kg = models.FloatField(default=0)
    fruta_arandano_kg = models.FloatField(default=0)

    def __str__(self):
        return "Materias primas"

# --- LOTES POR PRODUCTO (caducidad) ---
from django.utils import timezone
from datetime import timedelta

class LoteProducto(models.Model):
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="lotes")
    cantidad = models.PositiveIntegerField(default=0)
    fecha_produccion = models.DateField(default=timezone.now)
    fecha_caducidad = models.DateField()

    class Meta:
        ordering = ["fecha_caducidad", "fecha_produccion", "id"]

    def save(self, *args, **kwargs):
        # Si no viene fecha_caducidad, por defecto +9 meses (~270 días)
        if not self.fecha_caducidad:
            self.fecha_caducidad = (self.fecha_produccion or timezone.now().date()) + timedelta(days=270)
        super().save(*args, **kwargs)

    @property
    def expirado(self):
        return timezone.now().date() > self.fecha_caducidad

    def __str__(self):
        return f"Lote {self.producto} x{self.cantidad} vence {self.fecha_caducidad}"
