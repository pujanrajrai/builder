"""Shared pieces of the dashboard builder (see dashpages.py):

* icons      – the built-in icon set: <x-icon name="truck"> in dashboard code, {% admin_icon %} in the admin
* SCREENS    – the built-in admin screens (used when old menus become starter code)
* palettes   – colours, for starter code and the letter favicon
* the bridge – window.admin inside sealed frames (dashboard pages, HTML widgets); answered by
               static/js/adminbridge.js and checked + limited on the server (adminapi.py)"""
import re

# ---------------------------------------------------------------- icons (24×24, stroke)
ICONS = {
    "dashboard": '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
    "grid": '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    "home": '<path d="M3 11 12 4l9 7"/><path d="M5 10v10h14V10"/><path d="M10 20v-6h4v6"/>',
    "pages": '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6"/>',
    "file-text": '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6M8 13h8M8 17h6"/>',
    "components": '<path d="m12 2 9 5-9 5-9-5z"/><path d="m3 12 9 5 9-5"/><path d="m3 17 9 5 9-5"/>',
    "files": '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-5-5L5 21"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "ai": '<path d="M12 3l1.9 4.6L18.5 9.5l-4.6 1.9L12 16l-1.9-4.6L5.5 9.5l4.6-1.9z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/>',
    "data": '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
    "forms": '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/>',
    "history": '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5M12 7v5l3 2"/>',
    "code": '<path d="m8 8-5 4 5 4M16 8l5 4-5 4M14 4l-4 16"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    "lock": '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    "key": '<circle cx="8" cy="15" r="4"/><path d="m11 12 9-9M17 6l3 3M15 8l2 2"/>',
    "shield": '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
    "external": '<path d="M14 4h6v6M10 14 20 4M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    "logout": '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>',
    "users": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14a6.5 6.5 0 0 1 3.5 6"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    "inbox": '<path d="M3 13h5l2 3h4l2-3h5"/><path d="M5 5h14l2 8v6a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-6z"/>',
    "mail": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
    "message": '<path d="M21 12a8 8 0 0 1-11.8 7L4 20l1.1-4.4A8 8 0 1 1 21 12z"/>',
    "phone": '<path d="M5 3h4l2 5-2.5 1.5a11 11 0 0 0 6 6L16 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 5a2 2 0 0 1 2-2"/>',
    "bell": '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10 21a2 2 0 0 0 4 0"/>',
    "megaphone": '<path d="M3 11v2a1 1 0 0 0 1 1h3l9 5V5L7 10H4a1 1 0 0 0-1 1z"/><path d="M19 9a3 3 0 0 1 0 6M8 14l1 6h3l-1-5"/>',
    "chart": '<path d="M4 20V4M4 20h16"/><rect x="7" y="12" width="3" height="5" rx=".5"/><rect x="12" y="8" width="3" height="9" rx=".5"/><rect x="17" y="5" width="3" height="12" rx=".5"/>',
    "trend": '<path d="m3 17 6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
    "pie": '<path d="M21 12A9 9 0 1 1 12 3v9z"/><path d="M15 3.5A9 9 0 0 1 20.5 9H15z"/>',
    "activity": '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
    "calendar": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "check": '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="m8 12 3 3 5-6"/>',
    "list": '<path d="M9 6h12M9 12h12M9 18h12"/><circle cx="4.5" cy="6" r="1"/><circle cx="4.5" cy="12" r="1"/><circle cx="4.5" cy="18" r="1"/>',
    "board": '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 3v18M15 3v18"/><path d="M5.5 7h1.5M11 7h2M17 7h1.5M11 11h2"/>',
    "clipboard": '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4h6v3H9zM9 12h6M9 16h4"/>',
    "box": '<path d="m12 3 8 4.5v9L12 21l-8-4.5v-9z"/><path d="m4 7.5 8 4.5 8-4.5M12 12v9"/>',
    "truck": '<path d="M3 6h11v10H3z"/><path d="M14 9h4l3 3v4h-7"/><circle cx="7" cy="17.5" r="2"/><circle cx="17" cy="17.5" r="2"/>',
    "map-pin": '<path d="M12 21s7-6.2 7-12a7 7 0 0 0-14 0c0 5.8 7 12 7 12z"/><circle cx="12" cy="9" r="2.5"/>',
    "map": '<path d="m3 6 6-2 6 2 6-2v14l-6 2-6-2-6 2z"/><path d="M9 4v14M15 6v14"/>',
    "cart": '<circle cx="9" cy="20" r="1.5"/><circle cx="18" cy="20" r="1.5"/><path d="M2 3h3l2.5 12h11.5l2-8H6.5"/>',
    "store": '<path d="M4 10v10h16V10"/><path d="M3 4h18l-1.5 6a2.5 2.5 0 0 1-5 0 2.5 2.5 0 0 1-5 0 2.5 2.5 0 0 1-5 0z"/><path d="M10 20v-5h4v5"/>',
    "tag": '<path d="M3 12V4a1 1 0 0 1 1-1h8l9 9-9 9z"/><circle cx="8" cy="8" r="1.5"/>',
    "receipt": '<path d="M5 3h14v18l-3-2-2 2-2-2-2 2-2-2-3 2z"/><path d="M9 8h6M9 12h6"/>',
    "wallet": '<path d="M3 7a2 2 0 0 1 2-2h13v4"/><path d="M3 7v11a2 2 0 0 0 2 2h15V9H5a2 2 0 0 1-2-2"/><circle cx="16" cy="14.5" r="1.2"/>',
    "money": '<rect x="2.5" y="6" width="19" height="12" rx="2"/><circle cx="12" cy="12" r="2.5"/><path d="M6 9.5v5M18 9.5v5"/>',
    "briefcase": '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 13h18"/>',
    "building": '<rect x="5" y="3" width="14" height="18" rx="1"/><path d="M9 7h2M13 7h2M9 11h2M13 11h2M9 15h2M13 15h2M10 21v-3h4v3"/>',
    "book": '<path d="M4 4.5A1.5 1.5 0 0 1 5.5 3H20v15H5.5A1.5 1.5 0 0 0 4 19.5z"/><path d="M4 19.5A1.5 1.5 0 0 0 5.5 21H20v-3"/>',
    "school": '<path d="m2 9 10-5 10 5-10 5z"/><path d="M6 11v5c3 2.5 9 2.5 12 0v-5M22 9v6"/>',
    "heart": '<path d="M12 20s-8-4.7-8-10.5A4.5 4.5 0 0 1 12 6a4.5 4.5 0 0 1 8 3.5C20 15.3 12 20 12 20z"/>',
    "star": '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/>',
    "award": '<circle cx="12" cy="9" r="6"/><path d="m8.5 14-1.5 7 5-3 5 3-1.5-7"/>',
    "gift": '<rect x="3" y="8" width="18" height="5" rx="1"/><path d="M5 13v8h14v-8M12 8v13M12 8S10.5 3 8 4s-.5 4 4 4zm0 0s1.5-5 4-4 .5 4-4 4"/>',
    "ticket": '<path d="M3 8a2 2 0 0 0 0 4v4a1 1 0 0 0 1 1h16a1 1 0 0 0 1-1v-4a2 2 0 0 1 0-4V5a1 1 0 0 0-1-1H4a1 1 0 0 0-1 1z" transform="translate(0 1.5)"/><path d="M14 5.5v13" stroke-dasharray="2 2"/>',
    "flag": '<path d="M5 21V4M5 4h12l-2 4 2 4H5"/>',
    "zap": '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 0 1-4 0v-.1A1.7 1.7 0 0 0 9 19.4a1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 0 1 0-4h.1A1.7 1.7 0 0 0 4.6 9a1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 0 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 0 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
    "palette": '<path d="M12 3a9 9 0 0 0 0 18c1.1 0 1.7-.8 1.7-1.7 0-.5-.2-.9-.5-1.2-.3-.3-.4-.7-.4-1.1 0-.9.7-1.7 1.7-1.7H16a5 5 0 0 0 5-5c0-4-4-7.3-9-7.3z"/><circle cx="7.5" cy="11" r="1"/><circle cx="10" cy="7" r="1"/><circle cx="15" cy="7.5" r="1"/>',
    "layout": '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M9 9v12"/>',
    "menu": '<path d="M4 6h16M4 12h16M4 18h16"/>',
    "eye": '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    "plus": '<circle cx="12" cy="12" r="9"/><path d="M12 8v8M8 12h8"/>',
    "camera": '<path d="M3 8a2 2 0 0 1 2-2h2l2-2h6l2 2h2a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><circle cx="12" cy="13" r="3.5"/>',
    "video": '<rect x="3" y="6" width="13" height="12" rx="2"/><path d="m16 10 5-3v10l-5-3"/>',
    "plane": '<path d="M10.5 13.5 3 11l1.5-1.5 8 1 4-4.5c1-1 3-1.5 3.5-1s0 2.5-1 3.5L14.5 13l1 8L14 22.5 11.5 15l-3 3v3L7 22.5l-1.5-4L1.5 17 3 15.5h3z"/>',
    "bed": '<path d="M3 18V6M3 13h18v5M21 13v-2a3 3 0 0 0-3-3h-7v5"/><circle cx="7" cy="10" r="2"/>',
    "coffee": '<path d="M4 8h13v6a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5z"/><path d="M17 10h1.5a2.5 2.5 0 0 1 0 5H17M8 3v2M12 3v2"/>',
    "food": '<path d="M7 3v8M5 3v5a2 2 0 0 0 4 0V3M7 11v10"/><path d="M17 21V3c-2 0-3.5 2.5-3.5 6S15 13 17 13"/>',
    "tooth": '<path d="M12 5c-1.5-1.3-3-2-4.5-2C5 3 4 5 4 7.5c0 3 1.5 5 2 8 .4 2.5 1 5.5 2.5 5.5s1.5-4.5 3.5-4.5 2 4.5 3.5 4.5 2.1-3 2.5-5.5c.5-3 2-5 2-8C20 5 19 3 16.5 3 15 3 13.5 3.7 12 5z"/>',
    "dumbbell": '<path d="M6 7v10M18 7v10M3 9.5v5M21 9.5v5M6 12h12"/>',
    "mountain": '<path d="m3 20 6.5-11 4 6 2-3L21 20z"/><path d="m9.5 9 1.5 2.5 1.5-1"/>',
    "wrench": '<path d="M14.7 6.3a4 4 0 0 0 5 5L21 12.6l-1.4 1.4a6 6 0 0 1-7.4.8l-6.5 6.5a2 2 0 0 1-2.8-2.8l6.5-6.5a6 6 0 0 1 .8-7.4L11.4 3l1.3 1.3z"/>',
    "cloud": '<path d="M7 18a5 5 0 0 1-.7-10A6 6 0 0 1 17.7 9 4.5 4.5 0 0 1 17.5 18z"/>',
    "download": '<path d="M12 3v12M7 10l5 5 5-5M4 21h16"/>',
    "upload": '<path d="M12 21V9M7 14l5-5 5 5M4 3h16"/>',
    "printer": '<path d="M6 9V3h12v6"/><rect x="3" y="9" width="18" height="8" rx="2"/><path d="M6 14h12v7H6z"/>',
    "qr": '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h-3zM20 14v3M14 20h3M20 20h1"/>',
}
ICON_NAMES = sorted(ICONS)
# A single emoji (or two, e.g. a flag) can be an icon too
EMOJI_RE = re.compile(r"^[^\x00-\x7f]{1,8}$")


