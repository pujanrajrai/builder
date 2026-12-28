"""The shipment form for the courier dashboard (install_shipment_dashboard): every field of a full air
waybill, the lists its dropdowns come from, the create algorithm, and the pages to create, view and
print a shipment. Plain code that becomes the site owner's: they can change all of it."""

STATUSES = ["Booked", "Picked up", "In transit", "Departed", "Arrived", "Out for delivery", "Delivered",
            "On hold", "Returned", "Cancelled"]
CURRENCIES = ["USD", "NPR", "GBP", "EUR", "AUD", "CAD", "JPY", "AED", "INR", "CNY", "HKD", "SGD", "QAR", "SAR", "KRW", "MYR", "THB", "CHF"]
REASONS = ["Gift", "Sample", "Commercial", "Personal effects", "Documents", "Return", "Repair"]
INCOTERMS = ["CIF", "FOB", "EXW", "FCA", "CPT", "CIP", "DAP", "DPU", "DDP", "DDU", "CFR"]
TERMS = ["DDP", "DDU", "DAP"]
DOC_TYPES = ["Passport", "Citizenship", "National ID", "Driving licence", "PAN", "VAT", "Company registration", "Other"]
LIST_KINDS = ["Company", "Agency", "Hub", "Vendor", "Service", "Product type", "Currency", "Incoterm", "Shipment term",
              "Reason for export", "Document type", "Dividing factor"]
# kind -> the key the page uses (data.lists.<key>) and the shipment fields it fills
LIST_KEY = {k: k.lower().replace(" ", "_") for k in LIST_KINDS}

# (ISO code, name, dialling code)
COUNTRIES = [tuple(x.split("|")) for x in """AF|Afghanistan|93;AL|Albania|355;DZ|Algeria|213;AD|Andorra|376;AO|Angola|244;AG|Antigua and Barbuda|1;AR|Argentina|54;AM|Armenia|374;AU|Australia|61;AT|Austria|43;AZ|Azerbaijan|994;BS|Bahamas|1;BH|Bahrain|973;BD|Bangladesh|880;BB|Barbados|1;BY|Belarus|375;BE|Belgium|32;BZ|Belize|501;BJ|Benin|229;BT|Bhutan|975;BO|Bolivia|591;BA|Bosnia and Herzegovina|387;BW|Botswana|267;BR|Brazil|55;BN|Brunei|673;BG|Bulgaria|359;BF|Burkina Faso|226;BI|Burundi|257;KH|Cambodia|855;CM|Cameroon|237;CA|Canada|1;CV|Cape Verde|238;CF|Central African Republic|236;TD|Chad|235;CL|Chile|56;CN|China|86;CO|Colombia|57;KM|Comoros|269;CG|Congo|242;CD|DR Congo|243;CR|Costa Rica|506;CI|Côte d'Ivoire|225;HR|Croatia|385;CU|Cuba|53;CY|Cyprus|357;CZ|Czech Republic|420;DK|Denmark|45;DJ|Djibouti|253;DM|Dominica|1;DO|Dominican Republic|1;EC|Ecuador|593;EG|Egypt|20;SV|El Salvador|503;GQ|Equatorial Guinea|240;ER|Eritrea|291;EE|Estonia|372;SZ|Eswatini|268;ET|Ethiopia|251;FJ|Fiji|679;FI|Finland|358;FR|France|33;GA|Gabon|241;GM|Gambia|220;GE|Georgia|995;DE|Germany|49;GH|Ghana|233;GR|Greece|30;GD|Grenada|1;GT|Guatemala|502;GN|Guinea|224;GW|Guinea-Bissau|245;GY|Guyana|592;HT|Haiti|509;HN|Honduras|504;HK|Hong Kong|852;HU|Hungary|36;IS|Iceland|354;IN|India|91;ID|Indonesia|62;IR|Iran|98;IQ|Iraq|964;IE|Ireland|353;IL|Israel|972;IT|Italy|39;JM|Jamaica|1;JP|Japan|81;JO|Jordan|962;KZ|Kazakhstan|7;KE|Kenya|254;KI|Kiribati|686;KW|Kuwait|965;KG|Kyrgyzstan|996;LA|Laos|856;LV|Latvia|371;LB|Lebanon|961;LS|Lesotho|266;LR|Liberia|231;LY|Libya|218;LI|Liechtenstein|423;LT|Lithuania|370;LU|Luxembourg|352;MO|Macau|853;MG|Madagascar|261;MW|Malawi|265;MY|Malaysia|60;MV|Maldives|960;ML|Mali|223;MT|Malta|356;MH|Marshall Islands|692;MR|Mauritania|222;MU|Mauritius|230;MX|Mexico|52;FM|Micronesia|691;MD|Moldova|373;MC|Monaco|377;MN|Mongolia|976;ME|Montenegro|382;MA|Morocco|212;MZ|Mozambique|258;MM|Myanmar|95;NA|Namibia|264;NR|Nauru|674;NP|Nepal|977;NL|Netherlands|31;NZ|New Zealand|64;NI|Nicaragua|505;NE|Niger|227;NG|Nigeria|234;KP|North Korea|850;MK|North Macedonia|389;NO|Norway|47;OM|Oman|968;PK|Pakistan|92;PW|Palau|680;PS|Palestine|970;PA|Panama|507;PG|Papua New Guinea|675;PY|Paraguay|595;PE|Peru|51;PH|Philippines|63;PL|Poland|48;PT|Portugal|351;PR|Puerto Rico|1;QA|Qatar|974;RO|Romania|40;RU|Russia|7;RW|Rwanda|250;KN|Saint Kitts and Nevis|1;LC|Saint Lucia|1;VC|Saint Vincent and the Grenadines|1;WS|Samoa|685;SM|San Marino|378;ST|São Tomé and Príncipe|239;SA|Saudi Arabia|966;SN|Senegal|221;RS|Serbia|381;SC|Seychelles|248;SL|Sierra Leone|232;SG|Singapore|65;SK|Slovakia|421;SI|Slovenia|386;SB|Solomon Islands|677;SO|Somalia|252;ZA|South Africa|27;KR|South Korea|82;SS|South Sudan|211;ES|Spain|34;LK|Sri Lanka|94;SD|Sudan|249;SR|Suriname|597;SE|Sweden|46;CH|Switzerland|41;SY|Syria|963;TW|Taiwan|886;TJ|Tajikistan|992;TZ|Tanzania|255;TH|Thailand|66;TL|Timor-Leste|670;TG|Togo|228;TO|Tonga|676;TT|Trinidad and Tobago|1;TN|Tunisia|216;TR|Turkey|90;TM|Turkmenistan|993;TV|Tuvalu|688;UG|Uganda|256;UA|Ukraine|380;AE|United Arab Emirates|971;GB|United Kingdom|44;US|United States|1;UY|Uruguay|598;UZ|Uzbekistan|998;VU|Vanuatu|678;VA|Vatican City|39;VE|Venezuela|58;VN|Vietnam|84;YE|Yemen|967;ZM|Zambia|260;ZW|Zimbabwe|263""".split(";")]


def _party(p, who, company_required, extra=()):
    return [
        {"key": f"{p}_name", "label": f"{who} name", "type": "text", "required": True},
        {"key": f"{p}_company", "label": f"{who} company", "type": "text", "required": company_required},
        {"key": f"{p}_address", "label": f"{who} address 1", "type": "text", "required": True},
        {"key": f"{p}_address2", "label": f"{who} address 2", "type": "text"},
        {"key": f"{p}_country", "label": "Origin" if p == "shipper" else "Destination", "type": "text", "required": True},
        {"key": f"{p}_postcode", "label": f"{who} postal code", "type": "text"},
        {"key": f"{p}_city", "label": f"{who} city", "type": "text", "required": True},
        {"key": f"{p}_state", "label": f"{who} state / county", "type": "text"},
        *extra,
        {"key": f"{p}_email", "label": f"{who} email", "type": "email"},
        {"key": f"{p}_phone_code", "label": f"{who} phone code", "type": "text"},
        {"key": f"{p}_phone", "label": f"{who} phone", "type": "phone", "required": True},
        {"key": f"{p}_doc_type", "label": f"{who} document type", "type": "text"},
        {"key": f"{p}_doc_number", "label": f"{who} document number", "type": "text"},
        {"key": f"{p}_doc_front", "label": f"{who} document front (private file)", "type": "text"},
        {"key": f"{p}_doc_back", "label": f"{who} document back (private file)", "type": "text"},
    ]


