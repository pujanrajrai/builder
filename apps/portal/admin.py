from django.contrib import admin

from .models import IPBlock, LoginAttempt, OTPChallenge


@admin.register(LoginAttempt)
class LoginAttemptAdmin(admin.ModelAdmin):
    list_display = ("created_at", "email", "ip", "stage", "success")
    list_filter = ("stage", "success")
    search_fields = ("email", "ip")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(IPBlock)
class IPBlockAdmin(admin.ModelAdmin):
    list_display = ("ip", "reason", "blocked_until", "created_at")
    search_fields = ("ip",)


@admin.register(OTPChallenge)
class OTPChallengeAdmin(admin.ModelAdmin):
    list_display = ("user", "ip", "attempts", "created_at", "expires_at", "used_at", "invalidated")
    exclude = ("code_hash",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