def icon_ok(value):
    value = (value or "").strip()
    return value if value in ICONS or EMOJI_RE.match(value) else ""


# ---------------------------------------------------------------- built-in screens
# key: (label, icon, url name, the `nav` key the view sets, group in the default menu)
SCREENS = {
    "dashboard": ("Dashboard", "dashboard", "siteadmin:dashboard", "dashboard", ""),
    "data": ("Data", "data", "siteadmin:data", "data", ""),
    "history": ("History", "history", "siteadmin:history", "history", ""),
    "errors": ("Errors", "bell", "siteadmin:errors", "errors", ""),
    "pages": ("Pages", "pages", "siteadmin:pages", "pages", "website"),
    "components": ("Components", "components", "siteadmin:components", "components", "website"),
    "forms": ("Forms", "forms", "siteadmin:forms", "forms", "website"),
    "algorithms": ("Algorithms", "code", "siteadmin:algorithms", "algorithms", "website"),
    "files": ("Files", "files", "siteadmin:files", "files", "website"),
    "seo": ("SEO", "search", "siteadmin:seo", "seo", "website"),
    "secrets": ("Secrets", "key", "siteadmin:secrets", "secrets", "website"),
    "ai": ("AI prompt", "ai", "siteadmin:ai_prompt", "ai", "website"),
    "builder": ("Dashboard builder", "palette", "siteadmin:dash_builder", "dash", "builder"),
    "screens": ("Dashboard pages", "layout", "siteadmin:dash_pages", "dash_pages", "builder"),
    "home": ("Home dashboard", "dashboard", "siteadmin:dashboard_design", "home", "builder"),
    "account": ("Password", "lock", "siteadmin:password", "account", "account"),
}