FIELDS = [
    {"key": "awb_no", "label": "AWB no.", "type": "text", "required": True, "unique": True},
    {"key": "custom_awb", "label": "Custom AWB no.", "type": "checkbox"},
    {"key": "status", "label": "Status", "type": "select", "options": STATUSES, "required": True},
    {"key": "agency", "label": "Agency", "type": "text"},
    {"key": "cash", "label": "Cash", "type": "checkbox"},
    {"key": "company", "label": "Company", "type": "text", "required": True},
    {"key": "billing_company", "label": "Billing company", "type": "text", "required": True},
    {"key": "incoterms", "label": "Incoterms", "type": "text"},
    {"key": "shipment_terms", "label": "Shipment terms", "type": "text"},
    {"key": "hub", "label": "Hub", "type": "text", "required": True},
    {"key": "vendor", "label": "Vendor", "type": "text"},
    {"key": "product_type", "label": "Product type", "type": "text"},
    {"key": "service", "label": "Service", "type": "text", "required": True},
    {"key": "shipment_value", "label": "Shipment value", "type": "number", "required": True},
    {"key": "currency", "label": "Currency", "type": "text", "required": True},
    {"key": "forwarding_number", "label": "Forwarding number", "type": "text"},
    {"key": "ref_no_1", "label": "Ref no. 1", "type": "text"},
    {"key": "ref_no_2", "label": "Ref no. 2", "type": "text"},
    {"key": "ref_no_3", "label": "Ref no. 3", "type": "text"},
    {"key": "reason", "label": "Reason for export", "type": "text"},
    {"key": "special_instruction", "label": "Special instruction", "type": "textarea"},
    {"key": "content", "label": "Content", "type": "textarea", "required": True},
    *_party("shipper", "Shipper", True),
    *_party("receiver", "Receiver", False, extra=[
        {"key": "receiver_state_code", "label": "State abbreviation", "type": "text"},
    ]),
    {"key": "receiver_phone2_code", "label": "Receiver phone 2 code", "type": "text"},
    {"key": "receiver_phone2", "label": "Receiver phone 2", "type": "phone"},
    {"key": "boxes", "label": "Boxes (filled in by the create-shipment algorithm)", "type": "textarea"},
    {"key": "box_count", "label": "Total boxes", "type": "number"},
    {"key": "divisor", "label": "Dividing factor", "type": "number"},
    {"key": "actual_weight", "label": "Total actual weight (kg)", "type": "number"},
    {"key": "volumetric_weight", "label": "Total volumetric weight (kg)", "type": "number"},
    {"key": "charged_weight", "label": "Total charged weight (kg)", "type": "number"},
    {"key": "create_invoice", "label": "Shipment invoice", "type": "checkbox"},
    {"key": "items", "label": "Invoice items (filled in by the create-shipment algorithm)", "type": "textarea"},
    {"key": "invoice_total", "label": "Invoice total", "type": "number"},
    {"key": "booked_by", "label": "Booked by", "type": "email"},
]

LIST_FIELDS = [
    {"key": "kind", "label": "List", "type": "select", "options": LIST_KINDS, "required": True},
    {"key": "name", "label": "Name", "type": "text", "required": True},
    {"key": "code", "label": "Code", "type": "text"},
    {"key": "is_default", "label": "Chosen first in the shipment form", "type": "checkbox"},
    {"key": "hidden", "label": "Hide from the shipment form", "type": "checkbox"},
]

COUNTRY_FIELDS = [
    {"key": "name", "label": "Country", "type": "text", "required": True, "unique": True},
    {"key": "code", "label": "ISO code", "type": "text", "required": True, "max_length": 3},
    {"key": "dial_code", "label": "Dialling code", "type": "text", "required": True, "max_length": 6},
    {"key": "hidden", "label": "Hide from the shipment form", "type": "checkbox"},
]


def default_lists(company):
    """The first rows of "Shipment lists": (kind, name, chosen first)."""
    rows = [("Company", company, True), ("Hub", "Kathmandu Hub", True),
            *[("Vendor", v, False) for v in ("DHL", "FedEx", "UPS", "Aramex", "DTDC", "SkyNet")],
            *[("Service", v, i == 0) for i, v in enumerate(("Air cargo", "Courier (door to door)", "Sea cargo", "Express (DHL / FedEx / UPS)"))],
            ("Product type", "NONDOX", True), ("Product type", "DOX", False),
            *[("Currency", v, v == "USD") for v in CURRENCIES],
            *[("Incoterm", v, v == "CIF") for v in INCOTERMS],
            *[("Shipment term", v, v == "DDP") for v in TERMS],
            *[("Reason for export", v, v == "Gift") for v in REASONS],
            *[("Document type", v, False) for v in DOC_TYPES],
            *[("Dividing factor", v, v == "5000") for v in ("4000", "4500", "5000", "5500", "6000")]]
    return [{"kind": k, "name": n, "code": "", "is_default": d, "hidden": False} for k, n, d in rows]


def default_countries():
    return [{"name": n, "code": c, "dial_code": "+" + d, "hidden": False} for c, n, d in COUNTRIES]


# ---------------------------------------------------------------------------------------- algorithms

CREATE_CODE = r'''# Creates one shipment (AWB) from the "Create shipment" page: admin.run("create-shipment", {...}).
# Every value is checked here, on the server; the AWB number and all weights and totals are worked
# out here too, so nobody can save wrong numbers from the browser.
import json
import math
import re

body = request.get("body") or {}
if not isinstance(body, dict):
    raise ValueError("Send the shipment as an object.")
S = data["shipments"]

TEXT = ["agency", "company", "billing_company", "incoterms", "shipment_terms", "hub", "vendor", "product_type", "service",
        "currency", "forwarding_number", "ref_no_1", "ref_no_2", "ref_no_3", "reason", "special_instruction", "content",
        "receiver_state_code", "receiver_phone2_code", "receiver_phone2"]
for p in ("shipper", "receiver"):
    TEXT += [f"{p}_{k}" for k in ("name", "company", "address", "address2", "country", "postcode", "city", "state", "email",
                                  "phone_code", "phone", "doc_type", "doc_number", "doc_front", "doc_back")]
NEEDED = {"company": "Company", "billing_company": "Billing company", "hub": "Hub", "service": "Service",
          "currency": "Currency", "content": "Content",
          "shipper_name": "Shipper name", "shipper_company": "Shipper company", "shipper_address": "Shipper address 1",
          "shipper_country": "Origin", "shipper_city": "Shipper city", "shipper_phone": "Shipper phone number",
          "receiver_name": "Receiver name", "receiver_address": "Receiver address 1", "receiver_country": "Destination",
          "receiver_city": "Receiver city", "receiver_phone": "Receiver phone number 1"}

values = {k: str(body.get(k) or "").strip()[:1000 if k in ("content", "special_instruction") else 300] for k in TEXT}
missing = [label for k, label in NEEDED.items() if not values[k]]
if missing:
    raise ValueError("Please fill in: " + ", ".join(missing) + ".")
# every dropdown value must be one of the active rows of its list ("Shipment lists" / "Countries")
CHOICES = {"company": "Company", "billing_company": "Company", "agency": "Agency", "hub": "Hub", "vendor": "Vendor",
           "service": "Service", "product_type": "Product type", "currency": "Currency", "incoterms": "Incoterm",
           "shipment_terms": "Shipment term", "reason": "Reason for export", "shipper_doc_type": "Document type",
           "receiver_doc_type": "Document type"}
LABELS = {"billing_company": "Billing company", "incoterms": "Incoterms", "shipment_terms": "Shipment terms",
          "shipper_doc_type": "Shipper document type", "receiver_doc_type": "Receiver document type", "product_type": "Product type"}
L = data["shipment-lists"]
for k, kind in CHOICES.items():
    if values[k] and not L.count(kind=kind, name=values[k], hidden__ne=True):
        raise ValueError(f"{LABELS.get(k, k.replace('_', ' ').capitalize())} “{values[k]}” is not in Shipment lists ({kind}).")
for k, label in (("shipper_country", "Origin"), ("receiver_country", "Destination")):
    if not data["countries"].count(name=values[k], hidden__ne=True):
        raise ValueError(f"{label} “{values[k]}” is not in Countries.")
for k, label in (("shipper_phone", "Shipper phone number"), ("receiver_phone", "Receiver phone number 1"),
                 ("receiver_phone2", "Receiver phone number 2")):
    if values[k] and not re.fullmatch(r"[0-9+()\-.\s]{5,25}", values[k]):
        raise ValueError(f"{label}: use 5 to 25 digits (spaces, + - ( ) allowed).")
for k in ("shipper_email", "receiver_email"):
    if values[k] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", values[k]):
        raise ValueError(("Shipper" if k[0] == "s" else "Receiver") + " email address is not valid.")
for k in ("shipper_doc_front", "shipper_doc_back", "receiver_doc_front", "receiver_doc_back"):
    if values[k] and not re.fullmatch(r"[0-9a-f]{32}:[^\n]{1,200}", values[k]):
        raise ValueError("A document upload is not valid: upload it again.")


def number(v, what, top, low=0):
    try:
        n = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{what} must be a number.")
    if math.isnan(n) or not (low <= n <= top):
        raise ValueError(f"{what} must be between {low} and {top:,}.")
    return round(n, 2)


value = number(body.get("shipment_value"), "Shipment value", 10_000_000)
divisor = int(number(body.get("divisor") or 5000, "Dividing factor", 10000, 1000))
if not L.count(kind="Dividing factor", name=str(divisor), hidden__ne=True):
    raise ValueError(f"Dividing factor {divisor} is not in Shipment lists (Dividing factor).")

boxes = body.get("boxes")
if not isinstance(boxes, list) or not 1 <= len(boxes) <= 50:
    raise ValueError("Add between 1 and 50 boxes.")
rows, actual, volume, charged = [], 0, 0, 0
for i, b in enumerate(boxes, 1):
    b = b if isinstance(b, dict) else {}
    l, w, h = (number(b.get(k), f"Box {i} {name}", 500) for k, name in (("l", "length"), ("b", "breadth"), ("h", "height")))
    a = number(b.get("actual"), f"Box {i} actual weight", 1000)
    if a <= 0:
        raise ValueError(f"Box {i}: enter its actual weight.")
    v = round(l * w * h / divisor, 2)
    c = math.ceil(max(a, v) * 2) / 2  # charged: the higher weight, up to the next 0.5 kg
    rows.append({"no": i, "l": l, "b": w, "h": h, "actual": a, "vol": v, "charged": c})
    actual, volume, charged = actual + a, volume + v, charged + c

items, total = [], 0
invoice = bool(body.get("create_invoice"))
if invoice:
    given = body.get("items")
    if not isinstance(given, list) or not 1 <= len(given) <= 200:
        raise ValueError("Add between 1 and 200 invoice items, or untick Shipment invoice.")
    for i, it in enumerate(given, 1):
        it = it if isinstance(it, dict) else {}
        desc = str(it.get("description") or "").strip()[:200]
        if not desc:
            raise ValueError(f"Invoice item {i}: enter its description.")
        box = int(number(it.get("box") or 1, f"Invoice item {i} box", len(rows), 1))
        qty = number(it.get("qty"), f"Invoice item {i} quantity", 100000)
        unit = number(it.get("unit"), f"Invoice item {i} unit value", 10_000_000)
        line = round(qty * unit, 2)
        items.append({"no": i, "box": box, "description": desc, "hs": str(it.get("hs") or "").strip()[:20],
                      "qty": qty, "unit": unit, "total": line})
        total += line

values.update(
    status="Booked", cash=bool(body.get("cash")), create_invoice=invoice,
    boxes=json.dumps(rows), box_count=len(rows), divisor=divisor,
    actual_weight=round(actual, 2), volumetric_weight=round(volume, 2), charged_weight=round(charged, 2),
    items=json.dumps(items), invoice_total=round(total, 2), shipment_value=value,
    booked_by=request.get("user") or "",
)

custom = str(body.get("awb_no") or "").strip().upper() if body.get("custom_awb") else ""
if custom:
    if not re.fullmatch(r"[A-Z0-9-]{4,30}", custom):
        raise ValueError("A custom AWB no. has 4 to 30 letters, digits or dashes.")
    values.update(awb_no=custom, custom_awb=True)
    entry = S.create(**values)  # a number already used is refused by the form ("already uses this")
else:
    last = S.find(custom_awb__ne=True, order="-awb_no", limit=1)  # (older entries have no custom_awb)
    start = int(last[0]["awb_no"]) + 1 if last and str(last[0].get("awb_no", "")).isdigit() else 1000001
    entry = None
    for awb in range(start, start + 3):  # two people saving at the same moment: take the next number
        values.update(awb_no=str(awb), custom_awb=False)
        try:
            entry = S.create(**values)
            break
        except Exception as e:
            if "already" not in str(e).lower():
                raise
    if entry is None:
        raise ValueError("Could not get a free AWB number. Try again.")
result = {"id": entry["id"], "awb_no": entry["awb_no"]}
'''

