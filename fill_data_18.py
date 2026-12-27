# -*- coding: utf-8 -*-
"""Demo data for a test database on Odoo 18 or 19 Community, Egyptian company flavour.

Run it through the Odoo shell, no imports of odoo needed:

    odoo-bin shell -c odoo.conf -d <db> < fill_data.py

The same file runs on 18 and on 19. The field names that moved between the two
versions (product_uom -> product_uom_id on order lines, hr.employee.version_id
against hr.contract, mrp.production.lot_producing_ids, crm.lead.won_status,
the required name on stock.move) are picked from the model itself at run time,
so nothing has to be edited before pointing it at either version.

The script only uses core Odoo apps. Nothing in it depends on a custom module:
no theme, no localisation add-on of ours, no dashboard. If an app is missing on
the database, its section is skipped with a line in the output instead of
crashing the run.

What it fills, in order:

1.  the company itself (Egypt, EGP) and its VAT taxes (14% when the chart has it)
2.  customers, vendors and suppliers, all Egyptian, with Arabic names
3.  products: raw materials, packaging, semi-finished and finished goods,
    trading goods and a service, with purchase / manufacture / sale flags,
    costs, prices, and lot tracking on the items that need it
4.  three warehouses with short codes, their sub-locations and barcodes
5.  opening stock per product and location, with lots where the product is tracked
6.  purchasing: RFQs, confirmed purchase orders, vendor receipts (one partial
    with a backorder), vendor bills and one paid bill
7.  manufacturing: work centres, routings, multi-level BoMs, and manufacturing
    orders in draft / confirmed / in progress / done, with real component
    consumption and finished goods receipt
8.  sales: quotations, confirmed sale orders, deliveries (one partial with a
    backorder), customer invoices and payments
9.  the rest of the warehouse movements: internal transfers between warehouses
    and between sub-locations, scrap, physical inventory adjustments and a
    customer return
10. HR: departments, job positions, employees with contract versions and wages,
    leave requests (approved and pending) and attendance
11. fleet: vehicle brands and models, vehicles with drivers, insurance and
    leasing contracts, service log entries and odometer readings
12. accounting: two manual adjustment entries so the ledger is not empty
13. CRM: leads and opportunities over the default pipeline stages, with
    salespeople, expected revenue, priorities and scheduled activities

Everything is Egyptian on purpose: EGP, 14% VAT, Arabic names, Egyptian cities
and phone numbers, prices and wages that make sense together.

Safe to run twice: every section looks for its own records first and only
creates what is missing. Every risky block runs inside a savepoint, so one
failure is rolled back on its own instead of leaving the run half done. The
script commits at the end - the Odoo shell rolls back on exit otherwise.

Nothing here touches a live database: point it at a test database only.
"""

import random
from datetime import date, datetime, timedelta

TODAY = date.today()
random.seed(20261214)

# markers used to recognise our own records on a second run
CUST_REF = "DEMO-CUST"
VEND_REF = "DEMO-VEND"
PO_MARK = "DEMO-PO"
SO_MARK = "DEMO-SO"
MO_MARK = "DEMO-MO"
INT_MARK = "DEMO-INT"
SCRAP_MARK = "DEMO-SCRAP"
RET_MARK = "DEMO-RET"
ACC_MARK = "DEMO-ACC"
BOM_MARK = "DEMO-BOM"
FLEET_MARK = "DEMO-FLEET"
CRM_MARK = "DEMO-CRM"

SKIPPED = []
STATS = {}


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------
def log(message):
    print(message)


def skipped(message):
    SKIPPED.append(message)
    log("   - اتخطى: %s" % message)


def ago(days):
    return TODAY - timedelta(days=days)


def when(day, hour=10, minute=0):
    return datetime(day.year, day.month, day.day, hour, minute, 0)


def attempt(label, callback, default=None):
    """Run one block inside a savepoint so its failure cannot break the run."""
    try:
        with env.cr.savepoint():
            return callback()
    except Exception as error:  # noqa: BLE001 - demo script, never die halfway
        log("   ! %s اتخطى (%s)" % (label, error))
        return default


def money(low, high):
    return round(random.uniform(low, high), 2)


def pick(sequence):
    return random.choice(list(sequence))


def has(model):
    return model in env


def find(model, domain, limit=1):
    if not has(model):
        return None
    return env[model].search(domain, limit=limit)


def field_ok(model, name):
    return model in env and name in env[model]._fields


def only_fields(model, values):
    """Drop values for fields that a module we do not have would have added."""
    if model not in env:
        return values
    fields = env[model]._fields
    return {key: value for key, value in values.items() if key in fields}


def create(model, values):
    return env[model].create(only_fields(model, values))


def uom_values(model, uom):
    """The uom field of a model, whichever name this version gave it.

    19 renamed the uom field of sale/purchase order lines, BoM lines, scrap and
    move lines to ``product_uom_id``; 18 still calls them ``product_uom`` and
    stock.move keeps ``product_uom`` on both. Ask the model instead of the
    version number, so a mixed database still works.
    """
    if model in env and "product_uom_id" in env[model]._fields:
        return {"product_uom_id": uom.id}
    return {"product_uom": uom.id}


def tax_values(model, taxes):
    """The tax field of an order line: 19 tax_ids, 18 tax_id (sale) or taxes_id (purchase)."""
    for name in ("tax_ids", "taxes_id", "tax_id"):
        if field_ok(model, name):
            return {name: taxes}
    return {}


def move_values(product, quantity, source, destination, day):
    """One stock.move inside a transfer. 18 wants a description on the move."""
    values = {
        "product_id": product.id,
        "product_uom_qty": quantity,
        "location_id": source.id,
        "location_dest_id": destination.id,
        "date": when(day, 9),
    }
    values.update(uom_values("stock.move", product.uom_id))
    if field_ok("stock.move", "name"):
        values["name"] = product.name
    return values


def lead_status(lead):
    """won / lost / pending for a CRM record on both versions.

    19 keeps a ``won_status`` field; 18 has no such field, so the stage and the
    archive flag carry the same information.
    """
    if not field_ok("crm.lead", "won_status"):
        if not lead.active:
            return "lost"
        if lead.stage_id and lead.stage_id.is_won:
            return "won"
        return "pending"
    return lead.won_status


def already_done(key):
    """A one-shot marker for sections that leave no natural key behind."""
    if "ir.config_parameter" not in env:
        return False
    return bool(env["ir.config_parameter"].sudo().get_param("fill_data.%s" % key))


def mark_done(key):
    if "ir.config_parameter" in env:
        env["ir.config_parameter"].sudo().set_param("fill_data.%s" % key, str(TODAY))


def need(*models):
    """True when every model in the list is installed on this database."""
    missing = [model for model in models if model not in env]
    if missing:
        skipped("محتاج موديول %s" % ", ".join(missing))
        return False
    return True


# --------------------------------------------------------------------------
# Egyptian data pools
# --------------------------------------------------------------------------
EG_CITIES = [
    "القاهرة", "الجيزة", "طنطا", "المنصورة", "الإسكندرية", "الزقازيق",
    "بنها", "دمياط", "الفيوم", "سوهاج", "المنيا", "أسيوط", "كفر الشيخ",
    "شبرا الخيمة", "المحلة الكبرى", "دمنهور",
]

EG_STREETS = [
    "شارع الجيش", "شارع البحر", "شارع سعد زغلول", "شارع الجمهورية",
    "شارع المديرية", "شارع النيل", "شارع بورسعيد", "شارع التحرير",
    "شارع الجلاء", "شارع أحمد ماهر",
]

AR_FIRST = [
    ("أحمد", "ahmed"), ("محمد", "mohamed"), ("مصطفى", "mostafa"),
    ("إبراهيم", "ibrahim"), ("خالد", "khaled"), ("طارق", "tarek"),
    ("هشام", "hesham"), ("وليد", "walid"), ("سامح", "sameh"),
    ("رضا", "reda"), ("عمر", "omar"), ("كريم", "karim"),
    ("محمود", "mahmoud"), ("شريف", "sherif"), ("نورهان", "nourhan"),
    ("هبة", "heba"), ("سارة", "sara"), ("منى", "mona"),
    ("أسماء", "asmaa"), ("مي", "mai"), ("دعاء", "doaa"),
    ("شيماء", "shaimaa"), ("إيمان", "eman"), ("يوسف", "youssef"),
]

AR_FAMILY = [
    ("شعيب", "shoaib"), ("عبد الرحمن", "abdelrahman"), ("السيد", "elsayed"),
    ("الشرقاوي", "elsharkawy"), ("النجار", "elnaggar"), ("الحديدي", "elhadidy"),
    ("عبد العاطي", "abdelaty"), ("الغزالي", "elghazaly"), ("الشامي", "elshamy"),
    ("بدوي", "badawy"), ("سليمان", "soliman"), ("العشري", "elashry"),
    ("الطحاوي", "eltahawy"), ("مرسي", "morsy"), ("الجندي", "elgendy"),
    ("الفقي", "elfeky"), ("حسنين", "hassanin"), ("عبد الحميد", "abdelhamid"),
]

AR_COMPANY_NAMES = [
    "النيل", "الدلتا", "الوفاء", "الأمل", "الصفا", "الوادي", "الشرق",
    "المروة", "البركة", "طيبة", "حورس", "سيناء", "الريف", "النخيل",
    "الزهراء", "الوطنية", "المصرية", "السلام", "الأندلس", "الفراعنة",
]

AR_COMPANY_PATTERNS = [
    ("شركة %s للبذور والتقاوي", "seeds"),
    ("شركة %s للاستثمار الزراعي", "agri"),
    ("مؤسسة %s للتجارة والتوريدات", "trading"),
    ("شركة %s للتعبئة والتغليف", "packing"),
    ("شركة %s للتوريدات الزراعية", "supplies"),
    ("مصنع %s للمستلزمات الزراعية", "industry"),
    ("شركة %s للتنمية الزراعية", "development"),
]

LATIN_SLUGS = [
    "nil", "delta", "wafa", "amal", "safa", "wadi", "sharq", "marwa",
    "baraka", "tiba", "horus", "sinai", "reef", "nakhl", "zahra", "wataniya",
    "masriya", "salam", "andalus", "pharaohs",
]

EMAIL_DOMAINS = [
    "gmail.com", "yahoo.com", "outlook.com", "hotmail.com",
]

COMPANY_MAIL_DOMAINS = [
    "agri-eg.com", "nile-seeds.com.eg", "delta-farms.com", "green-egypt.net",
    "agro-supply.com.eg", "eltaqawy.com",
]


def arabic_person():
    first, first_latin = pick(AR_FIRST)
    family, family_latin = pick(AR_FAMILY)
    return "%s %s" % (first, family), "%s.%s" % (first_latin, family_latin)


def arabic_company():
    pattern, kind = pick(AR_COMPANY_PATTERNS)
    name = pick(AR_COMPANY_NAMES)
    slug = pick(LATIN_SLUGS)
    return pattern % name, "%s-%s" % (slug, kind)


def person_email(latin):
    return "%s%d@%s" % (latin, random.randint(11, 99), pick(EMAIL_DOMAINS))


def company_email(slug):
    return "info@%s" % slug if random.random() < 0.5 else "sales@%s.%s" % (
        slug, pick(COMPANY_MAIL_DOMAINS)
    )


def eg_phone():
    return "+20 1%d %03d %04d" % (
        random.randint(0, 2), random.randint(100, 999), random.randint(1000, 9999)
    )


def eg_address():
    return "%d %s، %s" % (
        random.randint(3, 90), pick(EG_STREETS), pick(EG_CITIES)
    )


def plate():
    letters = pick(["ط ص ع", "ط ر ب", "ط ن ج", "ط ع د", "ط س ف", "ط ق ه", "ط م ل"])
    return "%s %d" % (letters, random.randint(1000, 9999))


# --------------------------------------------------------------------------
# 0) company + VAT taxes
# --------------------------------------------------------------------------
def ensure_company():
    """Make the database look Egyptian: EGP, Egypt, a sensible company name."""
    company = env.company
    egp = env.ref("base.EGP", raise_if_not_found=False)
    egypt = env.ref("base.eg", raise_if_not_found=False)
    posted = env["account.move"].search_count([("state", "=", "posted")]) if has("account.move") else 0
    if posted:
        log("   الشركة فيها قيود مرحّلة - مش هغيّر عملتها ولا بلدها")
        return company
    if not egp or not egypt:
        skipped("مفيش جنيه مصري أو مصر في قاعدة البيانات")
        return company
    values = {}
    if company.currency_id.id != egp.id:
        values["currency_id"] = egp.id
    if company.country_id.id != egypt.id:
        values["country_id"] = egypt.id
    if company.name in ("My Company", "شركتي", "YourCompany", "شركة"):
        values["name"] = "شركة النيل للتقاوي والبذور"
    if values:
        def apply():
            company.write(values)
            return True

        if attempt("تحويل الشركة لمصر والجنيه المصري", apply):
            log("   الشركة: %s - %s - %s" % (
                company.name, company.country_id.name, company.currency_id.name
            ))
    return company


