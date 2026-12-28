from django.db import connection
from django.http import JsonResponse
from django.shortcuts import render


def health(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok", "schema": request.tenant.schema_name})


def landing(request):
    """Platform marketing page (public schema)."""
    return render(request, "landing.html")


def site_context(request):
    name = request.tenant.name
    words = [w for w in name.split() if w[:1].isalnum()]
    initials = "".join(w[0] for w in words[:2]).upper() or name[:1].upper()
    return {"site_name": name, "initials": initials, "host": request.get_host().split(":")[0]}
