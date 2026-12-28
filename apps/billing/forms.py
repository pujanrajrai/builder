from django import forms
from django.forms import inlineformset_factory

from .models import Plan, PlanItem


class PlanForm(forms.ModelForm):
    class Meta:
        model = Plan
        fields = ["name", "description", "price", "has_maintenance", "renewal_price", "discount_type", "discount_value",
                  "duration_value", "duration_unit", "renewal_duration_value", "renewal_duration_unit", "is_active"]
        labels = {"duration_value": "First term lasts", "duration_unit": "Unit",
                  "renewal_duration_value": "Maintenance billed every", "renewal_duration_unit": "Unit", "is_active": "Available for new sites",
                  "discount_value": "Discount", "discount_type": "Discount on first term"}
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "Business"}),
            "description": forms.Textarea(attrs={"rows": 2, "placeholder": "Who this plan is for, in one or two sentences."}),
            "price": forms.NumberInput(attrs={"step": "0.01", "min": "0", "data-price": True, "placeholder": "20000"}),
            "has_maintenance": forms.CheckboxInput(attrs={"data-has-maintenance": True}),
            "renewal_price": forms.NumberInput(attrs={"step": "0.01", "min": "0", "data-renewal": True, "placeholder": "10000"}),
            "discount_type": forms.Select(attrs={"data-discount-type": True}),
            "discount_value": forms.NumberInput(attrs={"step": "0.01", "min": "0", "data-discount-value": True}),
            "duration_value": forms.NumberInput(attrs={"min": "1", "data-first-value": True}),
            "duration_unit": forms.Select(attrs={"data-first-unit": True}),
            "renewal_duration_value": forms.NumberInput(attrs={"min": "1", "data-renew-value": True}),
            "renewal_duration_unit": forms.Select(attrs={"data-renew-unit": True}),
        }


    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk:  # show placeholders instead of "0" on a new plan
            self.initial.setdefault("renewal_price", None)


PlanItemFormSet = inlineformset_factory(
    Plan, PlanItem, fields=["text"], extra=0, can_delete=True, max_num=50,
    widgets={"text": forms.TextInput(attrs={"placeholder": "e.g. Up to 10 pages"})},
    labels={"text": "Item"},
)