PALETTES = {  # 50, 100, 200, 300, 500, 600, 700 (Tailwind's own colours)
    "indigo": ("#eef2ff", "#e0e7ff", "#c7d2fe", "#a5b4fc", "#6366f1", "#4f46e5", "#4338ca"),
    "blue": ("#eff6ff", "#dbeafe", "#bfdbfe", "#93c5fd", "#3b82f6", "#2563eb", "#1d4ed8"),
    "sky": ("#f0f9ff", "#e0f2fe", "#bae6fd", "#7dd3fc", "#0ea5e9", "#0284c7", "#0369a1"),
    "teal": ("#f0fdfa", "#ccfbf1", "#99f6e4", "#5eead4", "#14b8a6", "#0d9488", "#0f766e"),
    "emerald": ("#ecfdf5", "#d1fae5", "#a7f3d0", "#6ee7b7", "#10b981", "#059669", "#047857"),
    "green": ("#f0fdf4", "#dcfce7", "#bbf7d0", "#86efac", "#22c55e", "#16a34a", "#15803d"),
    "amber": ("#fffbeb", "#fef3c7", "#fde68a", "#fcd34d", "#f59e0b", "#d97706", "#b45309"),
    "orange": ("#fff7ed", "#ffedd5", "#fed7aa", "#fdba74", "#f97316", "#ea580c", "#c2410c"),
    "red": ("#fef2f2", "#fee2e2", "#fecaca", "#fca5a5", "#ef4444", "#dc2626", "#b91c1c"),
    "rose": ("#fff1f2", "#ffe4e6", "#fecdd3", "#fda4af", "#f43f5e", "#e11d48", "#be123c"),
    "pink": ("#fdf2f8", "#fce7f3", "#fbcfe8", "#f9a8d4", "#ec4899", "#db2777", "#be185d"),
    "violet": ("#f5f3ff", "#ede9fe", "#ddd6fe", "#c4b5fd", "#8b5cf6", "#7c3aed", "#6d28d9"),
    "slate": ("#f8fafc", "#f1f5f9", "#e2e8f0", "#cbd5e1", "#64748b", "#475569", "#334155"),
}
SHADES = (50, 100, 200, 300, 500, 600, 700)
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
BACKGROUNDS = {"stone": ("Warm grey", "#fafaf9"), "white": ("White", "#ffffff"), "slate": ("Cool grey", "#f8fafc"),
               "cream": ("Cream", "#fdfaf3"), "tint": ("Tinted", "")}