def vat_taxes():
    """Return the 14% Egyptian VAT taxes, falling back to the company defaults."""
    if not has("account.tax"):
        return None, None
    domain = [
        ("company_id", "=", env.company.id),
        ("amount_type", "=", "percent"),
        ("amount", ">", 0),
        ("name", "not ilike", "WH"),
    ]
    sale = env["account.tax"].search(
        domain + [("type_tax_use", "=", "sale"), ("amount", "=", 14.0)], limit=1
    ) or env.company.account_sale_tax_id
    purchase = env["account.tax"].search(
        domain + [("type_tax_use", "=", "purchase"), ("amount", "=", 14.0)], limit=1
    ) or env.company.account_purchase_tax_id
    if not sale or not purchase:
        sale = sale or env["account.tax"].search(
            [("type_tax_use", "=", "sale"), ("company_id", "=", env.company.id)], limit=1
        )
        purchase = purchase or env["account.tax"].search(
            [("type_tax_use", "=", "purchase"), ("company_id", "=", env.company.id)], limit=1
        )
    return sale, purchase


# --------------------------------------------------------------------------
# 1) partners
# --------------------------------------------------------------------------
VENDOR_PLAN = [
    ("seeds", "مورد بذور خام", 3),
    ("chem", "مورد مستلزمات كيماوية", 2),
    ("pack", "مورد تعبئة وتغليف", 2),
    ("peat", "مورد بيتموس ومستلزمات مشاتل", 1),
    ("freight", "شركة نقل وشحن", 1),
    ("fuel", "محطة وقود", 1),
    ("workshop", "ورشة صيانة سيارات", 1),
    ("insurance", "شركة تأمين", 1),
    ("leasing", "شركة تمويل وتأجير سيارات", 1),
    ("services", "مورد خدمات ومقاولات", 2),
]


def ensure_partners(company):
    customers = env["res.partner"].search([("ref", "=like", CUST_REF + "-%")])
    if not customers:
        made = env["res.partner"]
        for index in range(14):
            name, slug = arabic_company()
            made |= create("res.partner", {
                "name": name,
                "company_type": "company",
                "email": "info@%s.%s" % (slug, pick(COMPANY_MAIL_DOMAINS)),
                "phone": eg_phone(),
                "street": eg_address(),
                "city": pick(EG_CITIES),
                "country_id": company.country_id.id,
                "customer_rank": 1,
                "ref": "%s-%02d" % (CUST_REF, index + 1),
            })
        customers = made
    log("   %d عميل" % len(customers))

    vendors = {}
    for key, label, count in VENDOR_PLAN:
        partners = env["res.partner"].search([("ref", "=", "%s-%s" % (VEND_REF, key))])
        if not partners:
            made = env["res.partner"]
            for _index in range(count):
                name, slug = arabic_company()
                made |= create("res.partner", {
                    "name": name,
                    "company_type": "company",
                    "email": "info@%s.%s" % (slug, pick(COMPANY_MAIL_DOMAINS)),
                    "phone": eg_phone(),
                    "street": eg_address(),
                    "city": pick(EG_CITIES),
                    "country_id": company.country_id.id,
                    "supplier_rank": 5,
                    "ref": "%s-%s" % (VEND_REF, key),
                })
            partners = made
        vendors[key] = partners
    total_vendors = sum(len(value) for value in vendors.values())
    log("   %d مورد" % total_vendors)
    return customers, vendors


# --------------------------------------------------------------------------
# 2) products
# --------------------------------------------------------------------------
# code, arabic name, kind, uom, cost, price, tracking, buy, manufacture, sale
PRODUCT_PLAN = [
    ("RAW-TOM", "بذور طماطم خام هجين", "raw", "kg", 850.0, 0.0, "lot", True, False, False),
    ("RAW-CUC", "بذور خيار خام هجين", "raw", "kg", 1200.0, 0.0, "lot", True, False, False),
    ("RAW-PEP", "بذور فلفل خام هجين", "raw", "kg", 1650.0, 0.0, "lot", True, False, False),
    ("RAW-CHEM", "مطهر بذور سائل", "raw", "L", 320.0, 0.0, "lot", True, False, False),
    ("RAW-BAG", "كيس تغليف 100 جم", "pack", "Units", 2.5, 0.0, "none", True, False, False),
    ("RAW-BOX", "كرتونة تغليف 24 عبوة", "pack", "Units", 12.0, 0.0, "none", True, False, False),
    ("RAW-LBL", "ملصق طباعة", "pack", "Units", 0.4, 0.0, "none", True, False, False),
    ("RAW-PEAT", "بيتموس مشتل", "raw", "L", 65.0, 0.0, "none", True, False, False),
    ("SEMI-TOM", "خلطة بذور طماطم معالجة", "semi", "kg", 990.0, 0.0, "lot", False, True, False),
    ("SEMI-CUC", "خلطة بذور خيار معالجة", "semi", "kg", 1350.0, 0.0, "lot", False, True, False),
    ("FG-TOM", "عبوة بذور طماطم 100 جم", "fg", "Units", 0.0, 145.0, "lot", False, True, True),
    ("FG-CUC", "عبوة بذور خيار 50 جم", "fg", "Units", 0.0, 210.0, "lot", False, True, True),
    ("FG-PEP", "عبوة بذور فلفل 25 جم", "fg", "Units", 0.0, 180.0, "lot", False, True, True),
    ("FG-BOX", "كرتونة خليط مشتل 1 كجم", "fg", "Units", 0.0, 1250.0, "lot", False, True, True),
    ("TRD-PEAT", "بيتموس مشتل 50 لتر", "trd", "Units", 320.0, 430.0, "none", True, False, True),
    ("TRD-NET", "شبكة صوبة زراعية 100 متر", "trd", "Units", 1450.0, 1800.0, "none", True, False, True),
    ("TRD-DRIP", "خرطوم رى بالتنقيط 400 متر", "trd", "Units", 1100.0, 1400.0, "none", True, False, True),
    ("SRV-SHIP", "خدمة نقل وشحن للمزارع", "srv", "Units", 0.0, 500.0, "none", False, False, True),
]

CATEGORY_NAMES = {
    "raw": "خامات ومستلزمات إنتاج",
    "pack": "مواد تعبئة وتغليف",
    "semi": "منتجات نصف مصنّعة",
    "fg": "منتجات تامة الصنع",
    "trd": "منتجات تجارية",
    "srv": "خدمات",
}


def uom_by_name(name):
    return env["uom.uom"].search([("name", "=", name)], limit=1) or env["uom.uom"].search(
        [("name", "=", "Units")], limit=1
    )


def ensure_categories():
    categories = {}
    for kind, name in CATEGORY_NAMES.items():
        category = env["product.category"].search([("name", "=", name)], limit=1)
        if not category:
            category = create("product.category", {"name": name})
        categories[kind] = category
    return categories


def ensure_products(company, sale_tax, purchase_tax):
    categories = ensure_categories()
    sale_taxes = [(6, 0, sale_tax.ids)] if sale_tax else [(5, 0, 0)]
    purchase_taxes = [(6, 0, purchase_tax.ids)] if purchase_tax else [(5, 0, 0)]
    products = {}
    created = 0
    for code, name, kind, uom_name, cost, price, tracking, buy, manufacture, sale in PRODUCT_PLAN:
        product = env["product.product"].search([("default_code", "=", code)], limit=1)
        if not product:
            values = {
                "name": name,
                "default_code": code,
                "type": "service" if kind == "srv" else "consu",
                "categ_id": categories[kind].id,
                "uom_id": uom_by_name(uom_name).id,
                "standard_price": cost,
                "list_price": price,
                "sale_ok": sale,
                "purchase_ok": buy,
                "tracking": tracking,
                "invoice_policy": "order",
                "purchase_method": "purchase",
                "description": name,
            }
            if kind != "srv" and "is_storable" in env["product.template"]._fields:
                values["is_storable"] = True
            if sale:
                values["taxes_id"] = sale_taxes
            if buy:
                values["supplier_taxes_id"] = purchase_taxes
            product = create("product.product", values)
            created += 1
        products[code] = product
    log("   %d منتج (%d جديد)" % (len(products), created))
    return products


# --------------------------------------------------------------------------
# 3) warehouses, sub-locations, stock helpers
# --------------------------------------------------------------------------
WAREHOUSE_PLAN = [
    ("WH", "مخزن طنطا الرئيسي"),
    ("SH", "مخزن شبرا الخيمة"),
    ("ALX", "مخزن الإسكندرية"),
]

SUB_LOCATIONS = [
    ("RAW", "منطقة الخامات"),
    ("PACK", "خط التعبئة"),
    ("FG", "مخزن تام الصنع"),
    ("RET", "منطقة المرتجعات"),
]

# code, warehouse, sub-location, quantity
OPENING_STOCK = [
    ("RAW-TOM", "WH", "RAW", 180.0),
    ("RAW-CUC", "WH", "RAW", 120.0),
    ("RAW-PEP", "WH", "RAW", 60.0),
    ("RAW-CHEM", "WH", "RAW", 90.0),
    ("RAW-PEAT", "WH", "RAW", 400.0),
    ("RAW-BAG", "WH", "PACK", 8000.0),
    ("RAW-BOX", "WH", "PACK", 1500.0),
    ("RAW-LBL", "WH", "PACK", 6000.0),
    ("SEMI-TOM", "WH", "RAW", 45.0),
    ("SEMI-CUC", "WH", "RAW", 30.0),
    ("FG-TOM", "WH", "FG", 320.0),
    ("FG-CUC", "WH", "FG", 180.0),
    ("FG-PEP", "WH", "FG", 90.0),
    ("FG-BOX", "WH", "FG", 40.0),
    ("TRD-PEAT", "SH", "FG", 60.0),
    ("TRD-NET", "SH", "FG", 25.0),
    ("TRD-DRIP", "ALX", "FG", 30.0),
    ("FG-TOM", "SH", "FG", 120.0),
    ("FG-CUC", "ALX", "FG", 70.0),
    ("RAW-TOM", "ALX", "RAW", 40.0),
]


def ensure_warehouses(company):
    if not need("stock.warehouse", "stock.location", "stock.quant"):
        return {}, {}
    warehouses = {}
    for index, (code, name) in enumerate(WAREHOUSE_PLAN):
        warehouse = env["stock.warehouse"].search(
            [("code", "=", code), ("company_id", "=", company.id)], limit=1
        )
        if not warehouse and index == 0:
            # reuse the warehouse that every database already has
            warehouse = env["stock.warehouse"].search(
                [("company_id", "=", company.id)], order="id", limit=1
            )
            if warehouse:
                attempt("تسمية المخزن الرئيسي", lambda w=warehouse: w.write(
                    {"code": code, "name": name}
                ))
        if warehouse and index == 0 and warehouse.name in (company.name, "My Company", "YourCompany"):
            attempt("تسمية المخزن الرئيسي", lambda w=warehouse, n=name: w.write({"name": n}))
        if not warehouse:
            warehouse = attempt("مخزن %s" % name, lambda c=code, n=name: create("stock.warehouse", {
                "name": n,
                "code": c,
                "company_id": company.id,
                "reception_steps": "one_step",
                "delivery_steps": "ship_only",
            }))
        if warehouse:
            warehouses[code] = warehouse

    locations = {}
    for code, warehouse in warehouses.items():
        locations[code] = {"STOCK": warehouse.lot_stock_id}
        for suffix, label in SUB_LOCATIONS:
            location = env["stock.location"].search([
                ("name", "=", label),
                ("location_id", "=", warehouse.lot_stock_id.id),
            ], limit=1)
            if not location:
                location = attempt("موقع %s" % label, lambda l=label, s=suffix, w=warehouse: create("stock.location", {
                    "name": l,
                    "location_id": w.lot_stock_id.id,
                    "usage": "internal",
                    "company_id": company.id,
                    "barcode": "%s-%s" % (w.code, s),
                }))
            if location:
                locations[code][suffix] = location
    log("   %d مخزن و %d موقع فرعي" % (
        len(warehouses), sum(len(value) - 1 for value in locations.values())
    ))
    return warehouses, locations


def get_lot(product, name=None):
    name = name or "%s-%s" % (product.default_code or "LOT", TODAY.strftime("%y%m%d"))
    lot = env["stock.lot"].search([
        ("name", "=", name), ("product_id", "=", product.id),
        ("company_id", "=", env.company.id),
    ], limit=1)
    if not lot:
        lot = create("stock.lot", {
            "name": name,
            "product_id": product.id,
            "company_id": env.company.id,
        })
    return lot


