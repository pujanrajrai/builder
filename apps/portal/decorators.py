from functools import wraps

from django.shortcuts import redirect


def superadmin_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        user = request.user
        if not (user.is_authenticated and user.is_active and user.is_superuser):
            return redirect("portal:login")
        return view(request, *args, **kwargs)

    return wrapper
