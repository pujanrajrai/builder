from decimal import Decimal


def site_url(request, domain):
    """Link to a site domain using the scheme/port the admin is browsing on."""
    port = request.get_port()
    suffix = "" if port in ("80", "443") else f":{port}"
    return f"{request.scheme}://{domain}{suffix}"


def plans_payload(plans):
    """Data for the live plan summary in the site form (rendered via json_script)."""
    return {
        str(p.pk): {
            "name": p.name,
            "description": p.description,
            "price": str(p.price),
            "final": str(p.final_price),
            "discount": p.discount_label if p.discount_amount > Decimal(0) else "",
            "renewal": str(p.recurring_price),
            "maintenance": p.has_maintenance,
            "duration": p.duration_label,
            "per": p.per_label,
            "renewal_per": p.renewal_per_label,
            "renewal_duration": p.renewal_duration_label,
            "renewal_value": p._renewal_period[0],
            "renewal_unit": p._renewal_period[1],
            "value": p.duration_value,
            "unit": p.duration_unit,
            "items": [i.text for i in p.items.all()],
        }
        for p in plans
    }