def set_stock(product, location, quantity, lot_name=None):
    """Put quantity in a location through a physical inventory adjustment."""
    lot = get_lot(product, lot_name) if product.tracking != "none" else None
    quant = env["stock.quant"].with_context(inventory_mode=True).create({
        "product_id": product.id,
        "location_id": location.id,
        "inventory_quantity": quantity,
        "lot_id": lot.id if lot else False,
    })
    quant.action_apply_inventory()
    return quant


def ensure_opening_stock(products, locations):
    if not need("stock.quant"):
        return
    if already_done("opening_stock"):
        log("   المخزون الافتتاحي اتعمل قبل كده - اتخطى")
        return
    done = 0
    for code, warehouse_code, sub, quantity in OPENING_STOCK:
        product = products.get(code)
        location = locations.get(warehouse_code, {}).get(sub)
        if not product or not location:
            continue
        # never top a product up twice in the same location
        if env["stock.quant"].search_count([
            ("product_id", "=", product.id),
            ("location_id", "=", location.id),
        ]):
            continue
        lot_name = None
        if product.tracking != "none":
            lot_name = "%s-OPEN-%s" % (
                product.default_code, warehouse_code
            )
        if attempt("مخزون افتتاحي %s" % code, lambda p=product, l=location, q=quantity, n=lot_name: set_stock(p, l, q, n)):
            done += 1
    if done:
        mark_done("opening_stock")
    log("   %d رصيد افتتاحي" % done)


def picking_type_of(warehouse, code):
    return env["stock.picking.type"].search([
        ("code", "=", code),
        ("warehouse_id", "=", warehouse.id),
    ], limit=1)


def validate_picking(picking, create_backorder=False, day=None):
    """Validate a transfer, answering the backorder wizard when it comes back."""
    result = picking.with_context(skip_sms=True).button_validate()
    if picking.state != "done" and isinstance(result, dict):
        model = result.get("res_model")
        context = result.get("context") or {}
        if model == "stock.backorder.confirmation":
            wizard = env[model].with_context(context).create({
                "pick_ids": [(6, 0, picking.ids)],
            })
            if create_backorder:
                wizard.process()
            else:
                wizard.process_cancel_backorder()
        elif model in env:
            wizard = env[model].with_context(context).create({})
            for method in ("process", "action_confirm"):
                if hasattr(wizard, method):
                    getattr(wizard, method)()
                    break
    if picking.state != "done":
        picking._action_done()
    if picking.state == "done" and day:
        attempt("تاريخ المستند", lambda: picking.write({"date_done": when(day, 11)}))
    return picking


def assign_lots_from_stock(move, quantity):
    """Give a tracked move a lot that is really available in its source location."""
    if move.product_id.tracking == "none":
        return
    if move.move_line_ids and all(line.lot_id for line in move.move_line_ids):
        return
    quants = env["stock.quant"].search([
        ("product_id", "=", move.product_id.id),
        ("location_id", "=", move.location_id.id),
        ("lot_id", "!=", False),
        ("quantity", ">", 0),
    ], order="quantity desc", limit=5)
    if not quants:
        return
    lot = quants[0].lot_id
    if move.move_line_ids:
        move.move_line_ids.write({"lot_id": lot.id})
    else:
        create("stock.move.line", {
            "move_id": move.id,
            "product_id": move.product_id.id,
            "quantity": quantity,
            "location_id": move.location_id.id,
            "location_dest_id": move.location_dest_id.id,
            "lot_id": lot.id,
            "picking_id": move.picking_id.id,
            **uom_values("stock.move.line", move.product_uom),
        })


def do_picking(warehouse, code, partner, lines, day, partial=False,
               origin=None, src=None, dest=None):
    """Create and validate one transfer. lines = [(product, qty, lot_name|None)]."""
    ptype = picking_type_of(warehouse, code)
    if not ptype:
        return None
    suppliers = env.ref("stock.stock_location_suppliers")
    customers = env.ref("stock.stock_location_customers")
    if code == "incoming":
        src = src or suppliers
        dest = dest or warehouse.lot_stock_id
    elif code == "outgoing":
        src = src or warehouse.lot_stock_id
        dest = dest or customers
    picking = create("stock.picking", {
        "picking_type_id": ptype.id,
        "partner_id": partner.id if partner else False,
        "location_id": src.id,
        "location_dest_id": dest.id,
        "scheduled_date": when(day, 9),
        "origin": origin or "",
        "move_ids": [
            (0, 0, move_values(product, quantity, src, dest, day))
            for product, quantity, _lot in lines
        ],
    })
    picking.action_confirm()
    picking.action_assign()
    wanted = {product.id: quantity for product, quantity, _lot in lines}
    lots = {product.id: lot for product, _quantity, lot in lines}
    for move in picking.move_ids:
        quantity = wanted.get(move.product_id.id, move.product_uom_qty)
        if partial and move == picking.move_ids[0]:
            quantity = round(quantity * 0.6, 2)
        move.quantity = quantity
        move.picked = True
        if code != "incoming" and move.product_id.tracking != "none":
            assign_lots_from_stock(move, quantity)
        if code == "incoming" and move.product_id.tracking != "none":
            lot = get_lot(move.product_id, lots.get(move.product_id.id))
            if move.move_line_ids:
                move.move_line_ids.write({"lot_id": lot.id})
            else:
                create("stock.move.line", {
                    "move_id": move.id,
                    "product_id": move.product_id.id,
                    "quantity": quantity,
                    "location_id": move.location_id.id,
                    "location_dest_id": move.location_dest_id.id,
                    "lot_id": lot.id,
                    "picking_id": picking.id,
                    **uom_values("stock.move.line", move.product_uom),
                })
    return validate_picking(picking, create_backorder=partial, day=day)


# --------------------------------------------------------------------------
# 4) manufacturing: work centres, routings, multi-level BoMs, orders
# --------------------------------------------------------------------------
WORKCENTERS = [
    ("WC-MIX", "خط الخلط والمعالجة", 140.0),
    ("WC-PACK", "خط التعبئة والتغليف", 95.0),
    ("WC-LAB", "معمل فحص الجودة", 180.0),
]

BOM_PLAN = [
    {
        "code": "BOM-TOM", "product": "FG-TOM", "qty": 1.0, "uom": "Units",
        "lines": [("SEMI-TOM", 0.12, "kg"), ("RAW-BAG", 1.0, "Units"), ("RAW-LBL", 1.0, "Units")],
        "operations": [("WC-PACK", "تعبئة العبوة", 3.0), ("WC-LAB", "فحص الجودة", 1.0)],
    },
    {
        "code": "BOM-CUC", "product": "FG-CUC", "qty": 1.0, "uom": "Units",
        "lines": [("SEMI-CUC", 0.06, "kg"), ("RAW-BAG", 1.0, "Units"), ("RAW-LBL", 1.0, "Units")],
        "operations": [("WC-PACK", "تعبئة العبوة", 2.0)],
    },
    {
        "code": "BOM-PEP", "product": "FG-PEP", "qty": 1.0, "uom": "Units",
        "lines": [("RAW-PEP", 0.03, "kg"), ("RAW-BAG", 1.0, "Units"), ("RAW-LBL", 1.0, "Units")],
        "operations": [("WC-PACK", "تعبئة العبوة", 2.0)],
    },
    {
        "code": "BOM-BOX", "product": "FG-BOX", "qty": 1.0, "uom": "Units",
        "lines": [
            ("SEMI-TOM", 0.4, "kg"), ("SEMI-CUC", 0.3, "kg"),
            ("RAW-BOX", 1.0, "Units"), ("RAW-LBL", 1.0, "Units"),
        ],
        "operations": [("WC-MIX", "خلط المكونات", 6.0), ("WC-PACK", "تغليف الكرتونة", 4.0)],
    },
    {
        "code": "BOM-SEMI-TOM", "product": "SEMI-TOM", "qty": 1.0, "uom": "kg",
        "lines": [("RAW-TOM", 0.95, "kg"), ("RAW-CHEM", 0.05, "L")],
        "operations": [("WC-MIX", "خلط ومعالجة", 5.0), ("WC-LAB", "فحص نقاوة", 2.0)],
    },
    {
        "code": "BOM-SEMI-CUC", "product": "SEMI-CUC", "qty": 1.0, "uom": "kg",
        "lines": [("RAW-CUC", 0.95, "kg"), ("RAW-CHEM", 0.05, "L")],
        "operations": [("WC-MIX", "خلط ومعالجة", 5.0)],
    },
]

# product, bom code, quantity, state to leave the order in, days back
MO_PLAN = [
    ("SEMI-TOM", "BOM-SEMI-TOM", 80.0, "done", 21),
    ("SEMI-CUC", "BOM-SEMI-CUC", 50.0, "done", 20),
    ("FG-TOM", "BOM-TOM", 400.0, "done", 18),
    ("FG-CUC", "BOM-CUC", 220.0, "done", 15),
    ("FG-BOX", "BOM-BOX", 35.0, "done", 10),
    ("FG-TOM", "BOM-TOM", 300.0, "progress", 2),
    ("FG-PEP", "BOM-PEP", 150.0, "confirmed", 1),
    ("FG-CUC", "BOM-CUC", 120.0, "draft", 0),
    ("SEMI-TOM", "BOM-SEMI-TOM", 40.0, "draft", 0),
]


def ensure_workcenters(company):
    if not need("mrp.workcenter"):
        return {}
    centers = {}
    for code, name, cost in WORKCENTERS:
        center = env["mrp.workcenter"].search([("code", "=", code)], limit=1)
        if not center:
            center = attempt("مركز عمل %s" % name, lambda c=code, n=name, h=cost: create("mrp.workcenter", {
                "name": n,
                "code": c,
                "costs_hour": h,
                "company_id": company.id,
                "time_start": 5.0,
                "time_stop": 5.0,
            }))
        if center:
            centers[code] = center
    log("   %d مركز عمل" % len(centers))
    return centers


def ensure_boms(products, centers):
    if not need("mrp.bom", "mrp.bom.line"):
        return {}
    boms = {}
    created = 0
    for plan in BOM_PLAN:
        product = products.get(plan["product"])
        if not product:
            continue
        bom = env["mrp.bom"].search([("code", "=", plan["code"])], limit=1)
        if not bom:
            operations = []
            for sequence, (center_code, label, minutes) in enumerate(plan["operations"], start=1):
                center = centers.get(center_code)
                if not center:
                    continue
                operations.append((0, 0, {
                    "name": label,
                    "workcenter_id": center.id,
                    "time_cycle_manual": minutes,
                    "time_mode": "manual",
                    "sequence": sequence * 10,
                }))
            values = {
                "code": plan["code"],
                "product_tmpl_id": product.product_tmpl_id.id,
                "product_id": product.id,
                "product_qty": plan["qty"],
                "type": "normal",
                "consumption": "flexible",
                **uom_values("mrp.bom", uom_by_name(plan["uom"])),
                "bom_line_ids": [
                    (0, 0, {
                        "product_id": products[code].id,
                        "product_qty": quantity,
                        **uom_values("mrp.bom.line", uom_by_name(uom_name)),
                    })
                    for code, quantity, uom_name in plan["lines"]
                    if code in products
                ],
                "operation_ids": operations,
            }
            bom = attempt("BoM %s" % plan["code"], lambda v=values: create("mrp.bom", v))
            if bom:
                created += 1
        if bom:
            boms[plan["code"]] = bom
    log("   %d BoM (%d جديد، منهم %d متعدد المستويات)" % (
        len(boms), created, len([b for b in boms if b.startswith("BOM-BOX") or b.startswith("BOM-SEMI")])
    ))
    return boms


def make_mo(product, bom, quantity, day, state, origin):
    mo = create("mrp.production", {
        "product_id": product.id,
        "product_qty": quantity,
        "bom_id": bom.id,
        "date_start": when(day, 8),
        "origin": origin,
    })
    if state == "draft":
        return mo
    mo.action_confirm()
    if state == "confirmed":
        return mo
    mo.action_assign()
    if state == "progress":
        mo.qty_producing = round(quantity * 0.4, 2)
        mo._set_qty_producing()
        for workorder in mo.workorder_ids:
            attempt("بدء أمر الشغل", lambda w=workorder: w.button_start())
        return mo

    mo.qty_producing = quantity
    mo._set_qty_producing()
    if mo.product_tracking != "none":
        lot = get_lot(product, "%s-%s" % (
            product.default_code, day.strftime("%y%m%d")
        ))
        if field_ok("mrp.production", "lot_producing_ids"):
            # 19: a manufacturing order can produce several lots
            if not mo.lot_producing_ids:
                mo.lot_producing_ids = [(6, 0, [lot.id])]
        elif field_ok("mrp.production", "lot_producing_id"):
            # 18: one finished lot per order
            mo.lot_producing_id = lot.id
    for workorder in mo.workorder_ids:
        def run(w=workorder):
            w.button_start()
            w.button_finish()
            return True

        attempt("إنهاء أمر الشغل", run)
    result = mo.with_context(skip_redirection=True).button_mark_done()
    if mo.state != "done" and isinstance(result, dict):
        model = result.get("res_model")
        context = result.get("context") or {}
        if model in env:
            wizard = env[model].with_context(context).create({})
            for method in ("action_confirm", "process", "action_close_mo"):
                if hasattr(wizard, method):
                    getattr(wizard, method)()
                    break
    return mo