# ---------------------------------------------------------------------------------------- shared parts


COMBO_HTML = "<!-- Searchable dropdowns: every <select data-combo> becomes one. Type to find an option. -->"
COMBO_CSS = """.combo { position: relative; }
.combo-btn { display: flex; align-items: center; gap: 6px; width: 100%; height: 36px; padding: 0 10px; border: 1px solid #d3d6e3; border-radius: 8px;
  background: #fff; color: var(--text); font: inherit; text-align: left; cursor: pointer; }
.combo-btn span { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.combo-btn span:empty::before { content: attr(data-ph); color: #9a9db1; }
.combo-btn::after { content: ""; width: 7px; height: 7px; margin-top: -4px; border-right: 2px solid #8a8da4; border-bottom: 2px solid #8a8da4; transform: rotate(45deg); }
.combo-btn:focus, .combo.open .combo-btn { outline: 2px solid rgba(38,34,98,.18); border-color: var(--navy); }
.combo-btn.bad { border-color: var(--red); background: #fff6f6; }
.combo-btn:disabled { background: #f3f4f8; color: var(--muted); cursor: default; }
.combo-pop { position: absolute; z-index: 60; left: 0; right: 0; top: calc(100% + 4px); min-width: min(220px, calc(100vw - 32px)); padding: 6px; border: 1px solid var(--line);
  border-radius: 10px; background: #fff; box-shadow: 0 12px 32px rgba(23,20,63,.16); }
.combo-pop input { width: 100%; height: 34px; padding: 0 10px; border: 1px solid #d3d6e3; border-radius: 7px; font: inherit; outline: 0; }
.combo-pop input:focus { border-color: var(--navy); }
.combo-pop ul { max-height: min(240px, 45vh); margin: 6px 0 0; padding: 0; overflow-y: auto; list-style: none; }
.combo-pop li { padding: 7px 10px; border-radius: 6px; cursor: pointer; font-size: 13px; }
.combo-pop li[aria-selected="true"] { font-weight: 700; color: var(--navy); }
.combo-pop li.on { background: #eef0f8; }
.combo-pop .none { color: var(--muted); cursor: default; }"""
COMBO_JS = r"""// Searchable dropdowns. The real <select> stays (hidden): its value is what is saved, and it fires
// "change" as usual. window.combo.refresh(select) after changing its options.
(() => {
  const all = new Map();
  const close = (except) => all.forEach((c, sel) => { if (c !== except) c.close(); });
  const make = (sel) => {
    if (all.has(sel)) return all.get(sel);
    const wrap = document.createElement("div"), btn = document.createElement("button"), label = document.createElement("span");
    wrap.className = "combo"; btn.type = "button"; btn.className = "combo-btn"; label.dataset.ph = sel.dataset.placeholder || "Choose…";
    btn.appendChild(label); sel.hidden = true; sel.after(wrap); wrap.append(btn, sel); sel.comboBtn = btn;
    let pop = null, list = null, input = null, shown = [], at = -1;
    const text = () => { const o = sel.selectedOptions[0]; label.textContent = o && o.value !== "" ? o.textContent : ""; btn.disabled = sel.disabled; };
    const draw = () => {
      const q = input.value.trim().toLowerCase();
      shown = [...sel.options].filter((o) => o.value !== "" && (!q || o.textContent.toLowerCase().includes(q) || o.value.toLowerCase().includes(q)));
      list.innerHTML = "";
      shown.slice(0, 300).forEach((o, i) => {
        const li = document.createElement("li");
        li.textContent = o.textContent; li.setAttribute("role", "option"); li.setAttribute("aria-selected", String(o.selected && o.value !== ""));
        li.addEventListener("mousedown", (e) => { e.preventDefault(); pick(o); });
        list.appendChild(li);
      });
      if (!shown.length) list.innerHTML = '<li class="none">Nothing found</li>';
      at = Math.max(0, shown.findIndex((o) => o.selected)); mark();
    };
    const mark = () => [...list.children].forEach((li, i) => { li.classList.toggle("on", i === at); if (i === at) li.scrollIntoView({ block: "nearest" }); });
    const pick = (o) => { o.selected = true; text(); sel.dispatchEvent(new Event("change", { bubbles: true })); btn.classList.remove("bad"); c.close(); btn.focus(); };
    const c = {
      open() {
        if (pop || sel.disabled) return;
        close(c);
        pop = document.createElement("div"); pop.className = "combo-pop";
        pop.innerHTML = '<input type="search" placeholder="Type to search…" autocomplete="off"><ul role="listbox"></ul>';
        wrap.appendChild(pop); wrap.classList.add("open");
        input = pop.querySelector("input"); list = pop.querySelector("ul");
        input.addEventListener("input", () => { draw(); });
        input.addEventListener("keydown", (e) => {
          if (e.key === "ArrowDown") { e.preventDefault(); at = Math.min(shown.length - 1, at + 1); mark(); }
          else if (e.key === "ArrowUp") { e.preventDefault(); at = Math.max(0, at - 1); mark(); }
          else if (e.key === "Enter") { e.preventDefault(); if (shown[at]) pick(shown[at]); }
          else if (e.key === "Escape" || e.key === "Tab") { c.close(); if (e.key === "Escape") btn.focus(); }
        });
        draw(); input.focus({ preventScroll: true });
      },
      close() { if (pop) { pop.remove(); pop = null; wrap.classList.remove("open"); } },
      refresh: text,
    };
    btn.addEventListener("click", () => (pop ? c.close() : c.open()));
    btn.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown" || e.key === "Enter" || e.key === " ") { e.preventDefault(); c.open(); }
      else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey) { c.open(); input.value = e.key; draw(); }
    });
    sel.addEventListener("change", text);
    text();
    all.set(sel, c);
    return c;
  };
  document.addEventListener("mousedown", (e) => { if (!e.target.closest(".combo")) close(); });
  window.combo = {
    init: (root) => (root || document).querySelectorAll("select[data-combo]").forEach(make),
    refresh: (sel) => all.get(sel)?.refresh(),
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => window.combo.init());
  else setTimeout(() => window.combo.init());
})();"""


# ---------------------------------------------------------------------------------------- create page

def _opts(xs, selected=None):
    from django.utils.html import escape

    return "".join(f'<option{" selected" if x == selected else ""}>{escape(x)}</option>' for x in xs)


def _list(key, kind, required=False, placeholder="Choose…", cls="input"):
    """A searchable dropdown filled from "Shipment lists" (data.lists.<kind>) by the page's script."""
    return (f'<select class="{cls}" name="{key}" data-list="{LIST_KEY[kind]}" data-combo data-placeholder="{placeholder}"'
            f'{" required" if required else ""}></select>')


