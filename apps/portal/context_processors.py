from django.conf import settings


def portal(request):
    return {
        "CURRENCY": settings.PLATFORM_CURRENCY,
        "PLATFORM_DOMAIN": settings.PLATFORM_DOMAIN,
        "ADMIN_PATH": "/" + settings.ADMIN_URL,
    }