def fill_manufacturing(company, products, centers, boms):
    if not need("mrp.production", "mrp.bom", "stock.quant"):
        return env["res.company"].browse()
    orders = env["mrp.production"].search([("origin", "=like", MO_MARK + "-%")])
    if orders:
        log("   أوامر التصنيع موجودة قبل كده (%d) - اتخطت" % len(orders))
        return orders
    made = env["mrp.production"]
    for index, (code, bom_code, quantity, state, days) in enumerate(MO_PLAN, start=1):
        product = products.get(code)
        bom = boms.get(bom_code)
        if not product or not bom:
            continue
        origin = "%s-%02d" % (MO_MARK, index)
        mo = attempt("أمر تصنيع %s" % origin, lambda p=product, b=bom, q=quantity, d=ago(days), s=state, o=origin: make_mo(p, b, q, d, s, o))
        if mo:
            made |= mo
    log("   %d أمر تصنيع (%s)" % (
        len(made),
        "، ".join("%s=%d" % (state, len(made.filtered(lambda m: m.state == state)))
                  for state in ("draft", "confirmed", "progress", "done")
                  if made.filtered(lambda m: m.state == state)),
    ))
    return made


# --------------------------------------------------------------------------
# 5) purchasing: RFQs, orders, receipts (one partial), bills, one payment
# --------------------------------------------------------------------------
PO_PLAN = [
    # key, vendor, days, lines (code, qty, unit price), state, receive, bill, pay, warehouse, sub
    ("DEMO-PO-01", "seeds", 5, [("RAW-TOM", 60.0, 840.0), ("RAW-CUC", 40.0, 1190.0)],
     "draft", 0.0, False, False, "WH", "RAW"),
    ("DEMO-PO-02", "pack", 4, [("RAW-BAG", 5000.0, 2.4)], "sent", 0.0, False, False, "WH", "PACK"),
    ("DEMO-PO-03", "pack", 30, [("RAW-BAG", 6000.0, 2.45), ("RAW-BOX", 1000.0, 11.8),
                                ("RAW-LBL", 4000.0, 0.38)],
     "purchase", 1.0, True, True, "WH", "PACK"),
    ("DEMO-PO-04", "chem", 20, [("RAW-CHEM", 100.0, 315.0)],
     "purchase", 0.6, True, False, "WH", "RAW"),
    ("DEMO-PO-05", "seeds", 25, [("RAW-TOM", 150.0, 845.0), ("RAW-CUC", 90.0, 1210.0)],
     "purchase", 1.0, True, False, "WH", "RAW"),
    ("DEMO-PO-06", "peat", 12, [("RAW-PEAT", 500.0, 62.0)],
     "purchase", 1.0, True, False, "WH", "RAW"),
    ("DEMO-PO-07", "seeds", 8, [("RAW-PEP", 50.0, 1640.0)],
     "purchase", 0.0, False, False, "WH", "RAW"),
    ("DEMO-PO-08", "pack", 15, [("RAW-BOX", 200.0, 12.0)],
     "cancel", 0.0, False, False, "WH", "PACK"),
]


def register_payment(moves, day):
    if not moves or not has("account.payment.register"):
        return False
    journal = env["account.journal"].search([
        ("type", "=", "bank"), ("company_id", "=", env.company.id),
    ], limit=1)
    values = {"payment_date": day}
    if journal:
        values["journal_id"] = journal.id

    def pay():
        wizard = env["account.payment.register"].with_context(
            active_model="account.move", active_ids=moves.ids,
        ).create(values)
        return wizard.action_create_payments()

    return attempt("تسجيل دفعة", pay)


def fill_purchasing(company, vendors, products, locations, purchase_tax):
    if not need("purchase.order", "purchase.order.line"):
        return env["res.company"].browse()
    orders = env["purchase.order"].search([("partner_ref", "=like", PO_MARK + "-%")])
    if orders:
        log("   أوامر الشراء موجودة قبل كده (%d) - اتخطت" % len(orders))
        return orders
    purchase_taxes = [(6, 0, purchase_tax.ids)] if purchase_tax else [(5, 0, 0)]

    def make_po(key, vendor, days, lines, state, receive, bill, pay, warehouse_code, sub):
        order = create("purchase.order", {
            "partner_id": vendor.id,
            "partner_ref": key,
            "date_order": when(ago(days), 10),
            "origin": key,
            "order_line": [
                (0, 0, {
                    "product_id": products[code].id,
                    "product_qty": quantity,
                    **uom_values("purchase.order.line", products[code].uom_id),
                    "price_unit": price,
                    **tax_values("purchase.order.line", purchase_taxes),
                    "date_planned": when(ago(days - 3 if days > 3 else 0), 10),
                })
                for code, quantity, price in lines
                if code in products
            ],
        })
        if state == "draft":
            return order
        if state == "sent":
            order.write({"state": "sent"})
            return order
        order.button_confirm()
        if state == "cancel":
            order.button_cancel()
            return order

        picking = order.picking_ids[:1] if field_ok("purchase.order", "picking_ids") else None
        if picking and receive > 0:
            destination = locations.get(warehouse_code, {}).get(sub)
            if destination:
                picking.write({"location_dest_id": destination.id})
                picking.move_ids.write({"location_dest_id": destination.id})
            picking.action_assign()
            for move in picking.move_ids:
                quantity = move.product_uom_qty
                if receive < 1:
                    quantity = round(quantity * receive, 2)
                move.quantity = quantity
                move.picked = True
                if move.product_id.tracking != "none":
                    lot = get_lot(move.product_id, "%s-PO-%s" % (
                        move.product_id.default_code, key[-2:]
                    ))
                    if move.move_line_ids:
                        move.move_line_ids.write({"lot_id": lot.id})
                    else:
                        create("stock.move.line", {
                            "move_id": move.id,
                            "product_id": move.product_id.id,
                            "quantity": quantity,
                            "location_id": move.location_id.id,
                            "location_dest_id": move.location_dest_id.id,
                            "lot_id": lot.id,
                            "picking_id": picking.id,
                            **uom_values("stock.move.line", move.product_uom),
                        })
            validate_picking(picking, create_backorder=(0 < receive < 1), day=ago(days - 3 if days > 3 else 0))

        if bill:
            attempt("فاتورة مورد %s" % key, order.action_create_invoice)
            bills = order.invoice_ids.filtered(lambda m: m.state == "draft")
            for bill_move in bills:
                def post_bill(m=bill_move):
                    if not m.invoice_date:
                        m.invoice_date = ago(days - 3 if days > 3 else 0)
                    m.action_post()
                    return m

                attempt("ترحيل فاتورة مورد", post_bill)
            if pay and bills:
                register_payment(bills.filtered(lambda m: m.state == "posted"), ago(max(days - 5, 1)))
        return order

    made = env["purchase.order"]
    for key, vendor_key, days, lines, state, receive, bill, pay, warehouse_code, sub in PO_PLAN:
        vendor = vendors.get(vendor_key)
        if not vendor:
            continue
        vendor = vendor[0]
        order = attempt("أمر شراء %s" % key, lambda k=key, v=vendor, d=days, l=lines, s=state, r=receive, b=bill, p=pay, w=warehouse_code, sb=sub: make_po(k, v, d, l, s, r, b, p, w, sb))
        if order:
            made |= order
    log("   %d أمر شراء (%s) و %d إيصال استلام" % (
        len(made),
        "، ".join("%s=%d" % (state, len(made.filtered(lambda o: o.state == state)))
                  for state in ("draft", "sent", "purchase", "cancel")
                  if made.filtered(lambda o: o.state == state)),
        env["stock.picking"].search_count([("picking_type_code", "=", "incoming"), ("state", "=", "done")]),
    ))
    return made


# --------------------------------------------------------------------------
# 6) sales: quotations, orders, deliveries (one partial), invoices, payments
# --------------------------------------------------------------------------
SO_PLAN = [
    # key, customer index, days, lines (code, qty, price), state, deliver, invoice, pay, warehouse
    ("DEMO-SO-01", 0, 1, [("FG-TOM", 50.0, 145.0), ("FG-CUC", 20.0, 210.0)],
     "draft", 0.0, False, False, "WH"),
    ("DEMO-SO-02", 1, 2, [("FG-BOX", 5.0, 1250.0)], "sent", 0.0, False, False, "WH"),
    ("DEMO-SO-03", 2, 24, [("FG-TOM", 80.0, 142.0), ("FG-CUC", 40.0, 205.0)],
     "sale", 1.0, True, True, "WH"),
    ("DEMO-SO-04", 3, 16, [("FG-TOM", 120.0, 148.0)], "sale", 0.6, True, False, "WH"),
    ("DEMO-SO-05", 4, 11, [("FG-PEP", 60.0, 178.0)], "sale", 1.0, True, False, "WH"),
    ("DEMO-SO-06", 5, 6, [("FG-BOX", 12.0, 1240.0), ("TRD-NET", 4.0, 1790.0)],
     "sale", 0.0, False, False, "WH"),
    ("DEMO-SO-07", 6, 9, [("FG-CUC", 90.0, 208.0)], "sale", 1.0, True, False, "WH"),
    ("DEMO-SO-08", 7, 13, [("FG-TOM", 30.0, 145.0)], "cancel", 0.0, False, False, "WH"),
    ("DEMO-SO-09", 8, 19, [("FG-TOM", 45.0, 144.0), ("FG-PEP", 25.0, 180.0)],
     "sale", 1.0, True, True, "WH"),
    ("DEMO-SO-10", 9, 7, [("TRD-PEAT", 15.0, 425.0), ("TRD-DRIP", 8.0, 1395.0)],
     "sale", 1.0, False, False, "SH"),
]


def fill_sales(company, customers, products, warehouses, sale_tax):
    if not need("sale.order", "sale.order.line"):
        return env["res.company"].browse()
    orders = env["sale.order"].search([("client_order_ref", "=like", SO_MARK + "-%")])
    if orders:
        log("   أوامر البيع موجودة قبل كده (%d) - اتخطت" % len(orders))
        return orders
    sale_taxes = [(6, 0, sale_tax.ids)] if sale_tax else [(5, 0, 0)]

    def make_so(key, customer, days, lines, state, deliver, invoice, pay, warehouse_code):
        warehouse = warehouses.get(warehouse_code)
        values = {
            "partner_id": customer.id,
            "client_order_ref": key,
            "origin": key,
            "date_order": when(ago(days), 11),
            "order_line": [
                (0, 0, {
                    "product_id": products[code].id,
                    "product_uom_qty": quantity,
                    **uom_values("sale.order.line", products[code].uom_id),
                    "price_unit": price,
                    **tax_values("sale.order.line", sale_taxes),
                })
                for code, quantity, price in lines
                if code in products
            ],
        }
        if warehouse:
            values["warehouse_id"] = warehouse.id
        order = create("sale.order", values)
        if state == "draft":
            return order
        if state == "sent":
            order.action_quotation_sent()
            return order
        order.action_confirm()
        if state == "cancel":
            order.action_cancel()
            # 18 answers with a cancellation wizard when the policy asks for one
            if order.state != "cancel" and hasattr(order, "_action_cancel"):
                order._action_cancel()
            return order

        if deliver > 0 and field_ok("sale.order", "picking_ids"):
            picking = order.picking_ids[:1]
            if picking:
                picking.action_assign()
                for move in picking.move_ids:
                    quantity = move.product_uom_qty
                    if deliver < 1:
                        quantity = round(quantity * deliver, 2)
                    move.quantity = quantity
                    move.picked = True
                validate_picking(picking, create_backorder=(deliver < 1), day=ago(days - 2 if days > 2 else 0))

        if invoice:
            attempt("فاتورة عميل %s" % key, order._create_invoices)
            invoices = order.invoice_ids.filtered(lambda m: m.state == "draft")
            for customer_invoice in invoices:
                attempt("ترحيل فاتورة عميل", lambda m=customer_invoice: m.action_post())
            if pay and invoices:
                register_payment(invoices.filtered(lambda m: m.state == "posted"), ago(max(days - 6, 1)))
        return order

    made = env["sale.order"]
    for index, (key, customer_index, days, lines, state, deliver, invoice, pay, warehouse_code) in enumerate(SO_PLAN):
        if not customers:
            break
        customer = customers[customer_index % len(customers)]
        order = attempt("أمر بيع %s" % key, lambda k=key, c=customer, d=days, l=lines, s=state, dv=deliver, i=invoice, p=pay, w=warehouse_code: make_so(k, c, d, l, s, dv, i, p, w))
        if order:
            made |= order
    log("   %d أمر بيع (%s) و %d تسليم" % (
        len(made),
        "، ".join("%s=%d" % (state, len(made.filtered(lambda o: o.state == state)))
                  for state in ("draft", "sent", "sale", "cancel")
                  if made.filtered(lambda o: o.state == state)),
        env["stock.picking"].search_count([("picking_type_code", "=", "outgoing"), ("state", "=", "done")]),
    ))
    return made