def _f(label, control, required=False, cls="", tag="label"):
    star = " <i>*</i>" if required else ""
    return f'<{tag} class="field{(" " + cls) if cls else ""}"><span>{label}{star}</span>{control}</{tag}>'


def _inp(name, required=False, type_="text", extra=""):
    return f'<input class="input" name="{name}" type="{type_}"{" required" if required else ""}{(" " + extra) if extra else ""}>'


def _party_html(p, title, company_required):
    dest = p == "receiver"
    docs = "".join(
        _f(f"Document {side}", f'<div class="doc" data-doc="{p}_doc_{side}"><input type="hidden" name="{p}_doc_{side}">'
                               f'<label class="btn btn-sm doc-pick"><input type="file" accept="image/jpeg,image/png,image/webp,application/pdf" hidden>Choose file</label>'
                               f'<span class="doc-name muted">No file chosen</span><button type="button" class="link doc-clear" hidden>Remove</button></div>', tag="div")
        for side in ("front", "back"))
    phones = (_f("Phone number 1", f'<div class="phone"><select class="input" name="{p}_phone_code" data-combo data-dial data-placeholder="Code"></select>{_inp(p + "_phone", True, "tel")}</div>', True, tag="div")
              + _f("Phone number 2", f'<div class="phone"><select class="input" name="receiver_phone2_code" data-combo data-dial data-placeholder="Code"></select>{_inp("receiver_phone2", False, "tel")}</div>', tag="div")
              if dest else
              _f("Phone number", f'<div class="phone"><select class="input" name="{p}_phone_code" data-combo data-dial data-placeholder="Code"></select>{_inp(p + "_phone", True, "tel")}</div>', True, tag="div"))
    return f"""<section class="card">
      <div class="card-head"><h2>{title}</h2><button type="button" class="btn btn-sm" data-clear="{p}">Clear data</button></div>
      <div class="card-pad cols" data-party="{p}">
        {_f("Person name", _inp(p + "_name", True, extra='autocomplete="off"'), True)}
        {_f("Company", _inp(p + "_company", company_required), company_required)}
        {_f("Address 1", _inp(p + "_address", True), True)}
        {_f("Address 2", _inp(p + "_address2"))}
        {_f("Destination" if dest else "Origin", f'<select class="input" name="{p}_country" data-combo data-countries required data-placeholder="Choose a country"></select>', True)}
        {_f("Postal code", _inp(p + "_postcode"))}
        {_f("City", _inp(p + "_city", True), True)}
        {_f("State / county", _inp(p + "_state"))}
        {_f("State abbreviation", _inp("receiver_state_code", extra='maxlength="10" placeholder="e.g. NY"')) if dest else ""}
        {_f("Email address", _inp(p + "_email", type_="email"))}
        {phones}
        {_f("Document type", _list(p + "_doc_type", "Document type", placeholder="—"))}
        {_f("Document number", _inp(p + "_doc_number"))}
        {docs}
      </div>
    </section>"""


def new_html():
    return f"""<form class="ship-form" data-ship-form novalidate>
  <section class="card">
    <div class="card-head"><h2>Shipment</h2><span class="muted">Fields with <i class="req">*</i> are needed</span></div>
    <div class="card-pad cols cols-6">
      <div class="field"><span>AWB no. <label class="tick"><input type="checkbox" name="custom_awb" data-custom-awb> Custom?</label></span>
        <input class="input" name="awb_no" placeholder="Given when saved" disabled maxlength="30"></div>
      <div class="field"><span>Agency <label class="tick"><input type="checkbox" name="cash"> Cash?</label></span>{_list("agency", "Agency", placeholder="—")}</div>
      {_f("Company", _list("company", "Company", True), True)}
      {_f("Billing company", _list("billing_company", "Company", True), True)}
      {_f("Incoterms", _list("incoterms", "Incoterm", placeholder="—"))}
      {_f("Shipment terms", _list("shipment_terms", "Shipment term", placeholder="—"))}
      {_f("Hub", _list("hub", "Hub", True), True)}
      {_f("Vendor", _list("vendor", "Vendor", placeholder="—"))}
      {_f("Product type", _list("product_type", "Product type", placeholder="—"))}
      {_f("Service", _list("service", "Service", True), True)}
      {_f("Shipment value", _inp("shipment_value", True, "number", 'min="0" step="0.01"'), True)}
      {_f("Currency", _list("currency", "Currency", True), True)}
      {_f("Forwarding number", _inp("forwarding_number"))}
      {_f("Ref no. 1", _inp("ref_no_1"))}
      {_f("Ref no. 2", _inp("ref_no_2"))}
      {_f("Ref no. 3", _inp("ref_no_3"))}
      {_f("Reason for export", _list("reason", "Reason for export", placeholder="—"))}
      <div></div>
      {_f("Special instruction", '<textarea class="input" name="special_instruction" rows="2"></textarea>', cls="span-3")}
      <div class="field span-3"><span>Content <i>*</i> <label class="tick"><input type="checkbox" data-import-items> Import from box items</label></span>
        <textarea class="input" name="content" rows="2" required placeholder="What is inside, e.g. cotton pants, handicrafts"></textarea></div>
    </div>
  </section>

  <div class="parties">
    {_party_html("shipper", "Consignor (shipper)", True)}
    {_party_html("receiver", "Consignee (receiver)", False)}
  </div>

  <section class="card">
    <div class="card-head"><h2>Box detail</h2>
      <label class="tick"><input type="checkbox" name="create_invoice" data-invoice-toggle> Create shipment invoice</label>
      <label class="muted inline">Total boxes <input class="input input-xs" type="number" min="1" max="50" value="1" data-total-boxes></label>
      <label class="muted inline">Dividing factor <select class="input input-inline" name="divisor" data-list="dividing_factor"></select></label>
      <button type="button" class="btn btn-sm" data-add-box><x-icon name="plus"></x-icon> Add box</button>
    </div>
    <div class="scroll"><table class="grid boxes cards">
      <thead><tr><th>Box AWB number</th><th>Box no.</th><th>Length (cm)</th><th>Breadth (cm)</th><th>Height (cm)</th><th>Actual weight (kg)</th><th>Volumetric weight (kg)</th><th>Charged weight (kg)</th><th></th></tr></thead>
      <tbody data-boxes></tbody>
      <tfoot><tr><td colspan="5"><b>Total</b> · <span data-pieces>1</span> box(es)</td><td data-l="Actual (kg)"><b data-t-actual>0.00</b></td><td data-l="Volumetric (kg)"><b data-t-vol>0.00</b></td><td data-l="Charged (kg)"><b data-t-charged>0.00</b></td><td></td></tr></tfoot>
    </table></div>
    <div class="invoice" data-invoice hidden>
      <div class="card-head"><h2>Shipment invoice items</h2><button type="button" class="btn btn-sm" data-add-item><x-icon name="plus"></x-icon> Add item</button></div>
      <div class="scroll"><table class="grid items cards">
        <thead><tr><th>Box</th><th>Description <i class="req">*</i></th><th>HS code</th><th>Quantity <i class="req">*</i></th><th>Unit value <i class="req">*</i></th><th>Total</th><th></th></tr></thead>
        <tbody data-items></tbody>
        <tfoot><tr><td colspan="5"><b>Invoice total</b></td><td><b data-items-total>0.00</b> <span data-items-cur></span></td><td></td></tr></tfoot>
      </table></div>
    </div>
  </section>

  <div class="form-foot card card-pad">
    <p class="error" data-error role="alert"></p>
    <a class="btn" href="/admin/d/shipments">Cancel</a>
    <button type="button" class="btn btn-navy" data-then="view">Create AWB</button>
    <button type="button" class="btn btn-red" data-then="label"><x-icon name="printer"></x-icon> Create &amp; print label</button>
  </div>
</form>"""


NEW_CSS = """.ship-form { display: grid; gap: 18px; }
.cols { display: grid; grid-template-columns: 1fr 1fr; gap: 12px 14px; }
.cols-6 { grid-template-columns: repeat(6, minmax(0, 1fr)); }
.span-2 { grid-column: span 2; } .span-3 { grid-column: span 3; } .span-4 { grid-column: 1 / -1; }
.field > span { display: flex; align-items: center; gap: 8px; min-height: 18px; }
.tick { display: inline-flex; align-items: center; gap: 5px; font-weight: 500; color: var(--muted); cursor: pointer; }
.tick input { margin: 0; accent-color: var(--navy); }
.req { color: var(--red); font-style: normal; }
.parties { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; align-items: start; }
.phone { display: grid; grid-template-columns: 112px 1fr; gap: 6px; }
.doc { display: flex; align-items: center; gap: 8px; min-height: 36px; flex-wrap: wrap; }
.doc-name { min-width: 0; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 160px; }
.link { border: 0; background: none; color: var(--red); font: 600 12px var(--font); cursor: pointer; padding: 0; }
.boxes td, .items td { padding: 8px 10px; }
.boxes .input, .items .input { min-width: 80px; height: 32px; }
.items .desc { min-width: 220px; }
.boxes tfoot td, .items tfoot td { background: #f7f8fc; border-bottom: 0; }
.inline { display: inline-flex; align-items: center; gap: 6px; }
.input-xs { width: 70px !important; height: 30px; }
.invoice { border-top: 1px solid var(--line); }
.form-foot { position: sticky; bottom: 0; z-index: 5; display: flex; flex-wrap: wrap; align-items: center; gap: 10px; box-shadow: 0 -4px 14px rgba(23,20,63,.06); }
.form-foot .error { flex: 1; min-width: 200px; margin: 0; }
.input.bad { border-color: var(--red); background: #fff6f6; }
@media (max-width: 1200px) { .cols-6 { grid-template-columns: repeat(3, minmax(0, 1fr)); } .span-3 { grid-column: 1 / -1; } }
@media (max-width: 1000px) { .parties { grid-template-columns: 1fr; } }
@media (max-width: 640px) {
  .cols, .cols-6 { grid-template-columns: 1fr; } .span-2, .span-3, .span-4 { grid-column: auto; }
  .ship-form { gap: 12px; }
  .boxes .input, .items .input { min-width: 0; }
  .form-foot { padding: 10px 12px; } .form-foot .btn { flex: 1; } .form-foot .error { flex-basis: 100%; }
  .inline { flex: 1; justify-content: space-between; }
}"""