FONTS = {
    "system": ("System", 'ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif'),
    "rounded": ("Rounded", 'ui-rounded, "SF Pro Rounded", "Nunito", "Varela Round", ui-sans-serif, system-ui, sans-serif'),
    "humanist": ("Humanist", '"Segoe UI", "Gill Sans", "Trebuchet MS", Candara, ui-sans-serif, sans-serif'),
    "serif": ("Serif", 'ui-serif, Georgia, Cambria, "Times New Roman", serif'),
    "mono": ("Monospace", 'ui-monospace, "SF Mono", Menlo, Consolas, monospace'),
}

def _mix(hex_, other, amount):
    """amount of hex_ mixed into other (both #rrggbb)."""
    a = [int(hex_[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(other[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x * amount + y * (1 - amount)):02x}" for x, y in zip(a, b))


def palette(accent):
    if accent in PALETTES:
        return dict(zip(SHADES, PALETTES[accent]))
    h = accent.lower()
    return {50: _mix(h, "#ffffff", .08), 100: _mix(h, "#ffffff", .16), 200: _mix(h, "#ffffff", .32),
            300: _mix(h, "#ffffff", .5), 500: _mix(h, "#ffffff", .85), 600: h, 700: _mix(h, "#000000", .82)}


BRIDGE_CLIENT = r"""(function(){
  var n=0, waiting={};
  function call(op,args){return new Promise(function(ok,no){var id=++n;waiting[id]=[ok,no];parent.postMessage({__admin:1,id:id,op:op,args:args||{}},"*");});}
  window.addEventListener("message",function(e){var d=e.data;if(e.source!==parent||!d||!d.__admin||!waiting[d.id])return;var w=waiting[d.id];delete waiting[d.id];d.ok?w[0](d.result):w[1](new Error(d.error||"Failed"));});
  var info=window.__ADMIN__||{};
  window.admin={
    user:info.user||null, site:info.site||"", forms:function(){return call("data",{op:"forms"});},
    find:function(form,o){o=o||{};return call("data",{op:"find",form:form,where:o.where,order:o.order,limit:o.limit,offset:o.offset});},
    count:function(form,where){return call("data",{op:"count",form:form,where:where});},
    get:function(form,id){return call("data",{op:"get",form:form,id:id});},
    create:function(form,values,o){return call("data",{op:"create",form:form,values:values,public:!!(o&&o.public)});},
    update:function(form,id,values,o){return call("data",{op:"update",form:form,id:id,values:values,public:o&&("public" in o)?!!o.public:null});},
    "delete":function(form,ids){return call("data",{op:"delete",form:form,ids:ids});},
    run:function(slug,input){return call("run",{slug:slug,input:input||{}});},
    go:function(path){return call("go",{path:path});},
    open:function(url){return call("open",{url:url});},
    toast:function(text,kind){return call("toast",{text:String(text),kind:kind||"success"});},
    upload:function(file){return call("upload",{file:file});},
    prefs:(window.__PREFS__&&typeof window.__PREFS__==="object")?window.__PREFS__:{},
    pref:function(key,value){if(value===undefined)return admin.prefs[key];admin.prefs[key]=value===null?undefined:String(value);return call("pref",{key:key,value:value});},
    data:window.__DATA__||{}, path:info.path||"", query:info.query||{},
    reload:function(){return call("go",{path:here(),reload:true});}
  };
  // On a dashboard page: its own /admin/… links open in the dashboard (the frame can't navigate the
  // admin itself), with ⌘/Ctrl-click in a new tab. Other links open in a new tab (<base target=_blank>).
  function here(){var p=info.path||"/";var q=Object.keys(info.query||{}).map(function(k){return encodeURIComponent(k)+"="+encodeURIComponent(info.query[k]);}).join("&");return (p==="/"?"/admin/":"/admin/d"+p)+(q?"?"+q:"");}
  // the link to where we are gets aria-current="page" (style it as the active one)
  function mark(){if(!info.dashboard)return;var cur=here(),path=cur.split("?")[0],links=document.querySelectorAll("a[href]"),exact=false;
    var href=function(a){var h=a.getAttribute("href")||"";return h.charAt(0)==="?"?path+h:h;};
    Array.prototype.forEach.call(links,function(a){if(href(a)===cur)exact=true;});
    Array.prototype.forEach.call(links,function(a){var h=href(a);
      var on=h===cur||(!exact&&h.indexOf("?")<0&&h!=="/admin/"&&h.length>1&&(path===h||path.indexOf(h.replace(/\/$/,"")+"/")===0));
      if(on)a.setAttribute("aria-current","page");else if(a.getAttribute("aria-current")==="page")a.removeAttribute("aria-current");});}
  if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",mark);else mark();
  if(info.dashboard){document.addEventListener("click",function(e){
    var a=e.target&&e.target.closest?e.target.closest("a[href]"):null;
    if(!a||e.defaultPrevented||e.button!==0||a.hasAttribute("download"))return;
    var h=a.getAttribute("href")||"";
    if(h.charAt(0)==="?"){h=(info.path==="/"?"/admin/":"/admin/d"+info.path)+h;}
    if(!/^\/admin(\/|$|\?)/.test(h))return;
    e.preventDefault();
    if(e.metaKey||e.ctrlKey||e.shiftKey||a.target==="_blank"&&a.hasAttribute("data-new-tab")){call("open",{url:h});}else{call("go",{path:h});}
  });}
  function size(){var h=Math.ceil(document.documentElement.scrollHeight);parent.postMessage({__admin:1,op:"height",h:h},"*");}
  if(window.ResizeObserver){new ResizeObserver(size).observe(document.documentElement);}
  window.addEventListener("load",size);
})();"""
