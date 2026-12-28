"""History: every change to entries, forms, pages, components and algorithms, with Undo."""
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from apps.sitebuilder.history import UndoError, undo_batch, undo_one
from apps.sitebuilder.models import ChangeLog, SiteForm

from .views import _ctx, site_login_required
from apps.portal.support import actor


@never_cache
@site_login_required
def history_list(request):
    qs = ChangeLog.objects.all()
    model, action, q, batch = (request.GET.get(k, "").strip() for k in ("model", "action", "q", "batch"))
    if model in dict(ChangeLog.MODELS):
        qs = qs.filter(model=model)
    if action in dict(ChangeLog.ACTIONS):
        qs = qs.filter(action=action)
    if batch:
        qs = qs.filter(batch=batch[:32])
    if q:
        qs = qs.filter(Q(label__icontains=q) | Q(actor__icontains=q))
    obj_filter = request.GET.get("object", "")
    if model and obj_filter.isdigit():
        qs = qs.filter(object_id=int(obj_filter))
    page = Paginator(qs, 50).get_page(request.GET.get("page"))
    sizes = dict(ChangeLog.objects.filter(batch__in=[c.batch for c in page]).values_list("batch").annotate(n=Count("id")))
    for c in page:
        c.batch_size = sizes.get(c.batch, 1)
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "sites/admin/history/list.html", _ctx(
        request, nav="history", page=page, model=model, action=action, q=q, batch=batch,
        models=ChangeLog.MODELS, actions=ChangeLog.ACTIONS, keep=params.urlencode(),
        filtered=bool(model or action or q or batch)))


def _entry_rows(log):
    """Entry changes as labelled rows: field, before, after."""
    data_b = (log.before or {}).get("data") or {}
    data_a = (log.after or {}).get("data") or {}
    form_id = (log.before or log.after or {}).get("form_id")
    form = SiteForm.objects.filter(pk=form_id).first()
    labels = {f["key"]: f["label"] for f in (form.fields if form else [])}
    rows = []
    for k in list(labels) + [k for k in sorted(set(data_b) | set(data_a)) if k not in labels]:
        if k not in data_b and k not in data_a:
            continue
        b, a = data_b.get(k), data_a.get(k)
        rows.append({"label": labels.get(k, k), "before": b, "after": a, "changed": b != a})
    pb, pa = (log.before or {}).get("is_published"), (log.after or {}).get("is_published")
    if pb is not None or pa is not None:
        rows.append({"label": "Public", "before": pb, "after": pa, "changed": pb != pa})
    return form, rows


@never_cache
@site_login_required
def history_detail(request, pk):
    log = get_object_or_404(ChangeLog, pk=pk)
    form, rows = (None, [])
    if log.model == "entry":
        form, rows = _entry_rows(log)
    else:
        keys = sorted(set(log.before or {}) | set(log.after or {}))
        rows = [{"label": k, "before": (log.before or {}).get(k), "after": (log.after or {}).get(k),
                 "changed": (log.before or {}).get(k) != (log.after or {}).get(k)} for k in keys
                if k not in ("id",)]
    in_batch = ChangeLog.objects.filter(batch=log.batch).count()
    pending = ChangeLog.objects.filter(batch=log.batch, undone_at__isnull=True).count()
    return render(request, "sites/admin/history/detail.html", _ctx(
        request, nav="history", log=log, rows=rows, form=form, in_batch=in_batch, pending=pending,
        code_fields={"code", "html", "css", "js", "draft_html", "draft_css", "draft_js"}))


@site_login_required
@require_POST
def history_undo(request, pk):
    from .devmode import developer_on

    log = get_object_or_404(ChangeLog, pk=pk)
    if not developer_on(request):  # off: only data changes can be undone, never design
        models = {log.model} if not request.POST.get("all") else set(
            ChangeLog.objects.filter(batch=log.batch).values_list("model", flat=True)) if log.batch else {log.model}
        if models - {"entry"}:
            messages.error(request, "Developer mode is off: only changes to entries can be undone.")
            return redirect("siteadmin:history_detail", pk=log.pk)
    try:
        if request.POST.get("all"):
            n = undo_batch(log.batch, actor(request))
            messages.success(request, f"Undone: {n} change{'s' if n != 1 else ''}.")
        else:
            undo_one(log, actor(request))
            messages.success(request, "Undone.")
    except UndoError as e:
        messages.error(request, f"Can't undo: {e}")
    return redirect("siteadmin:history_detail", pk=log.pk)