NEW_JS = r"""// Create one shipment (AWB). Weights and totals show here as you type; the "create-shipment" algorithm
// checks everything again on the server, gives the AWB number and saves it. The page opens at the top.
(async () => {
  window.scrollTo(0, 0);
  const form = document.querySelector("[data-ship-form]");
  const $ = (s, r = form) => r.querySelector(s), $$ = (s, r = form) => [...r.querySelectorAll(s)];
  const el = (n) => form.elements[n];
  const err = $("[data-error]"), boxBody = $("[data-boxes]"), itemBody = $("[data-items]");
  const icon = (n) => (window.__ICONS__ || {})[n] || "";
  const num = (v) => (v !== "" && isFinite(+v) ? +v : 0);
  const esc = window.ship.esc;

  // Every dropdown comes from two forms the team keeps up to date: "Shipment lists" and "Countries".
  // Read straight away, both at once, 100 rows a call (no algorithm before the page shows: it opens at once).
  const readAll = async (slug) => {
    const out = [];
    for (let offset = 0; offset < 1000; offset += 100) {
      const rows = await admin.find(slug, { where: { hidden__ne: true }, order: "name", limit: 100, offset });
      out.push(...rows);
      if (rows.length < 100) break;
    }
    return out;
  };
  let listRows = [], countryRows = [];
  try { [listRows, countryRows] = await Promise.all([readAll("shipment-lists"), readAll("countries")]); }
  catch (x) { err.textContent = "Couldn't load the dropdowns: " + x.message; }
  const lists = {};
  listRows.forEach((r) => { const k = String(r.kind || "").toLowerCase().replace(/ /g, "_"); (lists[k] = lists[k] || []).push({ name: r.name, code: r.code || "", default: !!r.is_default }); });
  const C = countryRows.filter((r) => r.name).map((r) => ({ name: r.name, code: r.code || "", dial: r.dial_code || "" }));
  $$("select[data-list]").forEach((s) => {
    const rows = lists[s.dataset.list] || [];
    s.innerHTML = (s.name === "divisor" ? "" : '<option value=""></option>') + rows.map((o) => `<option${o.default ? " selected" : ""}>${esc(o.name)}</option>`).join("");
    if (!rows.length) s.dataset.placeholder = "Nothing in Shipment lists yet";
  });
  $$("select[data-countries]").forEach((s) => (s.innerHTML = '<option value=""></option>' + C.map((c) => `<option value="${esc(c.name)}">${esc(c.code)} · ${esc(c.name)}</option>`).join("")));
  $$("select[data-dial]").forEach((s) => (s.innerHTML = '<option value=""></option>' + C.filter((c) => c.dial)
    .map((c) => `<option value="${esc(c.dial)}" data-c="${esc(c.name)}">${esc(c.dial)} ${esc(c.code)}</option>`).join("")));
  // (several countries share a code, e.g. +1: choose the row of this country)
  const pickDial = (sel, name) => {
    const o = [...sel.options].find((x) => x.dataset.c === name);
    if (o && !sel.dataset.touched) { o.selected = true; window.combo?.refresh(sel); }
  };
  if (C.some((c) => c.name === "Nepal")) { el("shipper_country").value = "Nepal"; pickDial(el("shipper_phone_code"), "Nepal"); }
  el("shipper_country").addEventListener("change", () => pickDial(el("shipper_phone_code"), el("shipper_country").value));
  el("receiver_country").addEventListener("change", () => { pickDial(el("receiver_phone_code"), el("receiver_country").value); pickDial(el("receiver_phone2_code"), el("receiver_country").value); });
  $$("select[data-dial]").forEach((s) => s.addEventListener("change", () => (s.dataset.touched = "1"))); // the person chose one
  // a needed list with only one row: take it
  $$("select[data-list][required]").forEach((s) => { if (!s.value && s.options.length === 2) s.selectedIndex = 1; });
  $$("select[data-combo]").forEach((s) => window.combo?.refresh(s)); // (the dropdowns were drawn before their rows came)

  // custom AWB no.
  $("[data-custom-awb]").addEventListener("change", (e) => { el("awb_no").disabled = !e.target.checked; el("awb_no").placeholder = e.target.checked ? "Type the AWB no." : "Given when saved"; if (e.target.checked) el("awb_no").focus(); else el("awb_no").value = ""; drawBoxes(); });
  el("awb_no").addEventListener("input", () => drawBoxes());

  // clear a party's details
  $$("[data-clear]").forEach((b) => b.addEventListener("click", () => {
    const p = b.dataset.clear;
    $$(`[data-party="${p}"] input, [data-party="${p}"] select, [data-party="${p}"] textarea`).forEach((x) => { if (x.type !== "file") x.value = ""; delete x.dataset.touched; window.combo?.refresh(x); });
    $$(`[data-party="${p}"] .doc`).forEach(resetDoc);
  }));

  // private document uploads (only the signed-in team can open them)
  const resetDoc = (d) => { $("input[type=hidden]", d).value = ""; $(".doc-name", d).textContent = "No file chosen"; $(".doc-clear", d).hidden = true; };
  $$(".doc").forEach((d) => {
    const file = $("input[type=file]", d), name = $(".doc-name", d);
    file.addEventListener("change", async () => {
      const f = file.files[0];
      if (!f) return;
      name.textContent = "Uploading…";
      try {
        const up = await admin.upload(f);
        $("input[type=hidden]", d).value = `${up.id}:${up.name}`;
        name.textContent = up.name; $(".doc-clear", d).hidden = false;
      } catch (x) { resetDoc(d); admin.toast(x.message, "error"); }
      file.value = "";
    });
    $(".doc-clear", d).addEventListener("click", () => resetDoc(d));
  });

  // boxes
  const awbText = () => (el("custom_awb").checked && el("awb_no").value.trim()) || "AWB";
  const addBox = (focus) => {
    if (boxBody.rows.length >= 50) return;
    const tr = document.createElement("tr");
    const names = { l: "Length (cm)", b: "Breadth (cm)", h: "Height (cm)", actual: "Actual weight (kg)" };
    tr.innerHTML = `<td class="mono" data-l="Box AWB number" data-box-awb></td><td class="mono" data-l="Box no." data-no></td>`
      + ["l", "b", "h", "actual"].map((k) => `<td data-l="${names[k]}"><input class="input" type="number" min="0" step="0.1" inputmode="decimal" data-k="${k}" aria-label="${names[k]}"></td>`).join("")
      + `<td data-l="Volumetric (kg)" data-vol>0.00</td><td data-l="Charged (kg)"><b data-charged>0.00</b></td><td><button type="button" class="btn btn-sm" title="Remove box" data-remove>✕</button></td>`;
    boxBody.appendChild(tr);
    drawBoxes();
    if (focus) tr.querySelector("input").focus();
  };
  const drawBoxes = () => {
    const div = +el("divisor").value || 5000;
    let ta = 0, tv = 0, tc = 0;
    [...boxBody.rows].forEach((tr, i) => {
      const v = (k) => num(tr.querySelector(`[data-k="${k}"]`).value);
      const vol = Math.round((v("l") * v("b") * v("h") / div) * 100) / 100, charged = Math.ceil(Math.max(v("actual"), vol) * 2) / 2;
      tr.querySelector("[data-box-awb]").textContent = `${awbText()}-${i + 1}`;
      tr.querySelector("[data-no]").textContent = i + 1;
      tr.querySelector("[data-vol]").textContent = vol.toFixed(2);
      tr.querySelector("[data-charged]").textContent = charged.toFixed(2);
      tr.querySelector("[data-remove]").disabled = boxBody.rows.length === 1;
      ta += v("actual"); tv += vol; tc += charged;
    });
    $("[data-pieces]").textContent = boxBody.rows.length;
    $("[data-total-boxes]").value = boxBody.rows.length;
    $("[data-t-actual]").textContent = ta.toFixed(2);
    $("[data-t-vol]").textContent = tv.toFixed(2);
    $("[data-t-charged]").textContent = tc.toFixed(2);
    $$("[data-item-box]").forEach((s) => { const keep = s.value; s.innerHTML = [...boxBody.rows].map((_, i) => `<option>${i + 1}</option>`).join(""); s.value = Math.min(+keep || 1, boxBody.rows.length); });
  };
  boxBody.addEventListener("input", drawBoxes);
  boxBody.addEventListener("click", (e) => { if (e.target.closest("[data-remove]") && boxBody.rows.length > 1) { e.target.closest("tr").remove(); drawBoxes(); } });
  el("divisor").addEventListener("change", drawBoxes);
  $("[data-add-box]").addEventListener("click", () => addBox(true));
  $("[data-total-boxes]").addEventListener("change", (e) => {
    const n = Math.max(1, Math.min(50, Math.round(+e.target.value) || 1));
    while (boxBody.rows.length < n) addBox(false);
    while (boxBody.rows.length > n) boxBody.lastElementChild.remove();
    drawBoxes();
  });
  addBox(false); // (no focus: the page stays at the top)

  // shipment invoice items
  const addItem = (focus) => {
    if (itemBody.rows.length >= 200) return;
    const tr = document.createElement("tr");
    tr.innerHTML = `<td data-l="Box"><select class="input input-inline" data-item-box aria-label="Box"></select></td><td data-l="Description"><input class="input desc" data-i="description" aria-label="Description"></td>
      <td data-l="HS code"><input class="input" data-i="hs" maxlength="20" aria-label="HS code"></td>
      <td data-l="Quantity"><input class="input" type="number" min="0" step="1" value="1" inputmode="numeric" data-i="qty" aria-label="Quantity"></td>
      <td data-l="Unit value"><input class="input" type="number" min="0" step="0.01" inputmode="decimal" data-i="unit" aria-label="Unit value"></td>
      <td data-l="Total" data-line>0.00</td><td><button type="button" class="btn btn-sm" title="Remove item" data-remove-item>✕</button></td>`;
    itemBody.appendChild(tr);
    drawBoxes(); drawItems();
    if (focus) tr.querySelector(".desc").focus();
  };
  const drawItems = () => {
    let t = 0;
    [...itemBody.rows].forEach((tr) => { const line = num(tr.querySelector('[data-i="qty"]').value) * num(tr.querySelector('[data-i="unit"]').value); tr.querySelector("[data-line]").textContent = line.toFixed(2); t += line; });
    $("[data-items-total]").textContent = t.toFixed(2);
    $("[data-items-cur]").textContent = el("currency").value;
    if ($("[data-import-items]").checked) {
      el("content").value = [...new Set([...itemBody.rows].map((tr) => tr.querySelector('[data-i="description"]').value.trim()).filter(Boolean))].join(", ");
    }
  };
  itemBody.addEventListener("input", drawItems);
  itemBody.addEventListener("click", (e) => { if (e.target.closest("[data-remove-item]")) { e.target.closest("tr").remove(); drawItems(); } });
  el("currency").addEventListener("change", drawItems);
  $("[data-add-item]").addEventListener("click", () => addItem(true));
  $("[data-invoice-toggle]").addEventListener("change", (e) => { $("[data-invoice]").hidden = !e.target.checked; if (e.target.checked && !itemBody.rows.length) addItem(true); });
  $("[data-import-items]").addEventListener("change", (e) => {
    if (e.target.checked && !el("create_invoice").checked) { el("create_invoice").checked = true; $("[data-invoice]").hidden = false; if (!itemBody.rows.length) addItem(true); }
    el("content").readOnly = e.target.checked; drawItems();
  });

  // save (a sealed frame can't submit forms: the buttons save)
  const bad = (x) => (x.comboBtn || x).classList.add("bad");
  const save = async (btn) => {
    const then = btn.dataset.then;
    err.textContent = "";
    $$(".bad").forEach((x) => x.classList.remove("bad"));
    const missing = $$("[required]").filter((x) => !x.disabled && !String(x.value).trim());
    if (el("custom_awb").checked && !el("awb_no").value.trim()) missing.unshift(el("awb_no"));
    const boxes = [...boxBody.rows].map((tr) => Object.fromEntries(["l", "b", "h", "actual"].map((k) => [k, tr.querySelector(`[data-k="${k}"]`).value])));
    boxes.forEach((b, i) => { if (!(+b.actual > 0)) missing.push(boxBody.rows[i].querySelector('[data-k="actual"]')); });
    const items = el("create_invoice").checked ? [...itemBody.rows].map((tr) => ({ box: tr.querySelector("[data-item-box]").value,
      ...Object.fromEntries(["description", "hs", "qty", "unit"].map((k) => [k, tr.querySelector(`[data-i="${k}"]`).value])) })) : [];
    items.forEach((it, i) => { ["description", "qty", "unit"].forEach((k) => { if (!String(it[k]).trim()) missing.push(itemBody.rows[i].querySelector(`[data-i="${k}"]`)); }); });
    if (missing.length) {
      missing.forEach(bad);
      err.textContent = `Please fill in the ${missing.length} field${missing.length > 1 ? "s" : ""} marked in red.`;
      (missing[0].comboBtn || missing[0]).focus();
      return;
    }
    const values = {};
    [...form.elements].forEach((x) => {
      if (!x.name || x.type === "file") return;
      values[x.name] = x.type === "checkbox" ? x.checked : String(x.value).trim();
    });
    values.boxes = boxes;
    values.items = items;
    $$("button").forEach((b) => (b.disabled = true));
    const label = btn.innerHTML;
    btn.textContent = "Saving…";
    try {
      const made = await admin.run("create-shipment", values);
      admin.toast(`AWB ${made.awb_no} created.`, "success");
      admin.go(then === "label" ? `/admin/d/shipments/label?id=${made.id}&print=1` : `/admin/d/shipments/view?id=${made.id}`);
    } catch (x) {
      err.textContent = x.message.replace(/^\w+Error: /, "").replace(/ \(line \d+\)$/, "");
      $$("button").forEach((b) => (b.disabled = false));
      btn.innerHTML = label;
      drawBoxes();
    }
  };
  $$("[data-then]").forEach((b) => b.addEventListener("click", () => save(b)));
})();"""

