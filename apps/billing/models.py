from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models

from .utils import add_duration

TWO_PLACES = Decimal("0.01")


class Plan(models.Model):
    UNIT_DAY, UNIT_MONTH, UNIT_YEAR = "day", "month", "year"
    DURATION_UNITS = [(UNIT_DAY, "Days"), (UNIT_MONTH, "Months"), (UNIT_YEAR, "Years")]
    DISCOUNT_NONE, DISCOUNT_PERCENT, DISCOUNT_FIXED = "none", "percent", "fixed"
    DISCOUNT_TYPES = [(DISCOUNT_NONE, "No discount"), (DISCOUNT_PERCENT, "Percentage"), (DISCOUNT_FIXED, "Fixed amount")]

    name = models.CharField(max_length=80, unique=True)
    description = models.TextField(blank=True)
    # First term: development + setup + the first period, e.g. Rs 20,000.
    price = models.DecimalField("First-term price", max_digits=12, decimal_places=2, validators=[MinValueValidator(0)],
                                help_text="Charged once when the site is registered. Includes development and setup.")
    has_maintenance = models.BooleanField(
        "Charge a maintenance fee after the first term", default=True,
        help_text="Off: every period simply repeats the first-term price and length.")
    # Every period after that: maintenance, e.g. Rs 10,000 per year.
    renewal_price = models.DecimalField(max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)],
                                        help_text="Maintenance fee charged for each period after the first.")
    discount_type = models.CharField(max_length=10, choices=DISCOUNT_TYPES, default=DISCOUNT_NONE)
    discount_value = models.DecimalField(max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    # First term length (e.g. 1 year) ...
    duration_value = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    duration_unit = models.CharField(max_length=10, choices=DURATION_UNITS, default=UNIT_YEAR)
    # ... and each maintenance period after it (e.g. every 1 month or 1 year).
    renewal_duration_value = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    renewal_duration_unit = models.CharField(max_length=10, choices=DURATION_UNITS, default=UNIT_YEAR)
    is_active = models.BooleanField(default=True, help_text="Inactive plans can't be chosen for new sites.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["price", "name"]

    def __str__(self):
        return self.name

    def clean(self):
        if self.discount_type == self.DISCOUNT_PERCENT and self.discount_value > 100:
            raise ValidationError({"discount_value": "A percentage discount can't exceed 100."})
        if self.discount_type == self.DISCOUNT_FIXED and self.price is not None and self.discount_value > self.price:
            raise ValidationError({"discount_value": "The discount can't be more than the price."})

    @property
    def discount_amount(self) -> Decimal:
        price = self.price or Decimal(0)
        if self.discount_type == self.DISCOUNT_PERCENT:
            return (price * self.discount_value / 100).quantize(TWO_PLACES, ROUND_HALF_UP)
        if self.discount_type == self.DISCOUNT_FIXED:
            return min(self.discount_value, price)
        return Decimal("0.00")

    @property
    def final_price(self) -> Decimal:
        return (self.price or Decimal(0)) - self.discount_amount

    @property
    def has_discount(self):
        return self.discount_amount > 0

    @property
    def discount_label(self):
        if self.discount_type == self.DISCOUNT_PERCENT:
            return f"{self.discount_value.normalize():f}% off"
        if self.discount_type == self.DISCOUNT_FIXED:
            return f"{self.discount_value:,.2f} off"
        return ""

    @staticmethod
    def _label(value, unit_display, per=False):
        unit = unit_display.lower()
        if value == 1:
            return unit[:-1] if per else f"1 {unit[:-1]}"
        return f"{value} {unit}"

    @property
    def duration_label(self):
        return self._label(self.duration_value, self.get_duration_unit_display())

    @property
    def per_label(self):
        """First term, as 'year' / '3 months': reads 'First year'."""
        return self._label(self.duration_value, self.get_duration_unit_display(), per=True)

    # --- what a renewal costs and how long it lasts (maintenance on or off) ---
    @property
    def recurring_price(self):
        return self.renewal_price if self.has_maintenance else self.price

    @property
    def _renewal_period(self):
        if self.has_maintenance:
            return self.renewal_duration_value, self.renewal_duration_unit
        return self.duration_value, self.duration_unit

    def _unit_display(self, unit):
        return dict(self.DURATION_UNITS)[unit]

    @property
    def renewal_duration_label(self):
        value, unit = self._renewal_period
        return self._label(value, self._unit_display(unit))

    @property
    def renewal_per_label(self):
        """Renewal period, as 'month' / 'year': reads 'Rs 1,000 / month'."""
        value, unit = self._renewal_period
        return self._label(value, self._unit_display(unit), per=True)

    def end_date(self, start, renewal=False):
        if renewal:
            return add_duration(start, *self._renewal_period)
        return add_duration(start, self.duration_value, self.duration_unit)


class PlanItem(models.Model):
    """One line in the plan's feature list, e.g. '10 pages' or 'Custom domain'."""

    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, related_name="items")
    text = models.CharField(max_length=200)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return self.text


class Subscription(models.Model):
    """A purchased plan period for a site. Prices are snapshotted so later plan
    edits never change what a client already paid."""

    KIND_INITIAL, KIND_RENEWAL = "initial", "renewal"
    KINDS = [(KIND_INITIAL, "First term"), (KIND_RENEWAL, "Renewal")]

    tenant = models.ForeignKey("tenants.Tenant", on_delete=models.CASCADE, related_name="subscriptions")
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="subscriptions")
    plan_name = models.CharField(max_length=80)
    kind = models.CharField(max_length=10, choices=KINDS, default=KIND_INITIAL,
                            help_text="First term = first-term price (development). Renewal = maintenance price.")
    starts_on = models.DateField()
    ends_on = models.DateField()
    price = models.DecimalField(max_digits=12, decimal_places=2)
    discount_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    final_price = models.DecimalField(max_digits=12, decimal_places=2)
    note = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    # A subscription is never edited. Changing plan cancels it and issues a new one.
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    cancel_reason = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.plan_name} {self.starts_on} → {self.ends_on}"

    @property
    def status(self):
        from django.utils import timezone

        if self.cancelled_at:
            return "cancelled"
        today = timezone.localdate()
        if today >= self.ends_on:
            return "ended"
        if today < self.starts_on:
            return "scheduled"
        return "active"

    @classmethod
    def for_plan(cls, tenant, plan, starts_on, kind=KIND_INITIAL, user=None, note=""):
        if kind == cls.KIND_INITIAL:
            price, discount, final = plan.price, plan.discount_amount, plan.final_price
        else:
            price, discount, final = plan.recurring_price, Decimal("0.00"), plan.recurring_price
        return cls(
            tenant=tenant, plan=plan, plan_name=plan.name, kind=kind, starts_on=starts_on,
            ends_on=plan.end_date(starts_on, renewal=kind == cls.KIND_RENEWAL), price=price, discount_amount=discount, final_price=final,
            created_by=user, note=note,
        )
