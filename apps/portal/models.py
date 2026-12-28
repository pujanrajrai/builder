from django.db import models
from django.utils import timezone


class LoginAttempt(models.Model):
    """Audit log of every portal sign-in step; also the data source for throttling."""

    STAGE_PASSWORD = "password"
    STAGE_OTP = "otp"
    STAGE_SITE = "site"
    STAGES = [(STAGE_PASSWORD, "Password"), (STAGE_OTP, "OTP"), (STAGE_SITE, "Site admin")]

    # Portal: the email. Site admin: "<schema>:<email>" so locks stay per site.
    email = models.CharField(max_length=320, db_index=True)
    ip = models.GenericIPAddressField()
    stage = models.CharField(max_length=10, choices=STAGES)
    success = models.BooleanField(default=False)
    user_agent = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["ip", "created_at"]),
            models.Index(fields=["email", "created_at"]),
        ]

    def __str__(self):
        return f"{self.email} {self.stage} {'ok' if self.success else 'fail'} from {self.ip}"


class IPBlock(models.Model):
    ip = models.GenericIPAddressField(db_index=True)
    reason = models.CharField(max_length=200)
    blocked_until = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]

    @property
    def is_active(self):
        return self.blocked_until > timezone.now()

    def __str__(self):
        return f"{self.ip} until {self.blocked_until:%Y-%m-%d %H:%M}"


class OTPChallenge(models.Model):
    """A one-time code sent by email after a correct password. Stored hashed."""

    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="otp_challenges")
    code_hash = models.CharField(max_length=64)
    ip = models.GenericIPAddressField()
    attempts = models.PositiveSmallIntegerField(default=0)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    invalidated = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "created_at"])]

    @property
    def is_usable(self):
        return not self.invalidated and self.used_at is None and self.expires_at > timezone.now()


class ErrorLog(models.Model):
    """A server error (500) or a page problem on a site, kept so people can see and fix it
    (see errorlog.py). The same error again only bumps `count` and `last_seen`.

    Site admins see what broke and where (kind, page, message). The traceback is for the
    platform's super admins only (portal, `manage.py errors`)."""
    CRASH, PAGE = "crash", "page"
    KINDS = [(CRASH, "Server error"), (PAGE, "Page problem")]

    tenant = models.ForeignKey("tenants.Tenant", null=True, blank=True, on_delete=models.CASCADE, related_name="errors")
    fingerprint = models.CharField(max_length=64)
    kind = models.CharField(max_length=10, choices=KINDS, default=CRASH)
    method = models.CharField(max_length=10, blank=True)
    path = models.CharField(max_length=500, blank=True)
    error_type = models.CharField(max_length=200, blank=True)
    message = models.CharField(max_length=1000, blank=True)
    where = models.CharField(max_length=300, blank=True)  # the last line of platform code it went through
    traceback = models.TextField(blank=True)
    user = models.CharField(max_length=254, blank=True)
    count = models.PositiveIntegerField(default=1)
    first_seen = models.DateTimeField(default=timezone.now)
    last_seen = models.DateTimeField(default=timezone.now, db_index=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.CharField(max_length=254, blank=True)

    class Meta:
        ordering = ["-last_seen"]
        constraints = [models.UniqueConstraint(fields=["tenant", "fingerprint"], name="errorlog_unique_fingerprint",
                                              nulls_distinct=False)]
        indexes = [models.Index(fields=["tenant", "resolved_at", "-last_seen"])]

    def __str__(self):
        return f"{self.error_type}: {self.message[:60]}"

    @property
    def summary(self):
        """One line for people: what broke."""
        return f"{self.error_type}: {self.message}" if self.error_type else self.message


class SupportAccess(models.Model):
    """A site's admin lets the platform's support team into the site's admin, for a while
    (see support.py). Without an active one, nobody from the platform can get in."""
    tenant = models.ForeignKey("tenants.Tenant", on_delete=models.CASCADE, related_name="support_access")
    granted_by = models.CharField(max_length=254)
    granted_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.CharField(max_length=254, blank=True)

    class Meta:
        ordering = ["-granted_at"]

    def __str__(self):
        return f"{self.tenant_id} until {self.expires_at:%Y-%m-%d %H:%M}"

    @property
    def active(self):
        return self.revoked_at is None and self.expires_at > timezone.now()


class SupportVisit(models.Model):
    """One time a super admin opened a site's admin through support access. Its one-time
    ticket (hashed) carries the super admin from the portal to the site's own domain."""
    tenant = models.ForeignKey("tenants.Tenant", on_delete=models.CASCADE, related_name="support_visits")
    access = models.ForeignKey(SupportAccess, on_delete=models.CASCADE, related_name="visits")
    staff_email = models.CharField(max_length=254)
    ticket_hash = models.CharField(max_length=64, unique=True)
    ticket_expires_at = models.DateTimeField()
    ip = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    started_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