# ---------------------------------------------------------------------------------------- view and label

VIEW_JS = r"""// One shipment: everything about it, with Print label.
(() => {
  window.scrollTo(0, 0);
  const { esc, kg, date, boxes, status } = window.ship;
  const box = document.querySelector("[data-ship-view]");
  const icon = (n) => (window.__ICONS__ || {})[n] || "";
  const id = +admin.query.id;
  if (!id) { box.innerHTML = '<div class="card empty">No shipment chosen. <a href="/admin/d/shipments">See all shipments</a>.</div>'; return; }
  const row = (k, v) => (v === "" || v === null || v === undefined || v === false ? "" : `<dt>${esc(k)}</dt><dd>${esc(v === true ? "Yes" : v)}</dd>`);
  const doc = (v) => { if (!v) return ""; const [fid, ...n] = String(v).split(":"); return `<button type="button" class="btn btn-sm" data-open="/admin/private/${esc(fid)}/">${esc(n.join(":") || "File")}</button>`; };
  const phone = (code, n) => (n ? `${code ? code + " " : ""}${n}` : "");
  const party = (p, e) => `<div class="party"><p><b>${esc(e[p + "_name"])}</b></p>${e[p + "_company"] ? `<p>${esc(e[p + "_company"])}</p>` : ""}
    <p>${esc(e[p + "_address"])}${e[p + "_address2"] ? ", " + esc(e[p + "_address2"]) : ""}</p>
    <p>${esc([e[p + "_city"], e[p + "_state"], p === "receiver" ? e.receiver_state_code : "", e[p + "_postcode"]].filter(Boolean).join(", "))}</p>
    <p><b>${esc(e[p + "_country"])}</b></p>
    <p class="muted">Tel: ${esc(phone(e[p + "_phone_code"], e[p + "_phone"]))}${p === "receiver" && e.receiver_phone2 ? " · " + esc(phone(e.receiver_phone2_code, e.receiver_phone2)) : ""}${e[p + "_email"] ? " · " + esc(e[p + "_email"]) : ""}</p>
    ${e[p + "_doc_type"] || e[p + "_doc_number"] ? `<p class="muted">${esc(e[p + "_doc_type"] || "Document")} ${esc(e[p + "_doc_number"] || "")}</p>` : ""}
    ${e[p + "_doc_front"] || e[p + "_doc_back"] ? `<p class="docs">${doc(e[p + "_doc_front"])} ${doc(e[p + "_doc_back"])}</p>` : ""}</div>`;
  admin.get("shipments", id).then((e) => {
    if (!e) { box.innerHTML = '<div class="card empty">This shipment no longer exists.</div>'; return; }
    const b = boxes(e);
    let items = [];
    try { items = JSON.parse(e.items || "[]"); } catch { items = []; }
    box.innerHTML = `
      <section class="card v-head">
        <div class="grow"><p class="muted" style="margin:0">Air waybill no.${e.custom_awb ? " (custom)" : ""}</p><h2 class="mono">${esc(e.awb_no)}</h2>
          <p style="margin:6px 0 0">${status(e.status)} <span class="muted">· booked ${esc(date(e.created_at))}${e.booked_by ? " by " + esc(e.booked_by) : ""}</span></p></div>
        <svg data-barcode="${esc(e.awb_no)}"></svg>
        <a class="btn" href="/admin/d/shipments">Back</a>
        <a class="btn btn-red" href="/admin/d/shipments/label?id=${e.id}&print=1">${icon("printer")} Print label</a>
      </section>
      <div class="v-grid">
        <section class="card card-pad"><h3>Consignor (shipper)</h3>${party("shipper", e)}</section>
        <section class="card card-pad"><h3>Consignee (receiver)</h3>${party("receiver", e)}</section>
        <section class="card card-pad"><h3>Shipment</h3><dl class="kv">
          ${row("Company", e.company)}${row("Billing company", e.billing_company)}${row("Agency", e.agency)}${row("Cash", e.cash)}
          ${row("Hub", e.hub)}${row("Vendor", e.vendor)}${row("Service", e.service)}${row("Product type", e.product_type)}
          ${row("Incoterms", e.incoterms)}${row("Shipment terms", e.shipment_terms)}
          ${row("Shipment value", e.shipment_value !== null && e.shipment_value !== undefined ? `${(+e.shipment_value).toFixed(2)} ${e.currency || ""}` : "")}
          ${row("Reason for export", e.reason)}${row("Forwarding no.", e.forwarding_number)}${row("Reference", e.reference)}${row("Ref no. 1", e.ref_no_1)}${row("Ref no. 2", e.ref_no_2)}${row("Ref no. 3", e.ref_no_3)}
          ${row("Content", e.content)}${row("Special instruction", e.special_instruction)}
          ${row("Total boxes", e.box_count)}${row("Actual weight", kg(e.actual_weight) + " kg")}${row("Volumetric weight", kg(e.volumetric_weight) + " kg")}
          ${row("Charged weight", kg(e.charged_weight) + " kg")}</dl></section>
      </div>
      <section class="card v-boxes"><div class="card-head"><h2>Box detail</h2><span class="muted">Dividing factor ${esc(e.divisor || 5000)}</span></div>
        <div class="scroll"><table class="grid"><tr><th>Box AWB number</th><th>Box no.</th><th>L × B × H (cm)</th><th>Actual (kg)</th><th>Volumetric (kg)</th><th>Charged (kg)</th></tr>
        ${b.map((x) => `<tr><td class="mono">${esc(e.awb_no)}-${esc(x.no)}</td><td>${esc(x.no)}</td><td>${esc(x.l)} × ${esc(x.b)} × ${esc(x.h)}</td><td>${kg(x.actual)}</td><td>${kg(x.vol)}</td><td><b>${kg(x.charged)}</b></td></tr>`).join("")
          || '<tr><td colspan="6" class="empty">No box details.</td></tr>'}</table></div></section>
      ${items.length ? `<section class="card v-boxes"><div class="card-head"><h2>Shipment invoice</h2><span class="muted">Total ${(+e.invoice_total || 0).toFixed(2)} ${esc(e.currency || "")}</span></div>
        <div class="scroll"><table class="grid"><tr><th>Box</th><th>Description</th><th>HS code</th><th>Quantity</th><th>Unit value</th><th>Total</th></tr>
        ${items.map((x) => `<tr><td>${esc(x.box)}</td><td>${esc(x.description)}</td><td>${esc(x.hs)}</td><td>${esc(x.qty)}</td><td>${(+x.unit).toFixed(2)}</td><td><b>${(+x.total).toFixed(2)}</b></td></tr>`).join("")}</table></div></section>` : ""}`;
    window.drawBarcodes && window.drawBarcodes();
    box.querySelectorAll("[data-open]").forEach((b) => b.addEventListener("click", () => admin.open(b.dataset.open)));
  }, (x) => (box.innerHTML = `<div class="card empty error">${esc(x.message)}</div>`));
})();"""

