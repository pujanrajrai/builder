import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth import get_user_model
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from . import security, services
from .forms import LoginForm, OTPForm

PENDING = "portal_pending_auth"
GENERIC_ERROR = "Invalid email or password."
DELIVERY_ERROR = "We couldn't send your sign-in code right now. Please try again in a few minutes."
LOCKED_ERROR = "Too many failed attempts. Please try again later."


def _blocked_response(request, block):
    return render(request, "portal/blocked.html", {"block": block}, status=403)


def _pending(request):
    data = request.session.get(PENDING)
    if not data or time.time() - data["ts"] > security.conf("OTP_TTL_SECONDS") + 60:
        request.session.pop(PENDING, None)
        return None
    return data


@never_cache
@require_http_methods(["GET", "POST"])
def login_view(request):
    if request.user.is_authenticated and request.user.is_superuser:
        return redirect("portal:dashboard")

    form = LoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"].strip().lower()

        if security.account_locked(email):
            security.record_attempt(request, email, "password", success=False)
            form.add_error(None, LOCKED_ERROR)
            return render(request, "portal/login.html", {"form": form}, status=429)

        user = authenticate(request, username=email, password=form.cleaned_data["password"])
        if user is None or not user.is_superuser or not user.is_active:
            block = security.record_attempt(request, email, "password", success=False)
            if block:
                return _blocked_response(request, block)
            form.add_error(None, GENERIC_ERROR)
            return render(request, "portal/login.html", {"form": form}, status=401)

        security.record_attempt(request, email, "password", success=True)
        try:
            challenge = services.issue_otp(request, user)
        except services.OTPThrottled as exc:
            form.add_error(None, f"A code was sent recently. Try again in {exc.wait_seconds} seconds.")
            return render(request, "portal/login.html", {"form": form}, status=429)
        except services.OTPDeliveryFailed:
            form.add_error(None, DELIVERY_ERROR)
            return render(request, "portal/login.html", {"form": form}, status=503)

        request.session.cycle_key()  # no session fixation across the auth boundary
        request.session[PENDING] = {"user_id": user.pk, "challenge_id": challenge.pk, "ts": time.time()}
        return redirect("portal:verify")

    return render(request, "portal/login.html", {"form": form})


@never_cache
@require_http_methods(["GET", "POST"])
def verify_view(request):
    pending = _pending(request)
    if not pending:
        messages.error(request, "Your sign-in session expired. Please sign in again.")
        return redirect("portal:login")

    user = get_user_model().objects.filter(pk=pending["user_id"], is_active=True, is_superuser=True).first()
    if user is None:
        request.session.pop(PENDING, None)
        return redirect("portal:login")

    form = OTPForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        status, _ = services.verify_otp(pending["challenge_id"], form.cleaned_data["code"])
        if status == "ok":
            security.record_attempt(request, user.email, "otp", success=True)
            request.session.pop(PENDING, None)
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            request.session.set_expiry(settings.PORTAL_SESSION_AGE)
            return redirect("portal:dashboard")

        block = security.record_attempt(request, user.email, "otp", success=False)
        if block:
            request.session.pop(PENDING, None)
            return _blocked_response(request, block)
        if status in ("exhausted", "expired"):
            request.session.pop(PENDING, None)
            messages.error(request, "That code is no longer valid. Please sign in again.")
            return redirect("portal:login")
        form.add_error("code", "Incorrect code.")
        return render(request, "portal/verify.html", {"form": form, "email": user.email}, status=401)

    return render(request, "portal/verify.html", {"form": form, "email": user.email})


@never_cache
@require_POST
def resend_view(request):
    pending = _pending(request)
    if not pending:
        return redirect("portal:login")
    user = get_user_model().objects.filter(pk=pending["user_id"], is_active=True, is_superuser=True).first()
    if user is None:
        return redirect("portal:login")
    try:
        challenge = services.issue_otp(request, user)
    except services.OTPThrottled as exc:
        messages.error(request, f"Please wait {exc.wait_seconds} seconds before requesting another code.")
        return redirect("portal:verify")
    except services.OTPDeliveryFailed:
        messages.error(request, DELIVERY_ERROR)
        return redirect("portal:verify")
    pending.update(challenge_id=challenge.pk, ts=time.time())
    request.session[PENDING] = pending
    messages.success(request, "A new code has been sent.")
    return redirect("portal:verify")


@require_POST
def logout_view(request):
    logout(request)
    return redirect("portal:login")


def admin_login_redirect(request, extra_context=None):
    """Replaces django.contrib.admin's login so the OTP step can't be bypassed."""
    if request.user.is_authenticated and request.user.is_superuser:
        from django.utils.http import url_has_allowed_host_and_scheme

        nxt = request.GET.get("next", "")
        if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
            return redirect(nxt)
        return redirect("admin:index")
    return redirect("portal:login")
