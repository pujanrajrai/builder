from django.contrib import admin

from .models import Plan, PlanItem, Subscription


class PlanItemInline(admin.TabularInline):
    model = PlanItem
    extra = 0


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ("name", "price", "discount_type", "discount_value", "duration_value", "duration_unit", "is_active")
    inlines = [PlanItemInline]


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ("tenant", "plan_name", "starts_on", "ends_on", "final_price", "created_at")
    list_filter = ("plan",)