LABEL_JS = r"""// The A4 shipment label. ?print=1 opens the print window by itself.
(() => {
  const { esc, kg, day, boxes } = window.ship;
  const sheet = document.querySelector("[data-label]");
  const id = +admin.query.id;
  document.querySelector("[data-print]").addEventListener("click", () => window.print());
  if (id) document.querySelector("[data-back]").setAttribute("href", `/admin/d/shipments/view?id=${id}`);
  if (!id) { sheet.innerHTML = '<p>No shipment chosen.</p>'; return; }
  const phone = (code, n) => (n ? `${code ? code + " " : ""}${n}` : "");
  const party = (p, e) => `<p class="name">${esc(e[p + "_name"])}</p>${e[p + "_company"] ? `<p>${esc(e[p + "_company"])}</p>` : ""}
    <p>${esc(e[p + "_address"])}</p>${e[p + "_address2"] ? `<p>${esc(e[p + "_address2"])}</p>` : ""}
    <p>${esc([e[p + "_city"], e[p + "_state"], p === "receiver" ? e.receiver_state_code : "", e[p + "_postcode"]].filter(Boolean).join(", "))}</p>
    <p class="country">${esc(e[p + "_country"])}</p><p>Tel: ${esc(phone(e[p + "_phone_code"], e[p + "_phone"]))}${p === "receiver" && e.receiver_phone2 ? " / " + esc(phone(e.receiver_phone2_code, e.receiver_phone2)) : ""}</p>`;
  const cell = (k, v, cls = "") => `<div class="l-cell ${cls}"><small>${esc(k)}</small><b>${esc(v ?? "—") || "—"}</b></div>`;
  admin.get("shipments", id).then((e) => {
    if (!e) { sheet.innerHTML = "<p>This shipment no longer exists.</p>"; return; }
    document.title = `AWB ${e.awb_no}`;
    const b = boxes(e);
    sheet.innerHTML = `
      <div class="l-head">
        <div><div class="l-logo">{logo}</div><div class="l-company">{company}</div></div>
        <div class="l-awb"><small>Air waybill no.</small><b>${esc(e.awb_no)}</b><svg data-barcode="${esc(e.awb_no)}"></svg></div>
      </div>
      <div class="l-parties">
        <div class="l-party"><h4>From (shipper)</h4>${party("shipper", e)}</div>
        <div class="l-party"><h4>To (receiver)</h4>${party("receiver", e)}</div>
      </div>
      <div class="l-cells">
        ${cell("Date", day(e.created_at))}${cell("Origin", e.shipper_country)}${cell("Destination", e.receiver_country, "l-dest")}${cell("Boxes", e.box_count)}
        ${cell("Actual weight", kg(e.actual_weight) + " kg")}${cell("Volumetric weight", kg(e.volumetric_weight) + " kg")}${cell("Charged weight", kg(e.charged_weight) + " kg")}
        ${cell("Declared value", `${(+e.shipment_value || 0).toFixed(2)} ${e.currency || ""}`)}
        ${cell("Contents", e.content, "wide")}${cell("Service", e.service)}${cell("Product type", e.product_type || "—")}
        ${cell("Hub", e.hub)}${cell("Incoterms / terms", [e.incoterms, e.shipment_terms].filter(Boolean).join(" / ") || "—")}${cell("Forwarding no.", e.forwarding_number || "—")}${cell("Reference", [e.reference, e.ref_no_1, e.ref_no_2, e.ref_no_3].filter(Boolean).join(" / ") || "—")}
      </div>
      <table class="l-boxes"><tr><th>Box no.</th><th>L × B × H (cm)</th><th>Actual (kg)</th><th>Volumetric (kg)</th><th>Charged (kg)</th></tr>
        ${b.map((x) => `<tr><td><b>${esc(e.awb_no)}-${esc(x.no)}</b></td><td>${esc(x.l)} × ${esc(x.b)} × ${esc(x.h)}</td><td>${kg(x.actual)}</td><td>${kg(x.vol)}</td><td>${kg(x.charged)}</td></tr>`).join("")}</table>
      ${e.special_instruction ? `<p class="l-note"><b>Special instruction:</b> ${esc(e.special_instruction)}</p>` : ""}
      <p class="l-note">The shipper confirms that the details above are correct and that this shipment contains no prohibited or dangerous goods.</p>
      <div class="l-sign"><div>Shipper signature and date</div><div>Received by ({site})</div><div>Receiver signature and date</div></div>`;
    window.drawBarcodes && window.drawBarcodes();
    if (admin.query.print) setTimeout(() => window.print(), 400);
  }, (x) => (sheet.innerHTML = `<p>${esc(x.message)}</p>`));
})();"""


# ---------------------------------------------------------------------------------------- any form's data

DATA_HTML = """<x-if test="query.form">
<section class="card" data-dt data-form="{{ query.form }}"><div class="empty">Loading…</div></section>
<x-else>
<div class="dt-grid">
  <x-for each="forms" as="f"><x-if test="f.slug != 'shipments'">
  <a class="card card-pad dt-pick" href="/admin/d/data?form={{ f.slug }}"><b>{{ f.name }}</b>
    <span class="muted">{{ f.total|number }} entries<x-if test="f.unread > 0"> · {{ f.unread }} new</x-if></span></a>
  </x-if></x-for>
</div>
</x-if>"""

DATA_CSS = """.dt-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr)); gap: 14px; }
.dt-pick { display: grid; gap: 4px; text-decoration: none; border-top: 3px solid var(--red); }
.dt-pick b { color: var(--navy); font-size: 15px; }
.dt-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; padding: 14px 18px; border-bottom: 1px solid var(--line); }
.dt-bar h2 { flex: 1; min-width: 160px; margin: 0; font-size: 16px; }
.dt-bar .input { width: 240px; }
.dt-table tbody tr { cursor: pointer; }
.dt-table td { max-width: 280px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dt-foot { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; padding: 12px 18px; }
@media (max-width: 560px) { .dt-bar .input { width: 100%; } .dt-table td { max-width: none; } }"""