# --------------------------------------------------------------------------
# 7) the rest of the warehouse movements
# --------------------------------------------------------------------------
INTERNAL_PLAN = [
    # origin, source warehouse, source sub, dest warehouse, dest sub, product, qty, days, done
    ("DEMO-INT-01", "WH", "FG", "SH", "FG", "FG-TOM", 100.0, 14, True),
    ("DEMO-INT-02", "WH", "STOCK", "WH", "PACK", "SEMI-TOM", 20.0, 6, True),
    ("DEMO-INT-03", "ALX", "FG", "WH", "FG", "TRD-PEAT", 10.0, 4, True),
    ("DEMO-INT-04", "SH", "FG", "WH", "FG", "FG-TOM", 40.0, 1, False),
]

SCRAP_PLAN = [
    ("DEMO-SCRAP-01", "RAW-TOM", 5.0, "WH", "RAW", 3),
    ("DEMO-SCRAP-02", "FG-TOM", 3.0, "WH", "FG", 2),
]

ADJUST_PLAN = [
    ("RAW-PEAT", "WH", "RAW", 40.0),
    ("RAW-LBL", "WH", "PACK", -25.0),
]


def fill_internal_transfers(company, products, warehouses, locations):
    if not need("stock.picking", "stock.move"):
        return 0
    made = 0
    for origin, source_wh, source_sub, dest_wh, dest_sub, code, quantity, days, done in INTERNAL_PLAN:
        product = products.get(code)
        source = locations.get(source_wh, {}).get(source_sub)
        destination = locations.get(dest_wh, {}).get(dest_sub)
        warehouse = warehouses.get(source_wh)
        if not product or not source or not destination or not warehouse:
            continue
        if env["stock.picking"].search_count([("origin", "=", origin)]):
            continue
        picking = attempt("تحويل داخلي %s" % origin, lambda w=warehouse, p=product, s=source, d=destination, q=quantity, day=ago(days), o=origin: do_picking(
            w, "internal", None, [(p, q, None)], day, origin=o, src=s, dest=d,
        ))
        if picking and picking.state == "done":
            made += 1
    STATS["internal"] = made
    log("   %d تحويل داخلي" % made)
    return made


def fill_scrap(company, products, locations):
    if not need("stock.scrap"):
        return 0
    scrap_location = env["stock.location"].search([("usage", "=", "inventory")], limit=1)
    if not scrap_location:
        skipped("مفيش موقع جرد لرمي التالف")
        return 0
    made = 0
    for origin, code, quantity, warehouse_code, sub, days in SCRAP_PLAN:
        product = products.get(code)
        location = locations.get(warehouse_code, {}).get(sub)
        if not product or not location:
            continue
        if env["stock.scrap"].search_count([("origin", "=", origin)]):
            continue

        def scrap():
            values = {
                "product_id": product.id,
                "scrap_qty": quantity,
                **uom_values("stock.scrap", product.uom_id),
                "location_id": location.id,
                "scrap_location_id": scrap_location.id,
                "origin": origin,
                "date_done": when(ago(days), 15),
            }
            if product.tracking != "none" and "lot_id" in env["stock.scrap"]._fields:
                quant = env["stock.quant"].search([
                    ("product_id", "=", product.id),
                    ("location_id", "=", location.id),
                    ("lot_id", "!=", False),
                    ("quantity", ">", 0),
                ], limit=1)
                if quant:
                    values["lot_id"] = quant.lot_id.id
            record = create("stock.scrap", values)
            if hasattr(record, "action_validate"):
                record.action_validate()
            else:
                record.do_scrap()
            return record

        record = attempt("إتلاف %s" % origin, scrap)
        if record and record.state == "done":
            made += 1
    STATS["scrap"] = made
    log("   %d إتلاف" % made)
    return made


def fill_inventory_adjustments(company, products, locations):
    if not need("stock.quant"):
        return 0
    if already_done("inventory_adjustments"):
        log("   تسويات الجرد اتعملت قبل كده - اتخطت")
        STATS["adjustments"] = 0
        return 0
    made = 0
    for code, warehouse_code, sub, delta in ADJUST_PLAN:
        product = products.get(code)
        location = locations.get(warehouse_code, {}).get(sub)
        if not product or not location:
            continue

        def adjust():
            quant = env["stock.quant"].search([
                ("product_id", "=", product.id),
                ("location_id", "=", location.id),
                ("lot_id", "=", False),
            ], limit=1)
            if quant:
                quant.with_context(inventory_mode=True).write({
                    "inventory_quantity": quant.quantity + delta,
                })
                quant.action_apply_inventory()
                return quant
            return set_stock(product, location, delta)

        if attempt("تسوية جرد %s" % code, adjust):
            made += 1
    STATS["adjustments"] = made
    if made:
        mark_done("inventory_adjustments")
    log("   %d تسوية جرد" % made)
    return made


def fill_customer_return(company, products, sales_orders):
    if not need("stock.return.picking", "stock.picking"):
        return 0
    if env["stock.picking"].search_count([("origin", "=", RET_MARK + "-01")]):
        log("   مرتجع العميل موجود قبل كده - اتخطى")
        return 0
    order = sales_orders.filtered(lambda o: o.client_order_ref == "DEMO-SO-03")[:1]
    delivery = None
    if order and field_ok("sale.order", "picking_ids"):
        delivery = order.picking_ids.filtered(lambda p: p.state == "done")[:1]
    product = products.get("FG-TOM")
    if not delivery or not product:
        skipped("مفيش تسليم مكتمل أعمل منه مرتجع")
        return 0

    def make_return():
        lots = delivery.move_line_ids.filtered(
            lambda l: l.product_id == product and l.lot_id
        ).mapped("lot_id")
        wizard = env["stock.return.picking"].with_context(
            active_id=delivery.id,
            active_model="stock.picking",
            active_ids=delivery.ids,
        ).create({})
        for line in wizard.product_return_moves:
            line.quantity = 2.0 if line.product_id == product else 0.0
        result = wizard.action_create_returns()
        return_picking = delivery.return_ids[:1]
        if not return_picking and isinstance(result, dict) and result.get("res_id"):
            return_picking = env["stock.picking"].browse(result["res_id"])
        if not return_picking:
            return None
        returns_area = env["stock.location"].search([
            ("name", "=", "منطقة المرتجعات"),
            ("warehouse_id", "=", return_picking.picking_type_id.warehouse_id.id),
        ], limit=1)
        values = {"origin": RET_MARK + "-01"}
        if returns_area:
            values["location_dest_id"] = returns_area.id
            return_picking.move_ids.write({"location_dest_id": returns_area.id})
        return_picking.write(values)
        return_picking.action_assign()
        for move in return_picking.move_ids:
            if move.state == "done":
                continue
            move.quantity = move.product_uom_qty
            move.picked = True
            if move.product_id.tracking != "none" and lots:
                if move.move_line_ids:
                    move.move_line_ids.write({"lot_id": lots[0].id})
                else:
                    create("stock.move.line", {
                        "move_id": move.id,
                        "product_id": move.product_id.id,
                        "quantity": move.product_uom_qty,
                        "location_id": move.location_id.id,
                        "location_dest_id": move.location_dest_id.id,
                        "lot_id": lots[0].id,
                        "picking_id": return_picking.id,
                        **uom_values("stock.move.line", move.product_uom),
                    })
        return validate_picking(return_picking, day=ago(2))

    picking = attempt("مرتجع عميل", make_return)
    STATS["returns"] = 1 if picking and picking.state == "done" else 0
    log("   مرتجع عميل: %s" % ("تم" if picking and picking.state == "done" else "اتخطى"))
    return 1 if picking and picking.state == "done" else 0


# --------------------------------------------------------------------------
# 8) accounting: two manual adjustment entries
# --------------------------------------------------------------------------
def fill_accounting_adjustments(company):
    if not need("account.move", "account.journal", "account.account"):
        return 0
    if env["account.move"].search_count([("ref", "=", ACC_MARK)]):
        log("   قيود التسوية موجودة قبل كده - اتخطت")
        return 0
    journal = env["account.journal"].search([
        ("type", "=", "general"), ("company_id", "=", company.id),
    ], limit=1)
    expense = env["account.account"].search([
        ("account_type", "in", ("expense", "expense_direct_cost")),
    ], limit=1)
    liability = env["account.account"].search([
        ("account_type", "=", "liability_current"),
    ], limit=1)
    if not journal or not expense or not liability:
        skipped("مفيش يومية أو حسابات كافية لقيود التسوية")
        return 0
    made = 0
    entries = [
        ("تسوية كهرباء ومياه المصنع - استحقاق", 18500.0, 20),
        ("تسوية صيانة خط التعبئة - استحقاق", 7400.0, 9),
    ]
    for label, amount, days in entries:
        def create_entry(label=label, amount=amount, days=days):
            move = create("account.move", {
                "move_type": "entry",
                "journal_id": journal.id,
                "date": ago(days),
                "ref": ACC_MARK,
                "line_ids": [
                    (0, 0, {
                        "name": label,
                        "account_id": expense.id,
                        "debit": amount,
                        "credit": 0.0,
                    }),
                    (0, 0, {
                        "name": label,
                        "account_id": liability.id,
                        "debit": 0.0,
                        "credit": amount,
                    }),
                ],
            })
            move.action_post()
            return move

        if attempt("قيد تسوية %s" % label, create_entry):
            made += 1
    log("   %d قيد تسوية" % made)
    return made


# --------------------------------------------------------------------------
# 9) HR: departments, jobs, employees, leaves, attendance
# --------------------------------------------------------------------------
DEPARTMENT_PLAN = [
    ("الإدارة", None),
    ("الإنتاج", "الإدارة"),
    ("المخازن", "الإدارة"),
    ("المشتريات", "الإدارة"),
    ("المبيعات", "الإدارة"),
    ("الموارد البشرية", "الإدارة"),
    ("الصيانة", "الإدارة"),
]

JOB_PLAN = [
    ("مدير إنتاج", "الإنتاج", 1),
    ("مشرف خط تعبئة", "الإنتاج", 3),
    ("عامل تعبئة", "الإنتاج", 6),
    ("أمين مخزن", "المخازن", 2),
    ("مسؤول مشتريات", "المشتريات", 1),
    ("مندوب مبيعات", "المبيعات", 2),
    ("محاسب", "الإدارة", 1),
    ("سائق", "المخازن", 2),
    ("فني صيانة", "الصيانة", 1),
    ("مسؤول موارد بشرية", "الموارد البشرية", 1),
]

# name, department, job, monthly wage, manager index in this list
EMPLOYEE_PLAN = [
    ("أحمد شعيب", "الإدارة", "محاسب", 18500.0, None),
    ("محمود الشرقاوي", "الإنتاج", "مدير إنتاج", 24000.0, None),
    ("مصطفى النجار", "الإنتاج", "مشرف خط تعبئة", 12500.0, 1),
    ("كريم عبد العاطي", "الإنتاج", "عامل تعبئة", 7200.0, 2),
    ("رضا الغزالي", "الإنتاج", "عامل تعبئة", 7000.0, 2),
    ("هشام الشامي", "المخازن", "أمين مخزن", 9800.0, None),
    ("وليد بدوي", "المخازن", "سائق", 8500.0, 5),
    ("سامح سليمان", "المشتريات", "مسؤول مشتريات", 14200.0, None),
    ("نورهان العشري", "المبيعات", "مندوب مبيعات", 11500.0, None),
    ("سارة الطحاوي", "المبيعات", "مندوب مبيعات", 11000.0, 8),
    ("منى مرسي", "الموارد البشرية", "مسؤول موارد بشرية", 13000.0, None),
    ("طارق الجندي", "الصيانة", "فني صيانة", 8900.0, None),
]

LEAVE_PLAN = [
    # employee index, days from today (start), length in days, approved
    (3, 12, 2, True),
    (4, 8, 1, True),
    (6, 5, 3, True),
    (9, 4, 2, False),
    (11, 3, 1, False),
]


def ensure_departments():
    departments = {}
    for name, parent_name in DEPARTMENT_PLAN:
        department = env["hr.department"].search([("name", "=", name)], limit=1)
        if not department:
            values = {"name": name}
            if parent_name and parent_name in departments:
                values["parent_id"] = departments[parent_name].id
            department = attempt("قسم %s" % name, lambda v=values: create("hr.department", v))
        if department:
            departments[name] = department
    return departments


