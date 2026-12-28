from django.contrib import messages
from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from apps.billing.forms import PlanForm, PlanItemFormSet
from apps.billing.models import Plan

from .decorators import superadmin_required


@never_cache
@superadmin_required
def plan_list(request):
    plans = Plan.objects.prefetch_related("items").annotate(site_count=Count("sites", distinct=True),
                                                            sub_count=Count("subscriptions", distinct=True))
    return render(request, "portal/plans/list.html", {"nav": "plans", "plans": plans})


def _save_plan(request, plan=None):
    form = PlanForm(request.POST or None, instance=plan)
    items = PlanItemFormSet(request.POST or None, instance=plan or Plan(), prefix="items")
    if request.method == "POST" and form.is_valid() and items.is_valid():
        with transaction.atomic():
            saved = form.save()
            items.instance = saved
            objs = items.save(commit=False)
            for obj in items.deleted_objects:
                obj.delete()
            order = [f for f in items.ordered_forms] if items.can_order else items.forms
            position = {id(f.instance): i for i, f in enumerate(order)}
            for obj in objs:
                obj.plan = saved
                obj.sort_order = position.get(id(obj), 0)
                obj.save()
            # keep order for unchanged rows too
            for i, f in enumerate(items.forms):
                if f.instance.pk and f not in items.deleted_forms and f.instance.sort_order != i:
                    f.instance.sort_order = i
                    f.instance.save(update_fields=["sort_order"])
        messages.success(request, f"Plan “{saved.name}” saved.")
        return redirect("portal:plan_list")
    return render(request, "portal/plans/form.html", {"nav": "plans", "form": form, "items": items, "plan": plan})


@never_cache
@superadmin_required
def plan_create(request):
    return _save_plan(request)


@never_cache
@superadmin_required
def plan_edit(request, pk):
    return _save_plan(request, get_object_or_404(Plan, pk=pk))


@require_POST
@superadmin_required
def plan_toggle(request, pk):
    plan = get_object_or_404(Plan, pk=pk)
    plan.is_active = not plan.is_active
    plan.save(update_fields=["is_active"])
    messages.success(request, f"“{plan.name}” is now {'available' if plan.is_active else 'hidden'} for new sites.")
    return redirect("portal:plan_list")


@require_POST
@superadmin_required
def plan_delete(request, pk):
    plan = get_object_or_404(Plan, pk=pk)
    if plan.subscriptions.exists():
        messages.error(request, f"“{plan.name}” has been used by sites, so it can't be deleted. Deactivate it instead.")
    else:
        plan.delete()
        messages.success(request, f"Plan “{plan.name}” deleted.")
    return redirect("portal:plan_list")