DATA_JS = r"""// Any form's entries, 25 at a time (never everything): search, paging, click a row to open it.
(() => {
  const box = document.querySelector("[data-dt]");
  if (!box) return;
  const { esc } = window.ship;
  const slug = box.dataset.form;
  const form = (admin.data.forms || []).find((f) => f.slug === slug);
  if (!form) { box.innerHTML = '<div class="empty">This list no longer exists.</div>'; return; }
  const show = (v, f) => {
    if (v === null || v === undefined || v === "") return '<span class="muted">—</span>';
    if (typeof v === "boolean") return v ? "Yes" : "No";
    if (Array.isArray(v)) return esc(v.map((x) => (x && typeof x === "object" ? x.label || x.title || x.id : x)).join(", "));
    if (typeof v === "object") return esc(v.label || v.title || v.name || v.id || "");
    if (f && f.type === "richtext") return esc(String(v).replace(/<[^>]+>/g, " ").slice(0, 120));
    if (/^\d{4}-\d\d-\d\dT/.test(v)) return esc(window.ship.date(v));
    return esc(v);
  };
  const fields = form.fields || [];
  const cols = fields.filter((f) => !["textarea", "richtext", "image", "file", "link", "links"].includes(f.type)).slice(0, 5);
  const searchKey = (fields.find((f) => ["text", "email", "phone", "slug"].includes(f.type)) || {}).key;
  const size = 25;
  let offset = 0, q = "", timer;
  box.innerHTML = `<div class="dt-bar"><h2>${esc(form.name)}</h2>
      ${searchKey ? `<input class="input" type="search" placeholder="Search ${esc((fields.find((f) => f.key === searchKey) || {}).label || "")}" data-q>` : ""}
      <a class="btn btn-red" href="/admin/d/data/entry?form=${encodeURIComponent(slug)}">+ Add</a></div>
    <div class="scroll"><table class="grid cards dt-table"><thead><tr>${cols.map((c) => `<th>${esc(c.label)}</th>`).join("")}<th>Added</th></tr></thead>
      <tbody data-rows><tr><td class="empty">Loading…</td></tr></tbody></table></div>
    <div class="dt-foot"><span class="muted" data-info></span><span><button type="button" class="btn btn-sm" data-prev>Previous</button> <button type="button" class="btn btn-sm" data-next>Next</button></span></div>`;
  const rows = box.querySelector("[data-rows]"), info = box.querySelector("[data-info]");
  const prev = box.querySelector("[data-prev]"), next = box.querySelector("[data-next]");
  const load = async () => {
    const where = q && searchKey ? { [searchKey + "__icontains"]: q } : {};
    try {
      const [list, total] = await Promise.all([admin.find(slug, { where, limit: size, offset }), admin.count(slug, where)]);
      rows.innerHTML = list.length ? list.map((r) => `<tr data-id="${r.id}">${cols.map((c) => `<td data-l="${esc(c.label)}">${show(r[c.key], c)}</td>`).join("")}<td data-l="Added" class="muted">${esc(window.ship.date(r.created_at))}</td></tr>`).join("")
        : `<tr><td class="empty" colspan="${cols.length + 1}">Nothing here yet.</td></tr>`;
      info.textContent = total ? `${offset + 1}–${offset + list.length} of ${total.toLocaleString()}` : "0 entries";
      prev.disabled = offset === 0; next.disabled = offset + size >= total;
    } catch (x) { info.textContent = x.message; }
  };
  rows.addEventListener("click", (e) => { const tr = e.target.closest("tr[data-id]"); if (tr) admin.go(`/admin/d/data/entry?form=${encodeURIComponent(slug)}&id=${tr.dataset.id}`); });
  prev.addEventListener("click", () => { offset = Math.max(0, offset - size); load(); });
  next.addEventListener("click", () => { offset += size; load(); });
  const input = box.querySelector("[data-q]");
  if (input) input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => { q = input.value.trim(); offset = 0; load(); }, 350); });
  load();
})();"""

ENTRY_HTML = """<section class="card" data-ee><div class="empty">Loading…</div></section>"""

ENTRY_CSS = """.ee-fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 280px), 1fr)); gap: 14px; padding: 18px; }
.ee-fields .wide { grid-column: 1 / -1; }
.ee-checks { display: flex; flex-wrap: wrap; gap: 6px 14px; font-weight: 500; }
.ee-ro { padding: 8px 10px; border-radius: 8px; background: #f7f8fc; color: var(--muted); font-weight: 500; overflow-wrap: anywhere; }
.ee-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 14px 18px; border-top: 1px solid var(--line); }
.ee-actions .error { flex: 1; min-width: 200px; margin: 0; }
@media (max-width: 560px) { .ee-actions .btn { flex: 1; } .ee-actions .error { flex-basis: 100%; } }"""

ENTRY_JS = r"""// One entry of any form: open, change, add or delete it (the server checks every value like the form does).
(() => {
  window.scrollTo(0, 0);
  const box = document.querySelector("[data-ee]");
  if (!box) return;
  const { esc } = window.ship;
  const slug = admin.query.form, id = +admin.query.id || null;
  const form = (admin.data.forms || []).find((f) => f.slug === slug);
  if (!form) { box.innerHTML = '<div class="empty">This list no longer exists.</div>'; return; }
  const back = `/admin/d/data?form=${encodeURIComponent(slug)}`;
  const READ_ONLY = ["image", "file", "link", "links", "richtext"];
  const control = (f, v) => {
    const name = `name="${esc(f.key)}"`, req = f.required ? " required" : "";
    if (READ_ONLY.includes(f.type)) {
      const text = Array.isArray(v) ? v.map((x) => (x && typeof x === "object" ? x.label || x.title || x.id : x)).join(", ")
        : v && typeof v === "object" ? v.label || v.title || v.id : f.type === "richtext" ? String(v ?? "").replace(/<[^>]+>/g, " ") : v;
      return `<div class="ee-ro">${esc(text || "—")}</div>`;
    }
    if (f.type === "textarea") return `<textarea class="input" rows="4" ${name}${req}>${esc(v)}</textarea>`;
    if (f.type === "checkbox") return `<label class="tick"><input type="checkbox" ${name} ${v ? "checked" : ""}> Yes</label>`;
    const opts = f.options || [];
    if (f.type === "select") return `<select class="input" ${name} data-combo${req}><option value=""></option>${opts.map((o) => `<option ${o === v ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`;
    if (f.type === "checkboxes") {
      const on = Array.isArray(v) ? v : [];
      return `<span class="ee-checks">${opts.map((o) => `<label class="tick"><input type="checkbox" data-multi="${esc(f.key)}" value="${esc(o)}" ${on.includes(o) ? "checked" : ""}> ${esc(o)}</label>`).join("")}</span>`;
    }
    const t = { number: "number", email: "email", date: "date", url: "url", phone: "tel" }[f.type] || "text";
    return `<input class="input" type="${t}" ${name} value="${esc(v)}"${req}${t === "number" ? ' step="any" inputmode="decimal"' : ""}>`;
  };
  const draw = (entry) => {
    box.innerHTML = `<div class="card-head"><h2>${esc(form.name)} · ${id ? "#" + id : "new"}</h2></div>
      <div class="ee-fields">${form.fields.map((f) => `<${READ_ONLY.includes(f.type) || f.type === "checkboxes" ? "div" : "label"} class="field${["textarea", "richtext", "checkboxes"].includes(f.type) ? " wide" : ""}">
        <span>${esc(f.label)}${f.required ? " <i>*</i>" : ""}</span>${control(f, entry[f.key])}</${READ_ONLY.includes(f.type) || f.type === "checkboxes" ? "div" : "label"}>`).join("")}</div>
      <div class="ee-actions"><p class="error" data-error role="alert"></p><a class="btn" href="${back}">Back</a>
        ${id ? '<button type="button" class="btn" data-delete>Delete</button>' : ""}<button type="button" class="btn btn-red" data-save>${id ? "Save" : "Add"}</button></div>`;
    window.combo && window.combo.init(box);
    const err = box.querySelector("[data-error]");
    box.querySelector("[data-save]").addEventListener("click", async (e) => {
      const values = {};
      form.fields.forEach((f) => {
        if (READ_ONLY.includes(f.type)) return; // kept as they are
        const multi = box.querySelectorAll(`[data-multi="${f.key}"]`);
        if (f.type === "checkboxes") { values[f.key] = [...multi].filter((x) => x.checked).map((x) => x.value); return; }
        const el = box.querySelector(`[name="${f.key}"]`);
        if (el) values[f.key] = el.type === "checkbox" ? el.checked : el.value.trim();
      });
      e.target.disabled = true; err.textContent = "";
      try {
        const saved = id ? await admin.update(slug, id, values) : await admin.create(slug, values);
        admin.toast(id ? "Saved." : "Added.", "success");
        admin.go(id ? back : `/admin/d/data/entry?form=${encodeURIComponent(slug)}&id=${saved.id}`);
      } catch (x) { err.textContent = x.message; e.target.disabled = false; }
    });
    const del = box.querySelector("[data-delete]");
    if (del) del.addEventListener("click", async () => {
      if (!del.dataset.sure) { del.dataset.sure = "1"; del.textContent = "Click again to delete"; return; }
      try { await admin.delete(slug, [id]); admin.toast("Deleted.", "success"); admin.go(back); } catch (x) { err.textContent = x.message; }
    });
  };
  if (!id) { draw({}); return; }
  admin.get(slug, id).then((e) => (e ? draw(e) : (box.innerHTML = '<div class="empty">This entry no longer exists.</div>')),
    (x) => (box.innerHTML = `<div class="empty error">${esc(x.message)}</div>`));
})();"""