def ensure_jobs(departments):
    jobs = {}
    for name, department_name, openings in JOB_PLAN:
        job = env["hr.job"].search([("name", "=", name)], limit=1)
        if not job:
            values = {"name": name, "no_of_recruitment": openings}
            department = departments.get(department_name)
            if department:
                values["department_id"] = department.id
            job = attempt("وظيفة %s" % name, lambda v=values: create("hr.job", v))
        if job:
            jobs[name] = job
    return jobs


def set_employee_wage(employee, wage, contract_type):
    """Put the monthly wage where this version keeps it.

    19 moved wages to contract versions on the employee (``version_id``); 18 has
    separate ``hr.contract`` records with a start date and a wage.
    """
    if field_ok("hr.employee", "version_id"):
        version = employee.version_id[:1]
        if not version:
            return
        values = {"wage": wage}
        if not version.contract_date_start:
            values["contract_date_start"] = employee.contract_date_start or ago(400)
        if contract_type:
            values["contract_type_id"] = contract_type.id
        attempt("عقد %s" % employee.name, lambda v=version, vals=values: v.write(vals))
        return
    if not need("hr.contract"):
        return
    contract = env["hr.contract"].search([("employee_id", "=", employee.id)], limit=1)
    if contract:
        attempt("عقد %s" % employee.name, lambda c=contract: c.write({"wage": wage}))
        return
    values = {
        "name": "عقد عمل %s" % employee.name,
        "employee_id": employee.id,
        "wage": wage,
        "date_start": employee.first_contract_date or ago(400),
        "state": "open",
    }
    if contract_type:
        values["contract_type_id"] = contract_type.id
    attempt("عقد %s" % employee.name, lambda v=values: create("hr.contract", v))


def ensure_employees(company, departments, jobs):
    employees = []
    calendar = env["resource.calendar"].search([("company_id", "=", company.id)], limit=1)
    contract_type = env["hr.contract.type"].search([("name", "=", "Permanent")], limit=1)
    for index, (name, department_name, job_name, wage, manager_index) in enumerate(EMPLOYEE_PLAN):
        employee = env["hr.employee"].search([("name", "=", name)], limit=1)
        if not employee:
            _display, latin = arabic_person()
            values = {
                "name": name,
                "company_id": company.id,
                "department_id": departments.get(department_name).id if departments.get(department_name) else False,
                "job_id": jobs.get(job_name).id if jobs.get(job_name) else False,
                "work_email": "%s@nile-seeds.com.eg" % latin,
                "mobile_phone": eg_phone(),
                "private_phone": eg_phone(),
                "employee_type": "employee",
                "place_of_birth": pick(EG_CITIES),
                "birthday": date(random.randint(1980, 2000), random.randint(1, 12), random.randint(1, 28)),
                "country_id": company.country_id.id,
                "identification_id": "2%013d" % random.randint(1, 9999999999999),
                "contract_date_start": ago(random.randint(200, 1200)),
            }
            if calendar:
                values["resource_calendar_id"] = calendar.id
            if manager_index is not None and manager_index < len(employees):
                values["parent_id"] = employees[manager_index].id
            employee = attempt("موظف %s" % name, lambda v=values: create("hr.employee", v))
        if employee:
            employees.append(employee)
            set_employee_wage(employee, wage, contract_type)
    log("   %d موظف" % len(employees))
    return employees


def fill_leaves(employees):
    if not need("hr.leave", "hr.leave.type"):
        return 0
    # 18 cannot search on requires_allocation, so ask for the type in python
    leave_types = env["hr.leave.type"].search([("leave_validation_type", "=", "hr")])
    if not leave_types:
        leave_types = env["hr.leave.type"].search([])
    leave_type = leave_types.filtered(lambda t: not t.requires_allocation)[:1] or leave_types[:1]
    if not leave_type:
        skipped("مفيش نوع إجازة على الداتابيز دي")
        return 0
    made = 0
    for employee_index, days_ago, length, approved in LEAVE_PLAN:
        if employee_index >= len(employees):
            continue
        employee = employees[employee_index]
        start = ago(days_ago)
        # keep leave on working days, otherwise Odoo refuses it
        while start.weekday() > 4:
            start -= timedelta(days=1)
        end = start + timedelta(days=length - 1)
        if env["hr.leave"].search_count([
            ("employee_id", "=", employee.id),
            ("request_date_from", "=", start),
        ]):
            continue

        def create_leave(employee=employee, start=start, end=end):
            leave = create("hr.leave", {
                "employee_id": employee.id,
                "holiday_status_id": leave_type.id,
                "name": "إجازة %s" % employee.name,
                "request_date_from": start,
                "request_date_to": end,
            })
            if approved:
                leave.action_approve()
            return leave

        if attempt("إجازة %s" % employee.name, create_leave):
            made += 1
    log("   %d إجازة (%d معتمدة)" % (
        made, env["hr.leave"].search_count([("state", "=", "validate")])
    ))
    return made


def fill_attendance(employees):
    if not need("hr.attendance"):
        return 0
    monday = TODAY - timedelta(days=TODAY.weekday())
    days = []
    for offset in range(0, 12):
        day = monday - timedelta(days=offset)
        if day.weekday() < 5 and day not in days:
            days.append(day)
    days = sorted(days)
    made = 0
    for employee in employees[:9]:
        for day in days:
            check_in = when(day, 9, random.randint(0, 25))
            if day == TODAY and random.random() < 0.4:
                check_out = False
            else:
                check_out = when(day, 17, random.randint(0, 40))
            if env["hr.attendance"].search_count([
                ("employee_id", "=", employee.id),
                ("check_in", ">=", when(day, 0)),
                ("check_in", "<", when(day + timedelta(days=1), 0)),
            ]):
                continue
            if attempt("حضور %s" % employee.name, lambda e=employee, i=check_in, o=check_out: create("hr.attendance", {
                "employee_id": e.id,
                "check_in": i,
                "check_out": o,
            })):
                made += 1
    log("   %d سجل حضور" % made)
    return made


def fill_hr(company):
    log("12) الموارد البشرية...")
    if not need("hr.department", "hr.employee"):
        return 0, []
    departments = ensure_departments()
    jobs = ensure_jobs(departments)
    employees = ensure_employees(company, departments, jobs)
    log("   %d قسم و %d وظيفة" % (len(departments), len(jobs)))
    fill_leaves(employees)
    fill_attendance(employees)
    return len(employees), employees


# --------------------------------------------------------------------------
# 10) fleet: brands, models, vehicles, contracts, services, odometer
# --------------------------------------------------------------------------
FLEET_MODEL_PLAN = [
    ("Toyota", "Corolla"),
    ("Toyota", "Hiace"),
    ("Hyundai", "Elantra"),
    ("Isuzu", "D-Max"),
    ("Mercedes", "Sprinter"),
    ("Mitsubishi", "L300"),
]

# name, brand, model, plate, fuel, year, odometer, value, driver employee index
VEHICLE_PLAN = [
    ("تويوتا كورولا", "Toyota", "Corolla", "ط ص ع 4213", "gasoline", "2022", 62000.0, 950000.0, 0),
    ("هيونداي إلنترا", "Hyundai", "Elantra", "ط ر ب 8891", "gasoline", "2021", 84000.0, 780000.0, 8),
    ("إيسوزو ديماكس", "Isuzu", "D-Max", "ط ن ج 1520", "diesel", "2020", 132000.0, 690000.0, 6),
    ("مرسيدس سبرينتر", "Mercedes", "Sprinter", "ط ع د 3344", "diesel", "2019", 186000.0, 1450000.0, 5),
    ("تويوتا هاي إيس", "Toyota", "Hiace", "ط س ف 7761", "diesel", "2023", 41000.0, 1750000.0, 11),
    ("ميتسوبيشي إل 300", "Mitsubishi", "L300", "ط ق ه 2098", "gasoline", "2021", 97000.0, 620000.0, 9),
]

FLEET_SERVICE_TYPES = [
    ("تأمين شامل", "contract"),
    ("ترخيص ورخصة", "contract"),
    ("صيانة دورية", "service"),
    ("تغيير زيت", "service"),
    ("إطارات", "service"),
    ("وقود", "service"),
]

# vehicle index, service type name, amount, started days ago, months, name
FLEET_CONTRACT_PLAN = [
    (0, "تأمين شامل", 18500.0, 120, 12, "تأمين شامل - كورولا"),
    (1, "تأمين شامل", 16200.0, 200, 12, "تأمين شامل - إلنترا"),
    (2, "تأمين شامل", 21400.0, 60, 12, "تأمين شامل - ديماكس"),
    (3, "ترخيص ورخصة", 3200.0, 90, 12, "ترخيص ورخصة - سبرينتر"),
    (4, "تأمين شامل", 24800.0, 30, 12, "تأمين شامل - هاي إيس"),
]

# vehicle index, service type name, description, amount, days ago, odometer
FLEET_SERVICE_PLAN = [
    (0, "تغيير زيت", "تغيير زيت وفلاتر", 2450.0, 45, 58000.0),
    (0, "إطارات", "تغيير إطارات أمامية", 8600.0, 100, 52000.0),
    (1, "صيانة دورية", "صيانة دورية 80 ألف كم", 5400.0, 35, 80000.0),
    (2, "تغيير زيت", "تغيير زيت محرك ديزل", 3100.0, 25, 128000.0),
    (3, "صيانة دورية", "صيانة دورية شاملة", 9800.0, 60, 180000.0),
    (4, "وقود", "تموين وقود - دفعة المصنع", 4200.0, 8, 39000.0),
    (5, "إطارات", "تغيير إطار خلفي", 3900.0, 20, 94000.0),
]


def ensure_fleet_service_types():
    types = {}
    for name, category in FLEET_SERVICE_TYPES:
        service_type = env["fleet.service.type"].search([("name", "=", name)], limit=1)
        if not service_type:
            service_type = attempt("نوع خدمة %s" % name, lambda n=name, c=category: create("fleet.service.type", {
                "name": n,
                "category": c,
            }))
        if service_type:
            types[name] = service_type
    return types


def ensure_fleet_models():
    models = {}
    for brand_name, model_name in FLEET_MODEL_PLAN:
        brand = env["fleet.vehicle.model.brand"].search([("name", "=", brand_name)], limit=1)
        if not brand:
            brand = attempt("ماركة %s" % brand_name, lambda n=brand_name: create("fleet.vehicle.model.brand", {"name": n}))
        if not brand:
            continue
        model = env["fleet.vehicle.model"].search([
            ("name", "=", model_name), ("brand_id", "=", brand.id),
        ], limit=1)
        if not model:
            model = attempt("موديل %s" % model_name, lambda n=model_name, b=brand: create("fleet.vehicle.model", {
                "name": n,
                "brand_id": b.id,
            }))
        if model:
            models["%s %s" % (brand_name, model_name)] = model
    return models


