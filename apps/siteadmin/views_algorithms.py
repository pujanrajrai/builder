"""Algorithms: owner-written Python that reads and changes this site's data, run in the sandbox."""
import json

from django import forms
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from apps.sitebuilder.algorithms import SandboxUnavailable, execute
from apps.sitebuilder.models import Algorithm, SiteForm
from sandbox.policy import PolicyError, check

from .views import _ctx, site_login_required
from apps.portal.support import actor

MAX_CODE = 50_000

STARTER = '''# Runs when someone opens /run/{slug}/  (10 seconds at most).
# data["form-id"] is a form's entries; request has what the visitor sent.
#   data["blog-posts"].find(public=True, order="-created_at", limit=10)
#   data["blog-posts"].count(category=3)
#   data["contact-us"].create(name="…", email="…")
#   data["contact-us"].update(5, status="Done")
#   data["contact-us"].delete(5, 6)          # at most 10 at a time
# Whatever you put in `result` is sent back as JSON.

page = int(request["query"].get("page", 1))
posts = data["blog-posts"].find(public=True, order="-created_at", limit=10, offset=(page - 1) * 10)

result = {
    "posts": [{"id": p["id"], "title": p.get("title")} for p in posts],
}
'''


class AlgorithmForm(forms.ModelForm):
    slug = forms.CharField(max_length=120, label="Address")  # tidied into a slug below
    class Meta:
        model = Algorithm
        fields = ["name", "slug", "login_required", "is_active", "code"]
        labels = {"slug": "Address", "login_required": "Only signed-in admins can run it", "is_active": "On"}
        help_texts = {"slug": "Runs at /run/<address>/", "is_active": "Off: /run/… answers “not found”."}

    def clean_slug(self):
        s = slugify(self.cleaned_data["slug"])[:80]
        if not s:
            raise forms.ValidationError("Use letters, numbers and dashes.")
        return s

    def clean_code(self):
        code = self.cleaned_data.get("code") or ""
        if len(code) > MAX_CODE:
            raise forms.ValidationError(f"At most {MAX_CODE:,} characters.")
        try:
            check(code)  # only parses and inspects: nothing runs here
        except SyntaxError as e:
            raise forms.ValidationError(f"Line {e.lineno}: {e.msg}")
        except PolicyError as e:
            raise forms.ValidationError(f"Line {e.line}: {e}" if e.line else str(e))
        return code


@never_cache
@site_login_required
def algorithm_list(request):
    algos = list(Algorithm.objects.all())
    for a in algos:
        a.last = a.runs.first()
    return render(request, "sites/admin/algorithms/list.html", _ctx(request, nav="algorithms", algos=algos))


@never_cache
@site_login_required
@require_http_methods(["GET", "POST"])
def algorithm_edit(request, pk=None):
    obj = get_object_or_404(Algorithm, pk=pk) if pk else None
    if request.method == "POST":
        form = AlgorithmForm(request.POST, instance=obj)
        if form.is_valid():
            obj = form.save()
            messages.success(request, f"“{obj.name}” saved.")
            return redirect("siteadmin:algorithm_edit", pk=obj.pk)
    else:
        form = AlgorithmForm(instance=obj, initial=None if obj else {"code": STARTER.replace("{slug}", "my-algorithm"),
                                                                     "login_required": True, "is_active": True})
    forms_list = [{"slug": f.slug, "name": f.name,
                   "fields": [(x["key"], x.get("type", "text")) for x in f.active_fields]}
                  for f in SiteForm.objects.all()]
    return render(request, "sites/admin/algorithms/edit.html", _ctx(
        request, nav="algorithms", obj=obj, form=form, forms_list=forms_list,
        runs=obj.runs.all()[:8] if obj else [], url=f"/run/{obj.slug}/" if obj else ""))


@site_login_required
@require_POST
def algorithm_delete(request, pk):
    obj = get_object_or_404(Algorithm, pk=pk)
    obj.delete()
    messages.success(request, f"“{obj.name}” deleted. It can be restored from History.")
    return redirect("siteadmin:algorithms")


@site_login_required
@require_POST
def algorithm_test(request, pk):
    """Run the code in the editor (saved or not) as the owner. Dry run: changes are undone."""
    obj = get_object_or_404(Algorithm, pk=pk)
    code = request.POST.get("code", "")[:MAX_CODE]
    try:
        query = json.loads(request.POST.get("query") or "{}")
        body = json.loads(request.POST.get("body") or "null")
        if not isinstance(query, dict):
            raise ValueError
    except ValueError:
        return JsonResponse({"ok": False, "error": "Query must be a JSON object, body JSON."})
    keep = request.POST.get("keep") == "1"
    info = {"method": "POST" if body is not None else "GET", "query": {str(k): str(v) for k, v in query.items()},
            "body": body, "user": request.user.email, "logged_in": True, "test": True}
    try:
        out = execute(obj.slug, code, info, actor=actor(request), dry_run=not keep)
    except SandboxUnavailable as e:
        return JsonResponse({"ok": False, "error": str(e)})
    from apps.sitebuilder.models import AlgorithmRun

    AlgorithmRun.objects.create(algorithm=obj, ok=bool(out.get("ok")), error=(out.get("error") or "")[:500],
                                duration_ms=out.get("ms", 0), ops=out.get("ops", 0),
                                by=f"{actor(request)} (test)"[:120], batch=out.get("batch", ""))
    return JsonResponse(out)
