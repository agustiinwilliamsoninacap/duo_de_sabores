# mermeladas/ventas/forms.py
from django import forms
from django.forms import inlineformset_factory, DateInput
from .models import Cliente, Venta, VentaItem, Producto

# --- EXISTENTES (déjalos como los tengas) ------------------
class ClienteForm(forms.ModelForm):
    class Meta:
        model = Cliente
        fields = ["nombre", "telefono", "email"]

class VentaForm(forms.ModelForm):
    class Meta:
        model = Venta
        fields = ["cliente", "fecha"]
        widgets = {"fecha": DateInput(attrs={"type": "date", "class": "form-control"})}

class ProductoChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj: Producto) -> str:
        return f"{obj.nombre} — stock {obj.stock} — ${obj.precio_clp:,}"

class VentaItemForm(forms.ModelForm):
    producto = ProductoChoiceField(
        queryset=Producto.objects.none(),
        widget=forms.Select(attrs={"class": "form-select item-producto"}),
        label="Producto",
    )
    cantidad = forms.IntegerField(
        min_value=1,
        widget=forms.NumberInput(attrs={"class": "form-control item-cantidad", "value": 1}),
        label="Cantidad",
    )

    class Meta:
        model = VentaItem
        fields = ["producto", "cantidad"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        qs = Producto.objects.filter(stock__gt=0).order_by("sabor", "formato", "nombre")
        self.fields["producto"].queryset = qs
        self.fields["producto"].widget.choices = [
            (p.pk, f"{p.nombre} — stock {p.stock} — ${p.precio_clp:,}") for p in qs
        ]
        prod_id = self.initial.get("producto") or (self.data.get(self.add_prefix("producto")) if self.data else None)
        if prod_id:
            try:
                prod = qs.get(pk=int(prod_id))
                self.fields["cantidad"].widget.attrs["max"] = prod.stock
            except Exception:
                pass

    def clean(self):
        cleaned = super().clean()
        producto = cleaned.get("producto")
        cantidad = cleaned.get("cantidad") or 0
        if producto:
            if cantidad < 1:
                raise forms.ValidationError("La cantidad debe ser al menos 1.")
            if cantidad > producto.stock:
                raise forms.ValidationError(f"No hay stock suficiente para {producto} (stock {producto.stock}).")
        return cleaned

VentaItemFormSet = inlineformset_factory(
    Venta,
    VentaItem,
    form=VentaItemForm,
    extra=1,
    can_delete=True,
)

# --- NUEVO: Form para editar Materias Primas por deltas ----
class MateriasPrimasDeltaForm(forms.Form):
    """
    Usar valores positivos para sumar stock y negativos para restar.
    Los nombres de campos coinciden con tu template materias_primas_edit.html
    """
    # Frascos: enteros
    frascos_500_delta = forms.IntegerField(
        required=False, initial=0,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": 1})
    )
    frascos_1k_delta = forms.IntegerField(
        required=False, initial=0,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": 1})
    )

    # Insumos kg/L: 1 decimal
    azucar_kg_delta = forms.FloatField(
        required=False, initial=0,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": 0.1})
    )
    agua_l_delta = forms.FloatField(
        required=False, initial=0,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": 0.1})
    )

    fruta_frutilla_kg_delta = forms.FloatField(
        required=False, initial=0,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": 0.1})
    )
    fruta_frambuesa_kg_delta = forms.FloatField(
        required=False, initial=0,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": 0.1})
    )
    fruta_mora_kg_delta = forms.FloatField(
        required=False, initial=0,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": 0.1})
    )
    fruta_damasco_kg_delta = forms.FloatField(
        required=False, initial=0,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": 0.1})
    )
    fruta_arandano_kg_delta = forms.FloatField(
        required=False, initial=0,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": 0.1})
    )

    def cleaned_value(self, name, default=0):
        v = self.cleaned_data.get(name)
        return 0 if v is None else v