def fill_fleet(company, employees, vendors):
    log("13) إدارة السيارات (fleet)...")
    if not need("fleet.vehicle", "fleet.vehicle.odometer"):
        return 0
    service_types = ensure_fleet_service_types()
    models = ensure_fleet_models()
    running = env["fleet.vehicle.state"].search([("name", "=", "قيد التشغيل")], limit=1)
    if not running:
        running = attempt("حالة سيارة", lambda: create("fleet.vehicle.state", {
            "name": "قيد التشغيل", "sequence": 1,
        }))
    workshop = env["fleet.vehicle.state"].search([("name", "=", "في الورشة")], limit=1)
    if not workshop:
        workshop = attempt("حالة سيارة", lambda: create("fleet.vehicle.state", {
            "name": "في الورشة", "sequence": 2,
        }))

    vehicles = []
    profiles = {}
    for index, (name, brand, model_name, license_plate, fuel, year, odometer, value, driver_index) in enumerate(VEHICLE_PLAN):
        # one straight line per vehicle: km go up as the date comes closer
        profiles[index] = (odometer, random.randint(30, 70))
        vehicle = env["fleet.vehicle"].search([("license_plate", "=", license_plate)], limit=1)
        if not vehicle:
            driver_partner = env["res.partner"].search([
                ("ref", "=", "%s-DRV-%02d" % (FLEET_MARK, index + 1)),
            ], limit=1)
            if not driver_partner:
                employee = employees[driver_index] if driver_index < len(employees) else None
                driver_partner = attempt("سائق %s" % name, lambda e=employee, i=index: create("res.partner", {
                    "name": e.name if e else "سائق %d" % (i + 1),
                    "company_type": "person",
                    "phone": eg_phone(),
                    "ref": "%s-DRV-%02d" % (FLEET_MARK, i + 1),
                }))
            values = {
                "name": "%s %s" % (name, year),
                "license_plate": license_plate,
                "fuel_type": fuel,
                "model_year": year,
                "odometer": odometer,
                "car_value": value,
                "acquisition_date": ago(random.randint(300, 1500)),
                "company_id": company.id,
                "vehicle_type": "car",
                "seats": 5 if model_name != "Sprinter" else 3,
                "doors": 4 if model_name not in ("D-Max", "Sprinter", "L300") else 2,
                "color": pick(["أبيض", "فضي", "رمادي", "أسود"]),
                "transmission": "automatic" if model_name in ("Corolla", "Elantra") else "manual",
            }
            model = models.get("%s %s" % (brand, model_name))
            if model:
                values["model_id"] = model.id
            if running:
                values["state_id"] = running.id
            if driver_partner:
                values["driver_id"] = driver_partner.id
            if driver_index < len(employees):
                values["driver_employee_id"] = employees[driver_index].id
            vehicle = attempt("سيارة %s" % name, lambda v=values: create("fleet.vehicle", v))
        if vehicle:
            vehicles.append(vehicle)
    log("   %d سيارة" % len(vehicles))

    for index, service_name, amount, days_ago, months, label in FLEET_CONTRACT_PLAN:
        if index >= len(vehicles):
            continue
        vehicle = vehicles[index]
        if env["fleet.vehicle.log.contract"].search_count([
            ("vehicle_id", "=", vehicle.id), ("name", "=", label),
        ]):
            continue
        service_type = service_types.get(service_name)
        insurer = vendors.get("insurance")
        values = {
            "vehicle_id": vehicle.id,
            "name": label,
            "amount": amount,
            "start_date": ago(days_ago),
            "expiration_date": ago(days_ago - months * 30),
            "cost_frequency": "yearly",
            "company_id": company.id,
        }
        if service_type:
            values["cost_subtype_id"] = service_type.id
        if insurer:
            values["insurer_id"] = insurer[0].id
            values["purchaser_id"] = insurer[0].id
        attempt("عقد %s" % label, lambda v=values: create("fleet.vehicle.log.contract", v))

    for index, service_name, description, amount, days_ago, _planned_odometer in FLEET_SERVICE_PLAN:
        if index >= len(vehicles):
            continue
        vehicle = vehicles[index]
        if env["fleet.vehicle.log.services"].search_count([
            ("vehicle_id", "=", vehicle.id), ("description", "=", description),
        ]):
            continue
        service_type = service_types.get(service_name)
        vendor = vendors.get("workshop") or vendors.get("fuel")
        base, rate = profiles.get(index, (0.0, 40))
        values = {
            "vehicle_id": vehicle.id,
            "description": description,
            "amount": amount,
            "date": ago(days_ago),
            "state": "done",
            "odometer": round(base - days_ago * rate, 1),
            "company_id": company.id,
        }
        if service_type:
            values["service_type_id"] = service_type.id
        if vendor:
            values["vendor_id"] = vendor[0].id
        attempt("خدمة %s" % description, lambda v=values: create("fleet.vehicle.log.services", v))

    readings = 0
    for index, vehicle in enumerate(vehicles):
        base, rate = profiles.get(index, (vehicle.odometer or 0.0, 40))
        for days_ago in (150, 90, 30):
            value = round(base - days_ago * rate, 1)
            reading_date = ago(days_ago)
            if env["fleet.vehicle.odometer"].search_count([
                ("vehicle_id", "=", vehicle.id), ("date", "=", reading_date),
            ]):
                continue
            if attempt("قراءة عداد %s" % vehicle.name, lambda v=vehicle, val=value, d=reading_date: create("fleet.vehicle.odometer", {
                "vehicle_id": v.id,
                "value": val,
                "date": d,
                "unit": "kilometers",
                "driver_id": v.driver_id.id if v.driver_id else False,
            })):
                readings += 1
    log("   %d عقد، %d زيارة صيانة، %d قراءة عداد" % (
        env["fleet.vehicle.log.contract"].search_count([("vehicle_id", "in", [v.id for v in vehicles])]),
        env["fleet.vehicle.log.services"].search_count([("vehicle_id", "in", [v.id for v in vehicles])]),
        readings,
    ))
    return len(vehicles)


# --------------------------------------------------------------------------
# 14) CRM: leads, opportunities and activities
# --------------------------------------------------------------------------
# key, kind, title, company, contact, city, expected revenue, priority, stage,
# opened (days ago), state, deadline (days from today), activity (kind, days),
# quiet days (last stage update), customer index (-1 = a new prospect company)
CRM_PLAN = [
    # key, kind, title, company, contact, city, expected revenue, priority, stage,
    # opened (days ago), state, deadline (days from today), activity (kind, days),
    # quiet days (last stage update), customer index (None = a new prospect company),
    # tags
    ("01", "lead", "طلب عرض سعر تقاوي طماطم هجين", "شركة الدلتا للاستثمار الزراعي",
     "مصطفى النجار", "طنطا", 145000.0, "2", "new", 2, "open", 20, ("call", 2), None, None,
     ("مزارع كبيرة",)),
    ("02", "lead", "استفسار عن أسعار تقاوي الخيار", "مؤسسة الصفا للتجارة والتوريدات",
     "هبة الغزالي", "المنصورة", 92000.0, "1", "new", 6, "open", 15, None, 9, None,
     ("توزيع",)),
    ("03", "lead", "تجهيز صوب زراعية ببذور معتمدة", "شركة الوادي للتنمية الزراعية",
     "كريم بدوي", "الإسكندرية", 260000.0, "2", "new", 1, "open", 30, ("meeting", 3), None, None,
     ("مزارع كبيرة",)),
    ("04", "opportunity", "توريد تقاوي طماطم لموسم الشتاء", "",
     "سامح الشامي", "الجيزة", 780000.0, "3", "qualified", 12, "open", 40, ("call", 1), None, 0,
     ("مزارع كبيرة",)),
    ("05", "opportunity", "عرض سعر بذور فلفل هجين", "شركة النخيل للاستثمار الزراعي",
     "منى الجندي", "الفيوم", 410000.0, "2", "qualified", 18, "open", 35, None, 11, None,
     ("توزيع",)),
    ("06", "opportunity", "اتفاقية توريد سنوية للتقاوي", "",
     "رضا الفقي", "المنيا", 1250000.0, "3", "qualified", 25, "open", 60, None, 16, 3,
     ("مزارع كبيرة", "توزيع")),
    ("07", "opportunity", "مناقصة وزارة الزراعة - تقاوي معتمدة", "شركة الأمل للتوريدات الزراعية",
     "إبراهيم الطحاوي", "القاهرة", 2400000.0, "3", "proposition", 9, "open", 12, ("meeting", 2), None, None,
     ("مناقصة حكومية",)),
    ("08", "opportunity", "توريد عبوات تعبئة 24 عبوة", "",
     "شيماء العشري", "بنها", 310000.0, "2", "proposition", 14, "open", 21, None, None, 5,
     ("توزيع",)),
    ("09", "opportunity", "عقد تصدير بذور إلى السودان", "شركة سيناء للتعبئة والتغليف",
     "يوسف مرسي", "دمياط", 1650000.0, "3", "proposition", 21, "open", 28, None, 13, None,
     ("تصدير",)),
    ("10", "opportunity", "توريد تقاوي طماطم 200 كجم", "",
     "خالد الشرقاوي", "المحلة الكبرى", 640000.0, "2", "proposition", 40, "won", 0, None, None, 1,
     ("مزارع كبيرة",)),
    ("11", "opportunity", "بذور خيار لمشروع صوب", "شركة البركة للتنمية الزراعية",
     "نورهان عبد العاطي", "أسيوط", 275000.0, "1", "proposition", 55, "won", 0, None, None, None,
     ("مزارع كبيرة",)),
    ("12", "opportunity", "توريد بيتموس ومستلزمات مشاتل", "",
     "وليد سليمان", "الزقازيق", 480000.0, "2", "proposition", 33, "won", 0, None, None, 7,
     ("توزيع",)),
    ("13", "opportunity", "طلب عرض سعر تقاوي بطيخ", "شركة حورس للتجارة والتوريدات",
     "طارق الشرقاوي", "دمنهور", 190000.0, "1", "proposition", 30, "lost", 0, None, None, None,
     ("توزيع",)),
    ("14", "opportunity", "توريد تقاوي خيار لعميل حكومي", "شركة طيبة للاستثمار الزراعي",
     "أسماء الشامي", "سوهاج", 520000.0, "0", "proposition", 45, "lost", 0, None, None, None,
     ("مناقصة حكومية",)),
    ("15", "opportunity", "تجديد عقد توريد سنوي", "",
     "عمر عبد الحميد", "كفر الشيخ", 380000.0, "1", "proposition", 50, "lost", 0, None, None, 9,
     ("مزارع كبيرة",)),
]

CRM_TAGS = ["مزارع كبيرة", "تصدير", "توزيع", "مناقصة حكومية"]

CRM_LOST_REASONS = [
    "السعر أعلى من المنافسين",
    "العميل أجّل المشروع",
    "اتعاقد مع مورد تاني",
]


def crm_stages():
    """The pipeline stages as they are on this database: new, qualified, proposition, won."""
    stages = env["crm.stage"].search([], order="sequence, id")
    open_stages = stages.filtered(lambda stage: not stage.is_won)
    won = stages.filtered(lambda stage: stage.is_won)[:1]
    if not open_stages or not won:
        return {}

    def nth(index):
        return open_stages[min(index, len(open_stages) - 1)]

    return {
        "new": nth(0),
        "qualified": nth(1),
        "proposition": nth(2),
        "won": won,
    }


def crm_salespeople():
    """The users that are already on the database, so the pipeline is spread over them."""
    users = env["res.users"].search([
        ("share", "=", False),
        ("active", "=", True),
        ("login", "!=", "__system__"),
    ], order="id")
    return users or env["res.users"].browse(env.uid)


def ensure_crm_tags():
    tags = {}
    for index, name in enumerate(CRM_TAGS):
        tag = env["crm.tag"].search([("name", "=", name)], limit=1)
        if not tag:
            tag = attempt("وسم CRM %s" % name, lambda n=name, i=index: create("crm.tag", {
                "name": n,
                "color": i + 1,
            }))
        if tag:
            tags[name] = tag
    return tags


def ensure_crm_lost_reasons():
    reasons = {}
    for name in CRM_LOST_REASONS:
        reason = env["crm.lost.reason"].search([("name", "=", name)], limit=1)
        if not reason:
            reason = attempt("سبب خسارة %s" % name, lambda n=name: create("crm.lost.reason", {"name": n}))
        if reason:
            reasons[name] = reason
    return reasons


def crm_leads():
    """Our own CRM records, archived ones (lost) included."""
    if "crm.lead" not in env:
        return env["res.company"].browse()
    return env["crm.lead"].with_context(active_test=False).search([
        ("description", "ilike", CRM_MARK),
    ])


def fill_crm(company, customers):
    log("14) إدارة العملاء المحتملين (CRM)...")
    if not need("crm.lead", "crm.stage", "res.users"):
        return env["res.company"].browse()
    stages = crm_stages()
    if not stages:
        skipped("مفيش مراحل CRM على الداتابيز دي")
        return env["res.company"].browse()
    salespeople = crm_salespeople()
    # without the "Leads" setting everything has to be an opportunity, otherwise
    # the pipeline view (which only shows opportunities) would hide them
    use_leads = any(user.has_group("crm.group_use_lead") for user in salespeople)
    tags = ensure_crm_tags()
    reasons = ensure_crm_lost_reasons()
    lost_reasons = [reasons[name] for name in CRM_LOST_REASONS if name in reasons]
    if not lost_reasons:
        fallback = env["crm.lost.reason"].search([], limit=1)
        lost_reasons = [fallback] if fallback else []
    lost_count = 0
    activity_xmlids = {}
    for kind, xmlid in (("call", "mail.mail_activity_data_call"),
                        ("meeting", "mail.mail_activity_data_meeting")):
        if env.ref(xmlid, raise_if_not_found=False):
            activity_xmlids[kind] = xmlid

    for index, row in enumerate(CRM_PLAN):
        (key, kind, title, company_name, contact, city, revenue, priority, stage_key,
         opened, state, deadline, activity, quiet_days, customer_index, tag_names) = row
        marker = "%s-%s" % (CRM_MARK, key)
        if env["crm.lead"].with_context(active_test=False).search_count([
            ("description", "ilike", marker),
        ]):
            continue

        partner = None
        if customer_index is not None and customers:
            partner = customers[customer_index % len(customers)]
            company_name = partner.name
        else:
            partner = env["res.partner"].search([("ref", "=", marker)], limit=1)
            if not partner:
                partner = attempt("شركة محتملة %s" % company_name, lambda n=company_name, c=city, m=marker: create(
                    "res.partner", {
                        "name": n,
                        "company_type": "company",
                        "city": c,
                        "country_id": company.country_id.id,
                        "phone": eg_phone(),
                        "email": "info@%s.%s" % (pick(LATIN_SLUGS), pick(COMPANY_MAIL_DOMAINS)),
                        "ref": m,
                    }))

        values = {
            "name": title,
            "type": kind if use_leads else "opportunity",
            "partner_id": partner.id if partner else False,
            "partner_name": company_name,
            "contact_name": contact,
            "email_from": "%s%d@%s" % (pick(LATIN_SLUGS), random.randint(11, 99), pick(EMAIL_DOMAINS)),
            "phone": eg_phone(),
            "city": city,
            "country_id": company.country_id.id,
            "expected_revenue": revenue,
            "priority": priority,
            "user_id": salespeople[index % len(salespeople)].id,
            "date_deadline": TODAY + timedelta(days=deadline),
            "description": "<p>%s</p><p>%s - %s</p>" % (marker, contact, company_name),
        }
        picked = [tags[name] for name in tag_names if name in tags]
        if picked:
            values["tag_ids"] = [(6, 0, [tag.id for tag in picked])]

        lead = attempt("فرصة %s" % title, lambda v=values: create("crm.lead", v))
        if not lead:
            continue

        if stage_key in ("qualified", "proposition"):
            attempt("مرحلة %s" % title, lambda l=lead, s=stages[stage_key]: l.write({"stage_id": s.id}))
        if quiet_days:
            # nothing happened on this one for a while: back-date the last stage move
            attempt("آخر تحديث %s" % title, lambda l=lead, d=when(ago(quiet_days), 11): l.write({
                "date_last_stage_update": d,
            }))
        if state == "won":
            attempt("كسب %s" % title, lambda l=lead: l.action_set_won())
            attempt("تاريخ الإغلاق %s" % title, lambda l=lead, d=when(ago(max(opened - 4, 1)), 15): l.write({
                "date_closed": d,
            }))
        elif state == "lost":
            reason = lost_reasons[lost_count % len(lost_reasons)] if lost_reasons else None
            lost_count += 1
            attempt("خسارة %s" % title, lambda l=lead, r=reason: l.action_set_lost(
                lost_reason_id=r.id if r else False))
            attempt("تاريخ الإغلاق %s" % title, lambda l=lead, d=when(ago(max(opened - 6, 1)), 15): l.write({
                "date_closed": d,
            }))
        if activity and state == "open" and activity_xmlids:
            activity_kind, activity_days = activity
            xmlid = activity_xmlids.get(activity_kind)
            if xmlid:
                attempt("نشاط %s" % title, lambda l=lead, x=xmlid, days=activity_days: l.activity_schedule(
                    act_type_xmlid=x,
                    date_deadline=TODAY + timedelta(days=days),
                    summary="متابعة %s" % contact,
                    user_id=l.user_id.id or env.uid,
                ))

    leads = crm_leads()
    by_stage = {}
    for lead in leads:
        by_stage[lead.stage_id.name] = by_stage.get(lead.stage_id.name, 0) + 1
    open_leads = leads.filtered(lambda l: lead_status(l) == "pending")
    quiet = open_leads.filtered(lambda l: l.date_last_stage_update and
                                l.date_last_stage_update < when(ago(7), 0))
    activities = env["mail.activity"].search([
        ("res_model", "=", "crm.lead"),
        ("res_id", "in", leads.ids),
    ]) if "mail.activity" in env else []
    log("   %d ليد/فرصة (%s)" % (
        len(leads),
        "، ".join("%s=%d" % (name, number) for name, number in sorted(by_stage.items())),
    ))
    log("   %d مكسب | %d خسارة | %d من غير نشاط من أكتر من أسبوع | %d نشاط مجدول" % (
        len(leads.filtered(lambda l: lead_status(l) == "won")),
        len(leads.filtered(lambda l: lead_status(l) == "lost")),
        len(quiet),
        len(activities),
    ))
    return leads


# --------------------------------------------------------------------------
# 11) summary
# --------------------------------------------------------------------------
def count(model, domain):
    return env[model].search_count(domain) if model in env else 0


def print_summary(company):
    log("")
    log("=" * 66)
    log("ملخص الداتا - %s - %s" % (company.name, company.currency_id.name))
    log("=" * 66)

    log("   عملاء: %d | موردين: %d" % (
        count("res.partner", [("ref", "=like", CUST_REF + "-%")]),
        count("res.partner", [("ref", "=like", VEND_REF + "-%")]),
    ))
    log("   منتجات: %d (منها %d متتبعة باللوط)" % (
        count("product.product", [("default_code", "in", [p[0] for p in PRODUCT_PLAN])]),
        count("product.product", [("default_code", "in", [p[0] for p in PRODUCT_PLAN]), ("tracking", "!=", "none")]),
    ))

    if "stock.warehouse" in env:
        log("   مخازن: %d | مواقع داخلية: %d" % (
            count("stock.warehouse", [("company_id", "=", company.id)]),
            count("stock.location", [("usage", "=", "internal")]),
        ))

    if "mrp.production" in env:
        orders = env["mrp.production"].search([("origin", "=like", MO_MARK + "-%")])
        log("   تصنيع: %d BoM | %d أمر تصنيع (%s)" % (
            count("mrp.bom", [("code", "=like", "BOM-%")]),
            len(orders),
            "، ".join("%s=%d" % (state, len(orders.filtered(lambda m: m.state == state)))
                      for state in ("draft", "confirmed", "progress", "done")
                      if orders.filtered(lambda m: m.state == state)),
        ))
        log("   مراكز عمل: %d | عمليات على الـ BoM: %d" % (
            count("mrp.workcenter", []),
            count("mrp.routing.workcenter", []),
        ))

    if "purchase.order" in env:
        orders = env["purchase.order"].search([("partner_ref", "=like", PO_MARK + "-%")])
        log("   مشتريات: %d أمر (%s)" % (
            len(orders),
            "، ".join("%s=%d" % (state, len(orders.filtered(lambda o: o.state == state)))
                      for state in ("draft", "sent", "purchase", "cancel")
                      if orders.filtered(lambda o: o.state == state)),
        ))

    if "sale.order" in env:
        orders = env["sale.order"].search([("client_order_ref", "=like", SO_MARK + "-%")])
        log("   مبيعات: %d أمر (%s)" % (
            len(orders),
            "، ".join("%s=%d" % (state, len(orders.filtered(lambda o: o.state == state)))
                      for state in ("draft", "sent", "sale", "cancel")
                      if orders.filtered(lambda o: o.state == state)),
        ))

    if "stock.picking" in env:
        pickings = env["stock.picking"].search([])
        done = pickings.filtered(lambda p: p.state == "done")
        log("   حركات مخزن: %d مستند (%d مرحل)" % (len(pickings), len(done)))
        for code, label in (("incoming", "استلام"), ("outgoing", "تسليم"),
                            ("internal", "تحويل داخلي"), ("mrp_operation", "تصنيع")):
            subset = pickings.filtered(lambda p: p.picking_type_code == code)
            if subset:
                log("      %s: %d (%d مرحل)" % (label, len(subset), len(subset.filtered(lambda p: p.state == "done"))))
        backorders = pickings.filtered(lambda p: p.backorder_id)
        if backorders:
            log("      backorders: %d (منها %d مفتوح)" % (
                len(backorders), len(backorders.filtered(lambda p: p.state != "done")),
            ))
    log("   تحويلات داخلية: %d | إتلاف: %d | تسويات جرد: %d | مرتجعات عميل: %d" % (
        STATS.get("internal", 0), STATS.get("scrap", 0),
        STATS.get("adjustments", 0), STATS.get("returns", 0),
    ))

    if "account.move" in env:
        invoices = env["account.move"].search([("move_type", "=", "out_invoice"), ("state", "=", "posted")])
        bills = env["account.move"].search([("move_type", "=", "in_invoice"), ("state", "=", "posted")])
        paid_invoices = len([m for m in invoices if m.payment_state in ("paid", "in_payment")])
        paid_bills = len([m for m in bills if m.payment_state in ("paid", "in_payment")])
        log("   محاسبة: %d فاتورة عميل (%d مدفوعة) | %d فاتورة مورد (%d مدفوعة) | %d قيد تسوية" % (
            len(invoices), paid_invoices, len(bills), paid_bills,
            count("account.move", [("ref", "=", ACC_MARK)]),
        ))
        debit = credit = 0.0
        for line in env["account.move.line"].search([("parent_state", "=", "posted")]):
            debit += line.debit
            credit += line.credit
        log("   ميزان المراجعة: مدين %.2f | دائن %.2f | الفرق %.2f" % (
            debit, credit, round(debit - credit, 2),
        ))

    if "hr.employee" in env:
        log("   HR: %d قسم | %d وظيفة | %d موظف | %d إجازة (%d معتمدة) | %d حضور" % (
            count("hr.department", []),
            count("hr.job", []),
            count("hr.employee", [("name", "in", [e[0] for e in EMPLOYEE_PLAN])]),
            count("hr.leave", []),
            count("hr.leave", [("state", "=", "validate")]),
            count("hr.attendance", []),
        ))

    if "fleet.vehicle" in env:
        vehicles = env["fleet.vehicle"].search([("license_plate", "in", [v[3] for v in VEHICLE_PLAN])])
        log("   fleet: %d سيارة | %d عقد | %d صيانة | %d قراءة عداد" % (
            len(vehicles),
            count("fleet.vehicle.log.contract", [("vehicle_id", "in", vehicles.ids)]),
            count("fleet.vehicle.log.services", [("vehicle_id", "in", vehicles.ids)]),
            count("fleet.vehicle.odometer", [("vehicle_id", "in", vehicles.ids)]),
        ))

    if "crm.lead" in env:
        crm_records = crm_leads()
        if crm_records:
            open_records = crm_records.filtered(lambda l: lead_status(l) == "pending")
            log("   CRM: %d ليد/فرصة (%d مفتوح) | %d مكسب | %d خسارة | %d نشاط مجدول | متوقع %.0f ج.م" % (
                len(crm_records),
                len(open_records),
                len(crm_records.filtered(lambda l: lead_status(l) == "won")),
                len(crm_records.filtered(lambda l: lead_status(l) == "lost")),
                count("mail.activity", [("res_model", "=", "crm.lead"), ("res_id", "in", crm_records.ids)]),
                sum(open_records.mapped("expected_revenue")),
            ))

    if "stock.quant" in env:
        on_hand = env["stock.quant"].search([
            ("product_id.default_code", "in", ["FG-TOM", "FG-CUC", "FG-BOX", "RAW-TOM", "SEMI-TOM"]),
            ("location_id.usage", "=", "internal"),
        ])
        totals = {}
        for quant in on_hand:
            code = quant.product_id.default_code
            totals[code] = totals.get(code, 0.0) + quant.quantity
        log("   مخزون متاح: %s" % " | ".join(
            "%s=%.1f" % (code, totals.get(code, 0.0))
            for code in ("RAW-TOM", "SEMI-TOM", "FG-TOM", "FG-CUC", "FG-BOX")
        ))

    if SKIPPED:
        log("")
        log("   اتخطى في الرن ده:")
        for message in SKIPPED:
            log("      - %s" % message)
    else:
        log("   مفيش حاجة اتخطت - كل الموديولات موجودة.")
    log("=" * 66)


# --------------------------------------------------------------------------
# the script
# --------------------------------------------------------------------------
def fill():
    company = ensure_company()
    log("")
    log("داتا تجريبية - %s - الشركة: %s (%s)" % (
        TODAY, company.name, company.currency_id.name,
    ))

    sale_tax, purchase_tax = vat_taxes()
    log("1) الضريبة: %s" % (
        "%s (%s%%)" % (sale_tax.name, sale_tax.amount) if sale_tax else "مفيش ضريبة على الداتابيز دي"
    ))

    log("2) العملاء والموردين...")
    customers, vendors = ensure_partners(company)

    log("3) المنتجات...")
    products = ensure_products(company, sale_tax, purchase_tax)

    log("4) المخازن والمواقع...")
    warehouses, locations = ensure_warehouses(company)

    log("5) المخزون الافتتاحي...")
    ensure_opening_stock(products, locations)

    log("6) مراكز العمل والـ BoMs...")
    centers = ensure_workcenters(company)
    boms = ensure_boms(products, centers)

    log("7) المشتريات...")
    purchase_orders = fill_purchasing(company, vendors, products, locations, purchase_tax)

    log("8) التصنيع...")
    manufacturing_orders = fill_manufacturing(company, products, centers, boms)

    log("9) المبيعات...")
    sales_orders = fill_sales(company, customers, products, warehouses, sale_tax)

    log("10) باقي حركات المخزن...")
    fill_internal_transfers(company, products, warehouses, locations)
    fill_scrap(company, products, locations)
    fill_inventory_adjustments(company, products, locations)
    fill_customer_return(company, products, sales_orders)

    log("11) قيود التسوية...")
    fill_accounting_adjustments(company)

    _employee_count, employees = fill_hr(company)
    fill_fleet(company, employees, vendors)

    fill_crm(company, customers)

    print_summary(company)
    env.cr.commit()
    log("تم الحفظ (commit).")


fill()
