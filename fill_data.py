# -*- coding: utf-8 -*-
"""Demo data for a test database on Odoo 19, Egyptian company flavour.

Run it through the Odoo shell, no imports of odoo needed:

    odoo-bin shell -d test19 < fill_data.py

What it fills:

* the KPI Board data: customers, vendors, products, purchase orders, sale
  orders, customer invoices, vendor bills, payments, stock, CRM
  opportunities, point of sale takings and a few activities
* manufacturing: raw materials, a semi-finished product, two finished
  products, three BoMs (one single level, one two level), stock for the
  components, and manufacturing orders in draft / confirmed / in progress /
  done with lot numbers
* HR: departments, job positions, employees with a wage on their contract
  version, leave requests (approved and pending) and attendance for this week
* accounting: two posted adjustment entries, so the ledger, the trial
  balance and the P&L are not empty
* inventory adjustments: two physical count adjustments (one up, one down)
* a deliberate mix of invoices and bills: fully paid, partially paid, open
* two extra warehouses with their own stock
* real done stock documents: vendor receipts (some with lots) and customer
  deliveries (some partially delivered), dated over the last weeks

Everything is Egyptian on purpose: EGP, 14% VAT when the chart has it,
Arabic names, Egyptian cities and phone numbers, prices and wages that make
sense together.

Safe to run twice: every section checks whether its own records already exist
and skips if they do. Every risky section runs inside a savepoint, so one
failure is rolled back on its own instead of leaving the run half done.
A module that is not installed on the database is skipped with a log line.
"""

import random
from datetime import date, datetime, timedelta

from faker import Faker

fake = Faker("ar_EG")
RANDOM_SEED = 20261207
MARK = "KPIDEMO"
MRP_MARK = "MRPDEMO"
HR_MARK = "HRDEMO"
ACC_MARK = "ACCDEMO"
INV_MARK = "INVDEMO"
STK_MARK = "STKDOC"
TODAY = date.today()

# quantities that were put in stock without a stock move (opening balances),
# kept so the end-of-run reconciliation can add them back
OPENING_STOCK = {}

random.seed(RANDOM_SEED)


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------
def log(message):
    print(message)


def ago(days):
    return TODAY - timedelta(days=days)


def when(day, hour=10):
    return datetime(day.year, day.month, day.day, hour, 0, 0)


def attempt(label, callback, default=None):
    """Run one block inside a savepoint so its failure cannot break the run."""
    try:
        with env.cr.savepoint():
            return callback()
    except Exception as error:  # noqa: BLE001 - demo script, never die halfway
        log("   ! تم تخطي %s (%s)" % (label, error))
        return default


def money(low, high):
    return round(random.uniform(low, high), 2)


def pick(sequence):
    return random.choice(list(sequence))


EG_CITIES = [
    "القاهرة", "الجيزة", "طنطا", "المنصورة", "الإسكندرية", "الزقازيق",
    "بنها", "دمياط", "الفيوم", "سوهاج", "المنيا", "أسيوط", "كفر الشيخ",
]

EG_STREETS = [
    "شارع الجيش", "شارع البحر", "شارع سعد زغلول", "شارع الجمهورية",
    "شارع المديرية", "شارع النيل", "شارع بورسعيد", "شارع التحرير",
]

SALE_PRODUCTS = [
    ("بذور طماطم هجين 10 جم", 240.0, 340.0),
    ("بذور خيار هجين 50 جم", 420.0, 560.0),
    ("بذور كوسة هجين 100 جم", 180.0, 240.0),
    ("تقاوي بطاطس معتمدة 1 كجم", 950.0, 1250.0),
    ("سماد نترات كالسيوم 25 كجم", 780.0, 980.0),
    ("سماد ورقى متوازن 1 لتر", 260.0, 350.0),
    ("مبيد حشري 1 لتر", 640.0, 820.0),
    ("بيتموس مشتل 50 لتر", 320.0, 430.0),
    ("شبكة صوبة زراعية 100 متر", 1450.0, 1800.0),
    ("خرطوم رى بالتنقيط 400 متر", 1100.0, 1400.0),
]

# Invoices by how many days back they are dated. Deliberately heavier in the
# recent weeks so Today / Week / Month all have figures, with a tail older
# than 90 days so the 90+ aging bucket fills too. No payment terms are set,
# so the due date equals the invoice date and "days back" is "days overdue".
INVOICE_SCHEDULE = [
    (0, 3), (1, 2), (2, 2), (3, 2), (4, 2), (5, 2), (6, 2),
    (8, 2), (10, 2), (12, 2), (14, 2), (17, 2), (20, 2), (23, 2), (26, 2),
    (29, 2), (33, 2), (37, 2), (42, 2), (47, 2), (52, 2), (57, 2),
    (63, 2), (70, 2), (78, 2), (86, 2),
    (96, 1), (108, 1), (122, 1), (140, 1), (158, 1),
]


AR_FIRST_NAMES = [
    "أحمد", "محمد", "مصطفى", "إبراهيم", "خالد", "طارق", "هشام", "وليد",
    "سامح", "رضا", "عمر", "كريم", "محمود", "ياسر", "شريف", "نورهان",
    "هبة", "سارة", "منى", "أسماء", "مي", "دعاء", "شيماء", "إيمان",
]

AR_FAMILY_NAMES = [
    "شعيب", "عبد الرحمن", "السيد", "الشرقاوي", "النجار", "الحديدي",
    "عبد العاطي", "الغزالي", "الشامي", "بدوي", "سليمان", "العشري",
    "الطحاوي", "مرسي", "الجندي", "الفقي", "حسنين", "عبد الحميد",
]

AR_COMPANY_NAMES = [
    "النيل", "الدلتا", "الوفاء", "الأمل", "الصفا", "الوادي", "الشرق",
    "المروة", "البركة", "طيبة", "حورس", "سيناء", "الريف", "النخيل",
    "الزهراء", "الوطنية",
]

AR_COMPANY_PATTERNS = [
    "شركة %s للبذور",
    "شركة %s للتقاوي",
    "مؤسسة %s للتجارة",
    "مصنع %s للبذور",
    "شركة %s للاستثمار الزراعي",
    "مؤسسة %s للتوريدات الزراعية",
    "شركة %s للتعبئة والتغليف",
]


def arabic_person():
    return "%s %s" % (pick(AR_FIRST_NAMES), pick(AR_FAMILY_NAMES))


def arabic_company():
    return pick(AR_COMPANY_PATTERNS) % pick(AR_COMPANY_NAMES)


AR_LEAD_TOPICS = [
    "توريد تقاوي طماطم", "تعاقد بذور خيار", "مشروع صوبة زراعية",
    "توريد أسمدة موسم الشتاء", "تجهيز مشتل جديد", "توريد شبكات رى",
    "برنامج مبيدات للموسم", "توسعة مساحة البطاطس", "توريد بيتموس",
]

AR_BILL_LINES = [
    "توريد خامات تعبئة", "خدمة نقل وشحن", "صيانة خط التعبئة",
    "أجور عمالة موسمية", "كهرباء ومياه المصنع", "توريد ملصقات طباعة",
    "إيجار مخزن", "قطع غيار ماكينات",
]


def eg_address():
    return "%s، %s، %s" % (
        "%d %s" % (random.randint(3, 90), pick(EG_STREETS)),
        pick(EG_CITIES),
        "مصر",
    )


def vat_taxes():
    """Egyptian VAT (14%) when the chart has it, 15% otherwise, else none."""
    if "account.tax" not in env:
        return env["account.tax"], env["account.tax"]
    domain = [("company_id", "=", env.company.id)]
    sale = env["account.tax"].search(
        domain + [("type_tax_use", "=", "sale"), ("amount", "=", 14.0)], limit=1
    ) or env["account.tax"].search(
        domain + [("type_tax_use", "=", "sale"), ("amount", "=", 15.0)], limit=1
    )
    purchase = env["account.tax"].search(
        domain + [("type_tax_use", "=", "purchase"), ("amount", "=", 14.0)], limit=1
    ) or env["account.tax"].search(
        domain + [("type_tax_use", "=", "purchase"), ("amount", "=", 15.0)], limit=1
    )
    return sale, purchase


# --------------------------------------------------------------------------
# 0) make the database look Egyptian (best effort, only on an empty ledger)
# --------------------------------------------------------------------------
def ensure_egyptian_company():
    company = env.company
    egp = env.ref("base.EGP", raise_if_not_found=False)
    egypt = env.ref("base.eg", raise_if_not_found=False)
    posted = 0
    if "account.move" in env:
        posted = env["account.move"].search_count([("state", "=", "posted")])
    if posted or not egp or not egypt:
        return company
    values = {}
    if company.currency_id.id != egp.id:
        values["currency_id"] = egp.id
    if company.country_id.id != egypt.id:
        values["country_id"] = egypt.id
    if company.name in ("My Company", "شركتي", "YourCompany"):
        values["name"] = "شركة النيل للتقاوي والبذور"
    if values:
        def apply():
            company.write(values)
            return True

        if attempt("تحويل الشركة لمصر والجنيه المصري", apply):
            log("   الشركة اتحولت: %s - %s - %s" % (
                company.name, company.country_id.name, company.currency_id.name
            ))
    return company


# --------------------------------------------------------------------------
# the script
# --------------------------------------------------------------------------
def fill():
    company = ensure_egyptian_company()
    log("Demo data - %s - company: %s (%s)" % (
        TODAY, company.name, company.currency_id.name
    ))

    vat_sale, vat_purchase = vat_taxes()
    sale_taxes = [(6, 0, vat_sale.ids)]
    purchase_taxes = [(6, 0, vat_purchase.ids)]

    already = env["res.partner"].search_count([("ref", "=", MARK)])
    if already:
        log("   يوجد داتا ديمو قبل كده (%d partner) - هكمل اللي ناقص بس" % already)

    bank_journal = env["account.journal"].search(
        [("type", "=", "bank"), ("company_id", "=", company.id)], limit=1
    )
    expense_accounts = env["account.account"].search(
        [("account_type", "in", ("expense", "expense_direct_cost")),
         ("company_ids", "in", [company.id])],
        limit=4,
    )
    if not expense_accounts:
        expense_accounts = env["account.account"].search(
            [("account_type", "in", ("expense", "expense_direct_cost"))], limit=4
        )

    # ------------------------------------------------------------------ 1
    # customers
    customers = env["res.partner"].search(
        [("ref", "=", MARK), ("customer_rank", ">", 0)]
    )
    if not customers:
        log("1) عملاء...")
        for _index in range(12):
            customers |= env["res.partner"].create({
                "name": arabic_company(),
                "email": fake.company_email(),
                "phone": fake.phone_number(),
                "street": eg_address(),
                "city": pick(EG_CITIES),
                "country_id": company.country_id.id,
                "customer_rank": 1,
                "ref": MARK,
            })
    log("   %d عميل" % len(customers))

    # ------------------------------------------------------------------ 2
    # products
    products = env["product.product"].search([("default_code", "=like", "KPD-%")])
    if not products:
        log("2) منتجات...")
        product_fields = env["product.product"]._fields
        for index, (name, cost, price) in enumerate(SALE_PRODUCTS):
            values = {
                "name": name,
                "default_code": "KPD-%03d" % (index + 1),
                "type": "consu",
                "standard_price": cost,
                "list_price": price,
                "sale_ok": True,
                "purchase_ok": True,
                "taxes_id": sale_taxes,
                "supplier_taxes_id": purchase_taxes,
            }
            if "is_storable" in product_fields:
                values["is_storable"] = True
            products |= env["product.product"].create(values)
    log("   %d منتج" % len(products))
    if not products:
        products = env["product.product"].search([], limit=10)
    if not products:
        log("! مفيش منتجات على الداتابيز دي، مش هينفع أكمل. ثبّت موديول Sales أو ضيف منتج يدوي.")
        return

    # ------------------------------------------------------------------ 3
    # vendors
    vendors = env["res.partner"].search(
        [("ref", "=", MARK), ("supplier_rank", ">", 0)]
    )
    if not vendors:
        log("3) موردين...")
        for _index in range(12):
            vendors |= env["res.partner"].create({
                "name": arabic_company(),
                "email": fake.company_email(),
                "phone": fake.phone_number(),
                "street": eg_address(),
                "city": pick(EG_CITIES),
                "country_id": company.country_id.id,
                "supplier_rank": 5,
                "ref": MARK,
            })
    log("   %d مورد" % len(vendors))

    # ------------------------------------------------------------------ 4
    # purchase orders, backdated
    if "purchase.order" in env:
        existing = env["purchase.order"].search_count(
            [("partner_id", "in", vendors.ids)]
        )
        if not existing:
            log("4) أوامر شراء...")

            def make_pos():
                for _index in range(30):
                    day = ago(random.randint(0, 88))
                    order = env["purchase.order"].create({
                        "partner_id": pick(vendors).id,
                        "date_order": when(day),
                        "order_line": [
                            (0, 0, {
                                "product_id": pick(products).id,
                                "product_qty": random.randint(10, 50),
                                "price_unit": money(120, 1400),
                                "tax_ids": purchase_taxes,
                            })
                            for _line in range(random.randint(1, 3))
                        ],
                    })
                    order.button_confirm()
                return True

            attempt("أوامر الشراء", make_pos)
        log("   أوامر الشراء جاهزة")

    # ------------------------------------------------------------------ 5
    # sale orders: some today, some yesterday, the rest across the window
    existing = env["sale.order"].search_count([("partner_id", "in", customers.ids)])
    if not existing:
        log("5) أوامر بيع...")

        def make_sales():
            days = [0, 0, 0, 0, 0, 1, 1, 1, 1] + [
                random.randint(2, 88) for _index in range(26)
            ]
            for day_back in days:
                order = env["sale.order"].create({
                    "partner_id": pick(customers).id,
                    "date_order": when(ago(day_back), random.randint(9, 17)),
                    "order_line": [
                        (0, 0, {
                            "product_id": pick(products).id,
                            "product_uom_qty": random.randint(1, 8),
                            "price_unit": money(240, 1800),
                            "tax_ids": sale_taxes,
                        })
                        for _line in range(random.randint(1, 3))
                    ],
                })
                order.action_confirm()
            # a few still open as quotations
            for _index in range(5):
                env["sale.order"].create({
                    "partner_id": pick(customers).id,
                    "date_order": when(ago(random.randint(0, 20))),
                    "order_line": [
                        (0, 0, {
                            "product_id": pick(products).id,
                            "product_uom_qty": random.randint(1, 5),
                            "price_unit": money(240, 1800),
                            "tax_ids": sale_taxes,
                        })
                    ],
                })
            return True

        attempt("أوامر البيع", make_sales)
    log("   أوامر البيع جاهزة")

    # ------------------------------------------------------------------ 6
    # customer invoices, spread over time, then payments on some of them
    existing = env["account.move"].search_count(
        [("move_type", "=", "out_invoice"), ("partner_id", "in", customers.ids)]
    )
    invoices = env["account.move"]
    if not existing:
        log("6) فواتير العملاء...")

        def make_invoices():
            made = env["account.move"]
            failures = 0
            for days_back, count in INVOICE_SCHEDULE:
                for _index in range(count):
                    day = ago(days_back)
                    # one savepoint per invoice: a single bad one must not
                    # throw away the other fifty
                    try:
                        with env.cr.savepoint():
                            invoice = env["account.move"].create({
                                "move_type": "out_invoice",
                                "partner_id": pick(customers).id,
                                "invoice_date": day,
                                "date": day,
                                # due on receipt. Without a payment term Odoo
                                # defaults invoice_date_due to today, which
                                # would put every invoice in the 0-30 bucket.
                                "invoice_date_due": day,
                                "invoice_payment_term_id": False,
                                "invoice_line_ids": [
                                    (0, 0, {
                                        "product_id": pick(products).id,
                                        "quantity": random.randint(1, 6),
                                        "price_unit": money(240, 1800),
                                        "tax_ids": sale_taxes,
                                    })
                                    for _line in range(random.randint(1, 3))
                                ],
                            })
                            invoice.action_post()
                            if invoice.invoice_date_due != day:
                                try:
                                    invoice.invoice_date_due = day
                                except Exception:
                                    pass
                            made |= invoice
                    except Exception as error:
                        failures += 1
                        if failures <= 2:
                            log("   ! فاتورة اتخطت: %s" % error)
                        if failures >= 5:
                            log("   ! فشل كتير في الفواتير، بوقف هنا وأكمل الباقي")
                            return made
            return made

        invoices = attempt("فواتير العملاء", make_invoices, env["account.move"])
    else:
        invoices = env["account.move"].search([
            ("move_type", "=", "out_invoice"),
            ("partner_id", "in", customers.ids),
        ])
    log("   %d فاتورة" % len(invoices))

    # payments: a quarter settled in full, a tenth part paid, the rest open
    if invoices and bank_journal:
        already_paid = env["account.payment"].search_count(
            [("partner_id", "in", customers.ids)]
        )
        if not already_paid:
            log("   دفعات على جزء من الفواتير...")

            def make_payments():
                paid = 0
                for invoice in invoices:
                    if not invoice.invoice_date or invoice.invoice_date >= TODAY:
                        continue
                    if invoice.amount_residual <= 0:
                        continue
                    roll = random.random()
                    if roll < 0.25:
                        amount = invoice.amount_residual
                    elif roll < 0.35:
                        amount = round(invoice.amount_residual * random.uniform(0.4, 0.7), 2)
                    else:
                        continue
                    latest = min(
                        TODAY,
                        invoice.invoice_date + timedelta(days=random.randint(1, 20)),
                    )
                    wizard = env["account.payment.register"].with_context(
                        active_model="account.move",
                        active_ids=invoice.ids,
                    ).create({
                        "payment_date": latest,
                        "amount": amount,
                        "journal_id": bank_journal.id,
                    })
                    wizard.action_create_payments()
                    paid += 1
                return paid

            settled = attempt("الدفعات", make_payments, 0)
            log("   %s دفعة" % settled)
    else:
        log("   ! مفيش bank journal، الدفعات اتخطت")

    # ------------------------------------------------------------------ 7
    # vendor bills: this is what gives expenses and gross margin
    existing = env["account.move"].search_count(
        [("move_type", "=", "in_invoice"), ("partner_id", "in", vendors.ids)]
    )
    bills = env["account.move"]
    if not existing:
        log("7) فواتير الموردين (المصروفات)...")

        def make_bills():
            made = env["account.move"]
            for _index in range(22):
                day = ago(random.randint(0, 85))
                line = {
                    "name": pick(AR_BILL_LINES),
                    "quantity": 1,
                    "price_unit": money(3000, 60000),
                    "tax_ids": purchase_taxes,
                }
                if expense_accounts:
                    line["account_id"] = pick(expense_accounts).id
                else:
                    line["product_id"] = pick(products).id
                bill = env["account.move"].create({
                    "move_type": "in_invoice",
                    "partner_id": pick(vendors).id,
                    "invoice_date": day,
                    "date": day,
                    "invoice_date_due": day + timedelta(days=30),
                    "invoice_line_ids": [(0, 0, line)],
                })
                bill.action_post()
                if bill.invoice_date_due != day + timedelta(days=30):
                    try:
                        bill.invoice_date_due = day + timedelta(days=30)
                    except Exception:
                        pass
                made |= bill
            return made

        bills = attempt("فواتير الموردين", make_bills, env["account.move"])
    else:
        bills = env["account.move"].search([
            ("move_type", "=", "in_invoice"),
            ("partner_id", "in", vendors.ids),
        ])
    log("   %d فاتورة مورد" % len(bills))

    if bills and bank_journal:
        already_paid = env["account.payment"].search_count(
            [("partner_id", "in", vendors.ids)]
        )
        if not already_paid:
            def pay_some_bills():
                paid = 0
                for bill in bills[:6]:
                    if bill.amount_residual <= 0:
                        continue
                    wizard = env["account.payment.register"].with_context(
                        active_model="account.move",
                        active_ids=bill.ids,
                    ).create({
                        "payment_date": min(TODAY, bill.invoice_date + timedelta(days=12)),
                        "journal_id": bank_journal.id,
                    })
                    wizard.action_create_payments()
                    paid += 1
                return paid

            settled = attempt("دفعات الموردين", pay_some_bills, 0)
            log("   %s دفعة مورد" % settled)

    # ------------------------------------------------------------------ 8
    # CRM opportunities. type must be opportunity: a plain lead is not counted
    # by the pipeline card.
    if "crm.lead" in env:
        existing = env["crm.lead"].search_count(
            [("partner_id", "in", customers.ids)]
        )
        if not existing:
            log("8) فرص البيع في CRM...")

            def make_leads():
                for _index in range(45):
                    env["crm.lead"].create({
                        "name": "فرصة بيع - %s" % pick(AR_LEAD_TOPICS),
                        "type": "opportunity",
                        "partner_id": pick(customers).id,
                        "expected_revenue": money(20000, 400000),
                        "probability": pick([10, 25, 40, 60, 75, 90]),
                    })
                return True

            attempt("فرص CRM", make_leads)
        log("   فرص CRM جاهزة")

    # ------------------------------------------------------------------ 9
    # stock on hand and reorder points
    if "stock.quant" in env and "stock.warehouse" in env:
        warehouse = env["stock.warehouse"].search(
            [("company_id", "=", company.id)], limit=1
        )
        if warehouse:
            existing = env["stock.quant"].search_count(
                [("product_id", "in", products.ids), ("quantity", ">", 0)]
            )
            if not existing:
                log("9) مخزون...")

                def make_stock():
                    location = warehouse.lot_stock_id
                    for product in products:
                        env["stock.quant"]._update_available_quantity(
                            product, location, random.randint(20, 400)
                        )
                    if "stock.warehouse.orderpoint" in env:
                        for product in products[:4]:
                            on_hand = sum(
                                env["stock.quant"].search([
                                    ("product_id", "=", product.id),
                                    ("location_id", "=", location.id),
                                ]).mapped("quantity")
                            )
                            env["stock.warehouse.orderpoint"].create({
                                "product_id": product.id,
                                "warehouse_id": warehouse.id,
                                "location_id": location.id,
                                "product_min_qty": on_hand + 50,
                                "product_max_qty": on_hand + 200,
                            })
                    return True

                attempt("المخزون", make_stock)
            log("   مخزون جاهز")

    # ------------------------------------------------------------------ 10
    # point of sale takings for today, best effort
    if "pos.order" in env and "pos.session" in env:
        existing = env["pos.order"].search_count([])
        if not existing:
            log("10) نقطة البيع...")

            def make_pos_orders():
                config = env["pos.config"].search(
                    [("company_id", "=", company.id)], limit=1
                )
                if not config:
                    return "no config"
                session = env["pos.session"].search(
                    [("config_id", "=", config.id), ("state", "=", "opened")], limit=1
                )
                if not session:
                    session = env["pos.session"].create({
                        "config_id": config.id,
                        "user_id": env.uid,
                    })
                    session.action_pos_session_open()
                for _index in range(8):
                    amount = money(150, 2400)
                    env["pos.order"].create({
                        "session_id": session.id,
                        "partner_id": pick(customers).id,
                        "date_order": when(TODAY, random.randint(9, 18)),
                        "amount_tax": 0.0,
                        "amount_total": amount,
                        "amount_paid": amount,
                        "amount_return": 0.0,
                        "lines": [
                            (0, 0, {
                                "product_id": pick(products).id,
                                "qty": 1,
                                "price_unit": amount,
                                "price_subtotal": amount,
                                "price_subtotal_incl": amount,
                                "tax_ids": [(6, 0, [])],
                            })
                        ],
                    })
                return True

            attempt("نقطة البيع", make_pos_orders)
        log("   نقطة البيع جاهزة")

    # ------------------------------------------------------------------ 11
    # a few open activities for the footer
    if "mail.activity" in env:
        existing = env["mail.activity"].search_count(
            [("res_model", "=", "res.partner"), ("res_id", "in", customers.ids)]
        )
        if not existing:
            def make_activities():
                activity_type = env["mail.activity.type"].search([], limit=1)
                if not activity_type:
                    return "no type"
                for offset, partner in enumerate(customers[:8]):
                    env["mail.activity"].create({
                        "res_model": "res.partner",
                        "res_model_id": env["ir.model"]._get("res.partner").id,
                        "res_id": partner.id,
                        "activity_type_id": activity_type.id,
                        "date_deadline": ago(offset * 2),
                        "summary": "متابعة عرض السعر",
                        "user_id": env.uid,
                    })
                return True

            attempt("الأنشطة", make_activities)

    # ------------------------------------------------------------------ 12
    # warehouses, manufacturing, HR, accounting, stock documents
    fill_sale_invoice_links(company, customers)
    fill_warehouses(company)
    fill_manufacturing(company, sale_taxes, purchase_taxes)
    fill_hr(company)
    fill_accounting_adjustments(company)
    fill_inventory_adjustments(company)
    fill_payment_mix(company, invoices, bills, bank_journal)
    fill_stock_documents(company, vendors, customers, sale_taxes, purchase_taxes)

    # ------------------------------------------------------------------ 13
    env.cr.commit()
    log("تم الحفظ (commit).")

    print_summary(company)

    # what the dashboard will now read, straight from the module itself
    if "kpi.board" in env:
        data = env["kpi.board"].get_board_data("month")
        log("")
        log("لوحة المؤشرات هتقول كده دلوقتي:")
        log("   الإيراد (%s): %s %s" % (data["period_label"], data["revenue"], data["currency"]))
        log("   المقارنة: %s" % data["delta"]["text"])
        log("   أعمار الذمم: %s" % " / ".join(
            "%s=%s" % (row["label"], row["amount"]) for row in data["aging"]
        ))
        log("   مصروفات: %s - هامش: %s" % (data["rvc"]["expenses"], data["rvc"]["margin"]))
        log("   الشريط الجانبي: %s" % " | ".join(
            "%s %s" % (item["label"], item["value"]) for item in data["rail"]
        ))
        log("   تذييل: %s" % (data["footer_right"] or "-"))
    else:
        log("   (موديول kpi_board مش متثبت على الداتابيز دي)")


# --------------------------------------------------------------------------
# 11b) invoice a few confirmed sale orders, so some invoices match an order
# --------------------------------------------------------------------------
def fill_sale_invoice_links(company, customers):
    if "sale.order" not in env or "account.move" not in env:
        return
    if env["account.move"].search_count([
        ("move_type", "=", "out_invoice"),
        ("invoice_origin", "!=", False),
    ]):
        log("11b) فيه فواتير متولدة من أوامر بيع قبل كده - اتخطى")
        return
    orders = env["sale.order"].search([
        ("state", "=", "sale"),
        ("partner_id", "in", customers.ids),
        ("invoice_ids", "=", False),
    ], limit=6)
    if not orders:
        log("11b) كل أوامر البيع مفوترة قبل كده - اتخطى")
        return
    log("11b) فواتير متولدة من أوامر بيع...")
    made = 0

    def invoice_orders():
        count = 0
        for order in orders:
            try:
                with env.cr.savepoint():
                    invoice = order._create_invoices()
                    invoice.action_post()
                    count += 1
            except Exception as error:
                log("   ! أمر بيع اتخطى: %s" % error)
        return count

    made = attempt("فواتير أوامر البيع", invoice_orders, 0)
    log("   %s فاتورة من أمر بيع" % made)


# --------------------------------------------------------------------------
# 12) two extra warehouses
# --------------------------------------------------------------------------
def fill_warehouses(company):
    if "stock.warehouse" not in env:
        log("12) مفيش مخازن (stock) على الداتابيز دي - اتخطت المخازن الزيادة")
        return env["res.company"].browse()
    log("12) مخازن إضافية...")
    made = env["stock.warehouse"]
    for code, name in (("WH2", "فرع طنطا"), ("WH3", "فرع الإسكندرية")):
        warehouse = env["stock.warehouse"].search(
            [("code", "=", code), ("company_id", "=", company.id)], limit=1
        )
        if not warehouse:
            def create_warehouse(code=code, name=name):
                return env["stock.warehouse"].create({
                    "name": name,
                    "code": code,
                    "company_id": company.id,
                })

            warehouse = attempt("مخزن %s" % name, create_warehouse)
        if warehouse:
            made |= warehouse
    log("   %d مخزن إضافي" % len(made))
    return made


# --------------------------------------------------------------------------
# 13) manufacturing: components, BoMs, stock, manufacturing orders
# --------------------------------------------------------------------------
MRP_PRODUCTS = [
    # code, name, uom, weight, buy, manufacture, tracking, cost, price
    ("MRP-RAW-TOM", "بذور طماطم خام", "kg", 1.0, True, False, "none", 850.0, 0.0),
    ("MRP-RAW-CUC", "بذور خيار خام", "kg", 1.0, True, False, "none", 1200.0, 0.0),
    ("MRP-RAW-BAG", "كيس تغليف 100 جم", "unit", 0.01, True, False, "none", 2.5, 0.0),
    ("MRP-RAW-BOX", "كرتونة تغليف 24 عبوة", "unit", 0.35, True, False, "none", 12.0, 0.0),
    ("MRP-RAW-LBL", "ملصق طباعة", "unit", 0.001, True, False, "none", 0.4, 0.0),
    ("MRP-SEMI-MIX", "خليط بذور مشتل - نصف مصنّع", "kg", 1.0, False, True, "lot", 990.0, 0.0),
    ("MRP-FIN-TOM", "عبوة بذور طماطم 100 جم", "unit", 0.11, False, True, "lot", 87.9, 145.0),
    ("MRP-FIN-MIX", "كرتونة خليط مشتل 1 كجم", "unit", 1.4, False, True, "lot", 1002.0, 1250.0),
]

MRP_BOMS = [
    {
        "code": "MRPDEMO-BOM-TOM",
        "product": "MRP-FIN-TOM",
        "qty": 1.0,
        "uom": "unit",
        "lines": [("MRP-RAW-TOM", 0.1, "kg"), ("MRP-RAW-BAG", 1.0, "unit"),
                  ("MRP-RAW-LBL", 1.0, "unit")],
    },
    {
        "code": "MRPDEMO-BOM-MIX",
        "product": "MRP-FIN-MIX",
        "qty": 1.0,
        "uom": "unit",
        "lines": [("MRP-SEMI-MIX", 1.0, "kg"), ("MRP-RAW-BOX", 1.0, "unit")],
    },
    {
        "code": "MRPDEMO-BOM-SEMI",
        "product": "MRP-SEMI-MIX",
        "qty": 1.0,
        "uom": "kg",
        "lines": [("MRP-RAW-TOM", 0.6, "kg"), ("MRP-RAW-CUC", 0.4, "kg")],
    },
]

# product, bom code, quantity, state to leave the MO in
MRP_MO_PLAN = [
    ("MRP-FIN-TOM", "MRPDEMO-BOM-TOM", 200.0, "confirmed"),
    ("MRP-FIN-MIX", "MRPDEMO-BOM-MIX", 20.0, "confirmed"),
    ("MRP-FIN-TOM", "MRPDEMO-BOM-TOM", 300.0, "progress"),
    ("MRP-FIN-TOM", "MRPDEMO-BOM-TOM", 50.0, "done"),
    ("MRP-SEMI-MIX", "MRPDEMO-BOM-SEMI", 40.0, "draft"),
]


def uom_of(kind):
    xmlid = "uom.product_uom_kgm" if kind == "kg" else "uom.product_uom_unit"
    return env.ref(xmlid)


def mrp_route(kind):
    if kind == "buy":
        return (
            env.ref("purchase_stock.route_warehouse0_buy", raise_if_not_found=False)
            or env["stock.route"].search([("name", "=", "Buy")], limit=1)
        )
    return (
        env.ref("mrp.route_warehouse0_manufacture", raise_if_not_found=False)
        or env["stock.route"].search([("name", "=", "Manufacture")], limit=1)
    )


def fill_manufacturing(company, sale_taxes, purchase_taxes):
    if "mrp.bom" not in env or "stock.quant" not in env:
        log("13) موديول التصنيع (mrp) مش متثبت على الداتابيز دي - اتخطت داتا التصنيع")
        return
    log("13) داتا التصنيع (خامات - BoM - أوامر تصنيع)...")

    warehouse = env["stock.warehouse"].search(
        [("company_id", "=", company.id)], order="id", limit=1
    )
    stock_location = warehouse.lot_stock_id
    mrp_type = env["stock.picking.type"].search(
        [("code", "=", "mrp_operation"), ("warehouse_id", "=", warehouse.id)], limit=1
    )

    # --- products ---------------------------------------------------------
    products = {}
    for code, name, uom_kind, weight, buy_ok, mfg_ok, tracking, cost, price in MRP_PRODUCTS:
        product = env["product.product"].search([("default_code", "=", code)], limit=1)
        if not product:
            def create_product(code=code, name=name, uom_kind=uom_kind, weight=weight,
                               buy_ok=buy_ok, mfg_ok=mfg_ok, tracking=tracking,
                               cost=cost, price=price):
                uom = uom_of(uom_kind)
                route = mrp_route("buy" if buy_ok else "mfg")
                return env["product.product"].create({
                    "name": name,
                    "default_code": code,
                    "type": "consu",
                    "is_storable": True,
                    "uom_id": uom.id,
                    "weight": weight,
                    "standard_price": cost,
                    "list_price": price,
                    "sale_ok": price > 0,
                    "purchase_ok": buy_ok,
                    "tracking": tracking,
                    "taxes_id": sale_taxes,
                    "supplier_taxes_id": purchase_taxes,
                    "route_ids": [(6, 0, route.ids)] if route else [(6, 0, [])],
                })

            product = attempt("منتج %s" % name, create_product)
        if product:
            products[code] = product
    log("   %d منتج تصنيع" % len(products))

    # --- BoMs -------------------------------------------------------------
    boms = {}
    for spec in MRP_BOMS:
        bom = env["mrp.bom"].search([("code", "=", spec["code"])], limit=1)
        if not bom:
            def create_bom(spec=spec):
                product = products.get(spec["product"])
                if not product:
                    return False
                lines = []
                for line_code, qty, line_uom in spec["lines"]:
                    component = products.get(line_code)
                    if not component:
                        continue
                    lines.append((0, 0, {
                        "product_id": component.id,
                        "product_qty": qty,
                        "product_uom_id": uom_of(line_uom).id,
                    }))
                return env["mrp.bom"].create({
                    "code": spec["code"],
                    "product_tmpl_id": product.product_tmpl_id.id,
                    "product_qty": spec["qty"],
                    "product_uom_id": uom_of(spec["uom"]).id,
                    "type": "normal",
                    "consumption": "flexible",
                    "bom_line_ids": lines,
                })

            bom = attempt("BoM %s" % spec["code"], create_bom)
        if bom:
            boms[spec["code"]] = bom
    log("   %d BoM" % len(boms))

    # --- a work center and one operation on the two-level BoM -------------
    if "mrp.workcenter" in env and boms.get("MRPDEMO-BOM-MIX"):
        def make_operation():
            workcenter = env["mrp.workcenter"].search(
                [("name", "=", "خط التعبئة")], limit=1
            ) or env["mrp.workcenter"].create({
                "name": "خط التعبئة",
                "code": "PACK",
                "costs_hour": 95.0,
                "company_id": company.id,
            })
            bom = boms["MRPDEMO-BOM-MIX"]
            if not bom.operation_ids:
                env["mrp.routing.workcenter"].create({
                    "name": "تعبئة وتغليف",
                    "bom_id": bom.id,
                    "workcenter_id": workcenter.id,
                    "time_cycle_manual": 5.0,
                    "time_mode": "manual",
                })
            return True

        attempt("مركز العمل والعمليات", make_operation)

    # --- component stock in the main warehouse ----------------------------
    opening = {
        "MRP-RAW-TOM": (120.0, None),
        "MRP-RAW-CUC": (80.0, None),
        "MRP-RAW-BAG": (5000.0, None),
        "MRP-RAW-BOX": (400.0, None),
        "MRP-RAW-LBL": (5000.0, None),
        "MRP-SEMI-MIX": (60.0, "SEMI-2026-001"),
    }

    def make_component_stock():
        for code, (qty, lot_name) in opening.items():
            product = products.get(code)
            if not product:
                continue
            existing = env["stock.quant"].search_count([
                ("product_id", "=", product.id),
                ("location_id", "=", stock_location.id),
                ("quantity", ">", 0),
            ])
            if existing:
                continue
            lot = False
            if lot_name and product.tracking != "none":
                lot = env["stock.lot"].search(
                    [("name", "=", lot_name), ("product_id", "=", product.id)], limit=1
                ) or env["stock.lot"].create({
                    "name": lot_name,
                    "product_id": product.id,
                    "company_id": company.id,
                })
            env["stock.quant"]._update_available_quantity(
                product, stock_location, qty, lot_id=lot or None
            )
            OPENING_STOCK[code] = OPENING_STOCK.get(code, 0.0) + qty
        return True

    if not attempt("مخزون الخامات", make_component_stock):
        log("   ! مخزون الخامات اتخطى")

    # --- stock in the extra warehouses ------------------------------------
    def make_branch_stock():
        branches = env["stock.warehouse"].search(
            [("company_id", "=", company.id), ("id", "!=", warehouse.id)], order="id"
        )
        if not branches:
            return "no branch"
        pairs = [
            (branches[0], "MRP-FIN-TOM", 40.0, "FG-TOM-2026-001"),
            (branches[-1], "MRP-FIN-MIX", 25.0, "FG-MIX-2026-001"),
            (branches[-1], "MRP-RAW-TOM", 30.0, None),
        ]
        for branch, code, qty, lot_name in pairs:
            product = products.get(code)
            if not product:
                continue
            location = branch.lot_stock_id
            if env["stock.quant"].search_count([
                ("product_id", "=", product.id),
                ("location_id", "=", location.id),
                ("quantity", ">", 0),
            ]):
                continue
            lot = False
            if lot_name and product.tracking != "none":
                lot = env["stock.lot"].create({
                    "name": lot_name,
                    "product_id": product.id,
                    "company_id": company.id,
                })
            env["stock.quant"]._update_available_quantity(
                product, location, qty, lot_id=lot or None
            )
            OPENING_STOCK[code] = OPENING_STOCK.get(code, 0.0) + qty
        return True

    attempt("مخزون الفروع", make_branch_stock)

    # --- manufacturing orders --------------------------------------------
    if env["mrp.production"].search_count([("origin", "=", MRP_MARK)]):
        log("   أوامر التصنيع موجودة قبل كده - اتخطت")
    else:
        def make_orders():
            made = env["mrp.production"]
            for code, bom_code, qty, wanted_state in MRP_MO_PLAN:
                product = products.get(code)
                bom = boms.get(bom_code)
                if not product or not bom or not mrp_type:
                    continue
                mo = env["mrp.production"].create({
                    "product_id": product.id,
                    "bom_id": bom.id,
                    "product_qty": qty,
                    "product_uom_id": product.uom_id.id,
                    "picking_type_id": mrp_type.id,
                    "location_src_id": stock_location.id,
                    "location_dest_id": stock_location.id,
                    "date_start": when(ago(random.randint(0, 12)), 8),
                    "origin": MRP_MARK,
                    "user_id": env.uid,
                })
                if wanted_state == "draft":
                    made |= mo
                    continue
                mo.action_confirm()
                mo.action_assign()
                if wanted_state == "progress":
                    mo.qty_producing = qty * 0.4
                    for move in mo.move_raw_ids:
                        move.quantity = move.product_uom_qty * 0.4
                        move.picked = True
                elif wanted_state == "done":
                    lot = env["stock.lot"].create({
                        "name": "FG-TOM-%s" % mo.name.replace("/", "-"),
                        "product_id": product.id,
                        "company_id": company.id,
                    })
                    mo.lot_producing_ids = [(6, 0, lot.ids)]
                    mo.qty_producing = qty
                    for move in mo.move_raw_ids:
                        move.quantity = move.product_uom_qty
                        move.picked = True
                    for move in mo.move_finished_ids:
                        move.quantity = qty
                        if move.move_line_ids:
                            move.move_line_ids.write({"lot_id": lot.id})
                        else:
                            move.move_line_ids = [(0, 0, {
                                "lot_id": lot.id,
                                "quantity": qty,
                                "location_id": stock_location.id,
                                "location_dest_id": stock_location.id,
                            })]
                    result = mo.button_mark_done()
                    if isinstance(result, dict) and result.get("res_model"):
                        log("   ! أمر %s رجع معالج %s" % (mo.name, result["res_model"]))
                made |= mo
            return made

        orders = attempt("أوامر التصنيع", make_orders, env["mrp.production"])
        if orders:
            log("   %d أمر تصنيع" % len(orders))

    states = {}
    for mo in env["mrp.production"].search([("origin", "=", MRP_MARK)]):
        states[mo.state] = states.get(mo.state, 0) + 1
    log("   الحالات: %s" % ", ".join("%s=%d" % item for item in sorted(states.items())))


# --------------------------------------------------------------------------
# 14) HR: departments, jobs, employees, wages, leaves, attendance
# --------------------------------------------------------------------------
def fill_hr(company):
    if "hr.employee" not in env:
        log("14) موديول الموظفين (hr) مش متثبت على الداتابيز دي - اتخطت داتا HR")
        return
    log("14) داتا الموارد البشرية...")

    departments = {}
    for name in ("الإنتاج", "الجودة", "المشتريات", "المبيعات"):
        department = env["hr.department"].search(
            [("name", "=", name), ("company_id", "=", company.id)], limit=1
        )
        if not department:
            department = attempt("قسم %s" % name, lambda name=name: env["hr.department"].create({
                "name": name, "company_id": company.id,
            }))
        if department:
            departments[name] = department

    jobs = {}
    job_specs = [
        ("مشرف إنتاج", "الإنتاج"), ("فني تعبئة", "الإنتاج"),
        ("أخصائي جودة", "الجودة"), ("مسؤول مشتريات", "المشتريات"),
        ("مندوب مبيعات", "المبيعات"), ("محاسب", "المبيعات"),
    ]
    for name, department_name in job_specs:
        job = env["hr.job"].search(
            [("name", "=", name), ("company_id", "=", company.id)], limit=1
        )
        if not job:
            department = departments.get(department_name)
            job = attempt("وظيفة %s" % name, lambda name=name, department=department: env["hr.job"].create({
                "name": name,
                "department_id": department.id if department else False,
                "company_id": company.id,
            }))
        if job:
            jobs[name] = job
    log("   %d قسم / %d وظيفة" % (len(departments), len(jobs)))

    employees = env["hr.employee"].search([("identification_id", "=like", HR_MARK + "-%")])
    if not employees:
        employee_specs = [
            ("مشرف إنتاج", "الإنتاج", 18500.0, 0),
            ("فني تعبئة", "الإنتاج", 9500.0, 0),
            ("فني تعبئة", "الإنتاج", 9200.0, 0),
            ("أخصائي جودة", "الجودة", 14000.0, 0),
            ("مسؤول مشتريات", "المشتريات", 16000.0, 0),
            ("محاسب", "المبيعات", 13500.0, 0),
        ]
        created = env["hr.employee"]
        for index, (job_name, department_name, wage, manager_index) in enumerate(employee_specs):
            def create_employee(index=index, job_name=job_name, department_name=department_name,
                                wage=wage, manager_index=manager_index):
                department = departments.get(department_name)
                job = jobs.get(job_name)
                employee = env["hr.employee"].create({
                    "name": arabic_person(),
                    "work_email": "emp%02d@nile-seeds.com.eg" % (index + 1),
                    "work_phone": fake.phone_number(),
                    "mobile_phone": fake.phone_number(),
                    "department_id": department.id if department else False,
                    "job_id": job.id if job else False,
                    "identification_id": "%s-%02d" % (HR_MARK, index + 1),
                    "company_id": company.id,
                })
                start = ago(random.randint(120, 900))
                if "hr.version" in env and employee.version_id:
                    employee.version_id.write({
                        "wage": wage,
                        "contract_date_start": start,
                        "date_version": start,
                    })
                elif "hr.contract" in env:
                    env["hr.contract"].create({
                        "name": "عقد - %s" % employee.name,
                        "employee_id": employee.id,
                        "wage": wage,
                        "date_start": start,
                        "state": "open",
                    })
                return employee

            employee = attempt("موظف %s" % job_name, create_employee)
            if employee:
                created |= employee
        # a manager on two of them
        if len(created) >= 3:
            def set_managers():
                created[1].parent_id = created[0].id
                created[2].parent_id = created[0].id
                return True

            attempt("مدير مباشر", set_managers)
        employees = created
    log("   %d موظف" % len(employees))

    if employees and "hr.leave" in env:
        existing = env["hr.leave"].search_count([("employee_id", "in", employees.ids)])
        if not existing:
            def make_leaves():
                leave_type = env["hr.leave.type"].search(
                    [("requires_allocation", "=", False)], limit=1
                ) or env["hr.leave.type"].search([], limit=1)
                if not leave_type:
                    return "no leave type"
                plan = [
                    (employees[0], ago(21), ago(19), "validate"),
                    (employees[1], ago(14), ago(13), "validate"),
                    (employees[3], TODAY + timedelta(days=6), TODAY + timedelta(days=8), "confirm"),
                ]
                for employee, start, end, wanted in plan:
                    try:
                        with env.cr.savepoint():
                            leave = env["hr.leave"].create({
                                "employee_id": employee.id,
                                "holiday_status_id": leave_type.id,
                                "request_date_from": start,
                                "request_date_to": end,
                                "name": "إجازة - %s" % employee.name,
                            })
                            if wanted == "validate":
                                try:
                                    leave.action_approve()
                                except Exception:
                                    pass
                                if leave.state not in ("validate",):
                                    leave.write({"state": "validate"})
                    except Exception as error:
                        log("   ! إجازة اتخطت: %s" % error)
                return True

            attempt("الإجازات", make_leaves)
        log("   إجازات: %d" % env["hr.leave"].search_count([("employee_id", "in", employees.ids)]))

    if employees and "hr.attendance" in env:
        existing = env["hr.attendance"].search_count([("employee_id", "in", employees.ids)])
        if not existing:
            def make_attendance():
                made = 0
                for offset in range(7):
                    day = ago(offset)
                    if day.weekday() in (4, 5):  # الجمعة والسبت
                        continue
                    for employee in employees[:4]:
                        env["hr.attendance"].create({
                            "employee_id": employee.id,
                            "check_in": when(day, 8),
                            "check_out": when(day, 16),
                        })
                        made += 1
                return made

            made = attempt("الحضور", make_attendance, 0)
            log("   %s سجل حضور" % made)


# --------------------------------------------------------------------------
# 15) accounting adjustments
# --------------------------------------------------------------------------
def fill_accounting_adjustments(company):
    if "account.move" not in env or "account.journal" not in env:
        log("15) مفيش محاسبة على الداتابيز دي - اتخطت قيود التسوية")
        return
    if env["account.move"].search_count([("ref", "=", ACC_MARK)]):
        log("15) قيود التسوية موجودة قبل كده - اتخطت")
        return
    log("15) قيود محاسبية (افتتاحي + تسوية)...")
    journal = env["account.journal"].search(
        [("type", "=", "general"), ("company_id", "=", company.id)], limit=1
    )
    if not journal:
        log("   ! مفيش قيد يومية عامة - اتخطى")
        return

    def account_of(*kinds):
        for kind in kinds:
            account = env["account.account"].search(
                [("account_type", "=", kind), ("company_ids", "in", [company.id])], limit=1
            ) or env["account.account"].search([("account_type", "=", kind)], limit=1)
            if account:
                return account
        return env["account.account"]

    asset = account_of("asset_current")
    equity = account_of("equity", "equity_unaffected")
    expense = account_of("expense") or account_of("expense_direct_cost")
    liability = account_of("liability_current")
    if not (asset and equity and expense and liability):
        log("   ! حسابات ناقصة - اتخطت القيود")
        return

    entries = [
        ("قيد افتتاحي - أرصدة أول المدة", ago(88), [(asset, 250000.0, 0.0), (equity, 0.0, 250000.0)]),
        ("تسوية إيجار المخزن ومرافق الشهر", ago(35), [(expense, 45000.0, 0.0), (liability, 0.0, 45000.0)]),
    ]

    def make_entries():
        for label, day, lines in entries:
            move = env["account.move"].create({
                "move_type": "entry",
                "journal_id": journal.id,
                "date": day,
                "ref": ACC_MARK,
                "line_ids": [
                    (0, 0, {
                        "name": label,
                        "account_id": account.id,
                        "debit": debit,
                        "credit": credit,
                    })
                    for account, debit, credit in lines
                ],
            })
            move.action_post()
        return True

    if attempt("قيود التسوية", make_entries):
        log("   %d قيد مرحل" % env["account.move"].search_count([("ref", "=", ACC_MARK)]))


# --------------------------------------------------------------------------
# 16) inventory adjustments (physical count)
# --------------------------------------------------------------------------
def fill_inventory_adjustments(company):
    if "stock.quant" not in env or "stock.warehouse" not in env:
        log("16) مفيش مخازن - اتخطت تسويات الجرد")
        return
    if env["stock.move"].search_count([("reference", "=like", INV_MARK + "%")]):
        log("16) تسويات الجرد موجودة قبل كده - اتخطت")
        return
    log("16) تسويات جرد فعلي...")
    warehouse = env["stock.warehouse"].search(
        [("company_id", "=", company.id)], order="id", limit=1
    )
    if not warehouse:
        return
    location = warehouse.lot_stock_id
    plans = [
        ("KPD-002", 12.0, "زيادة جرد فعلي - فرق عد"),
        ("KPD-005", -5.0, "عجز جرد فعلي - تلف"),
    ]

    def make_adjustments():
        done = 0
        for sku, delta, reason in plans:
            product = env["product.product"].search([("default_code", "=", sku)], limit=1)
            if not product:
                continue
            on_hand = sum(env["stock.quant"].search([
                ("product_id", "=", product.id),
                ("location_id", "=", location.id),
            ]).mapped("quantity"))
            quant = env["stock.quant"].with_context(inventory_mode=True).create({
                "product_id": product.id,
                "location_id": location.id,
                "inventory_quantity": on_hand + delta,
                "inventory_quantity_set": True,
            })
            quant.action_apply_inventory()
            move = env["stock.move"].search(
                [("product_id", "=", product.id), ("state", "=", "done")],
                order="id desc", limit=1,
            )
            if move:
                move.write({"reference": "%s - %s" % (INV_MARK, reason)})
            done += 1
        return done

    done = attempt("تسويات الجرد", make_adjustments, 0)
    log("   %s تسوية" % done)


# --------------------------------------------------------------------------
# 17) a deliberate mix of paid / partially paid / open documents
# --------------------------------------------------------------------------
def fill_payment_mix(company, invoices, bills, bank_journal):
    if not bank_journal or not invoices:
        log("17) مفيش فواتير أو بنك - اتخطى خلط حالات السداد")
        return
    log("17) خلط حالات السداد (مدفوع / مدفوع جزئي / مفتوح)...")

    def pay(document, ratio):
        amount = round(document.amount_residual * ratio, 2)
        if amount <= 0:
            return False
        wizard = env["account.payment.register"].with_context(
            active_model="account.move", active_ids=document.ids
        ).create({
            "payment_date": min(
                TODAY, (document.invoice_date or TODAY) + timedelta(days=6)
            ),
            "amount": amount,
            "journal_id": bank_journal.id,
        })
        wizard.action_create_payments()
        return True

    def fill_mix(documents, paid_target, partial_target, label):
        paid = documents.filtered(lambda m: m.amount_residual <= 0.01)
        partial = documents.filtered(
            lambda m: m.amount_residual > 0.01 and m.payment_state == "partial"
        )
        open_ones = documents.filtered(lambda m: m.payment_state == "not_paid")
        made = 0
        for document in open_ones:
            if len(paid) >= paid_target:
                break
            if attempt("%s - سداد كامل" % label, lambda d=document: pay(d, 1.0)):
                made += 1
        remaining = documents.filtered(
            lambda m: m.amount_residual > 0.01 and m.payment_state == "not_paid"
        )
        for document in remaining:
            if len(partial) >= partial_target:
                break
            if attempt("%s - سداد جزئي" % label, lambda d=document: pay(d, 0.45)):
                made += 1
        return made

    attempt("سداد فواتير العملاء", lambda: fill_mix(invoices, 6, 5, "عميل"))
    if bills:
        attempt("سداد فواتير الموردين", lambda: fill_mix(bills, 3, 2, "مورد"))

    states = {}
    for invoice in invoices:
        key = "مدفوع" if invoice.amount_residual <= 0.01 else (
            "مدفوع جزئي" if invoice.payment_state == "partial" else "مفتوح"
        )
        states[key] = states.get(key, 0) + 1
    log("   فواتير العملاء: %s" % " / ".join("%s=%d" % item for item in sorted(states.items())))


# --------------------------------------------------------------------------
# 18) real stock documents: receipts and deliveries, dated over the weeks
# --------------------------------------------------------------------------
def fill_stock_documents(company, vendors, customers, sale_taxes, purchase_taxes):
    if "stock.picking" not in env or "stock.warehouse" not in env:
        log("18) مفيش مخازن - اتخطت حركات المخزن")
        return
    if env["stock.picking"].search_count([("origin", "=", STK_MARK)]):
        log("18) حركات المخزن موجودة قبل كده - اتخطت")
        return
    log("18) إذون استلام وتسليم...")
    warehouses = env["stock.warehouse"].search([("company_id", "=", company.id)], order="id")
    if not warehouses:
        return
    main = warehouses[0]

    def picking_type(warehouse, code):
        return env["stock.picking.type"].search(
            [("code", "=", code), ("warehouse_id", "=", warehouse.id)], limit=1
        )

    def create_picking(warehouse, code, partner, lines, day, partial=False):
        ptype = picking_type(warehouse, code)
        if not ptype:
            return False
        if code == "incoming":
            location_id = env.ref("stock.stock_location_suppliers").id
            location_dest_id = warehouse.lot_stock_id.id
        else:
            location_id = warehouse.lot_stock_id.id
            location_dest_id = env.ref("stock.stock_location_customers").id
        picking = env["stock.picking"].create({
            "picking_type_id": ptype.id,
            "partner_id": partner.id if partner else False,
            "location_id": location_id,
            "location_dest_id": location_dest_id,
            "scheduled_date": when(day, 9),
            "origin": STK_MARK,
            "move_ids": [
                (0, 0, {
                    "product_id": product.id,
                    "product_uom_qty": qty,
                    "product_uom": product.uom_id.id,
                    "location_id": location_id,
                    "location_dest_id": location_dest_id,
                })
                for product, qty in lines
            ],
        })
        picking.action_confirm()
        picking.action_assign()
        for move in picking.move_ids:
            wanted = move.product_uom_qty
            if partial and move == picking.move_ids[0]:
                wanted = round(wanted * 0.6, 2)
            move.quantity = wanted
            move.picked = True
            if move.product_id.tracking != "none":
                lot = env["stock.lot"].create({
                    "name": "%s-%s" % (
                        "LOT" if code == "incoming" else "DLV",
                        "%s-%s" % (picking.name.replace("/", "-"), move.id),
                    ),
                    "product_id": move.product_id.id,
                    "company_id": company.id,
                })
                if move.move_line_ids:
                    move.move_line_ids.write({"lot_id": lot.id, "quantity": wanted})
                else:
                    move.move_line_ids = [(0, 0, {
                        "lot_id": lot.id,
                        "quantity": wanted,
                        "location_id": move.location_id.id,
                        "location_dest_id": move.location_dest_id.id,
                    })]
        result = picking.with_context(
            skip_backorder=True, cancel_backorder=partial, skip_sms=True
        ).button_validate()
        if picking.state != "done":
            # a confirmation wizard came back instead of a direct validation
            if isinstance(result, dict) and result.get("res_model") in env:
                model = result["res_model"]
                try:
                    wizard = env[model].with_context(
                        (result.get("context") or {})
                    ).create({"pick_ids": [(6, 0, picking.ids)]})
                    for method in ("process_cancel_backorder", "process"):
                        if hasattr(wizard, method):
                            getattr(wizard, method)()
                            break
                except Exception as error:
                    log("   ! معالج %s فشل: %s" % (model, error))
        if picking.state != "done":
            picking._action_done()
        attempt("تاريخ المستند", lambda: picking.write({"date_done": when(day, 11)}))
        return picking

    def find_product(code):
        return env["product.product"].search([("default_code", "=", code)], limit=1)

    raw_tom = find_product("MRP-RAW-TOM")
    semi = find_product("MRP-SEMI-MIX")
    bags = find_product("MRP-RAW-BAG")
    fin_tom = find_product("MRP-FIN-TOM")
    fin_mix = find_product("MRP-FIN-MIX")
    kpi_product = env["product.product"].search(
        [("default_code", "=like", "KPD-%")], limit=1
    )

    def make_documents():
        made = 0
        receipts = [
            (main, ago(26), [(raw_tom, 60.0), (bags, 2000.0)]),
            (warehouses[1] if len(warehouses) > 1 else main, ago(18), [(semi, 20.0)]),
            (main, ago(9), [(raw_tom, 40.0)]),
        ]
        for warehouse, day, lines in receipts:
            lines = [(product, qty) for product, qty in lines if product]
            if not lines:
                continue
            if create_picking(warehouse, "incoming", pick(vendors), lines, day):
                made += 1
        deliveries = [
            (main, ago(12), [(fin_tom, 30.0)], False),
            (warehouses[1] if len(warehouses) > 1 else main, ago(6), [(fin_mix, 4.0)], True),
            (warehouses[-1], ago(3), [(kpi_product, 8.0)] if kpi_product else [], False),
        ]
        for warehouse, day, lines, partial in deliveries:
            lines = [(product, qty) for product, qty in lines if product]
            if not lines:
                continue
            if create_picking(warehouse, "outgoing", pick(customers), lines, day, partial):
                made += 1
        return made

    made = attempt("حركات المخزن", make_documents, 0)
    done = env["stock.picking"].search_count([
        ("origin", "=", STK_MARK), ("state", "=", "done"),
    ])
    log("   %s مستند (%s مرحل)" % (made, done))


# --------------------------------------------------------------------------
# 19) summary + sanity checks
# --------------------------------------------------------------------------
def print_summary(company):
    log("")
    log("=" * 60)
    log("ملخص اللي اتعمل:")

    if "mrp.production" in env:
        boms = env["mrp.bom"].search([("code", "=like", MRP_MARK + "%")])
        mos = env["mrp.production"].search([("origin", "=", MRP_MARK)])
        components = env["product.product"].search_count(
            [("default_code", "=like", "MRP-RAW-%")]
        )
        log("   التصنيع: %d خامة، %d BoM، %d أمر تصنيع" % (components, len(boms), len(mos)))
        for state in ("draft", "confirmed", "progress", "to_close", "done"):
            count = len(mos.filtered(lambda m: m.state == state))
            if count:
                log("      %s = %d" % (state, count))

        # BoM cost vs product cost
        fin_tom = env["product.product"].search([("default_code", "=", "MRP-FIN-TOM")], limit=1)
        bom = boms.filtered(lambda b: b.code == "MRPDEMO-BOM-TOM")[:1]
        if fin_tom and bom:
            bom_cost = sum(
                line.product_qty * line.product_id.standard_price
                for line in bom.bom_line_ids
            )
            log("   تكلفة مكونات BoM عبوة الطماطم = %.2f %s | التكلفة المسجلة للمنتج = %.2f" % (
                bom_cost, company.currency_id.name, fin_tom.standard_price
            ))

        # stock reconciliation: opening + receipts - deliveries = on hand
        if "stock.quant" in env:
            codes = sorted(OPENING_STOCK) or [
                "MRP-RAW-TOM", "MRP-RAW-CUC", "MRP-RAW-BAG", "MRP-RAW-BOX",
                "MRP-RAW-LBL", "MRP-SEMI-MIX", "MRP-FIN-TOM", "MRP-FIN-MIX",
            ]
            for code in codes:
                product = env["product.product"].search([("default_code", "=", code)], limit=1)
                if not product:
                    continue
                moves = env["stock.move"].search([
                    ("product_id", "=", product.id), ("state", "=", "done"),
                ])
                incoming = sum(
                    m.quantity for m in moves if m.location_dest_id.usage == "internal"
                )
                outgoing = sum(
                    m.quantity for m in moves
                    if m.location_id.usage == "internal" and m.location_dest_id.usage != "internal"
                )
                on_hand = sum(env["stock.quant"].search([
                    ("product_id", "=", product.id),
                    ("location_id.usage", "=", "internal"),
                ]).mapped("quantity"))
                opening = OPENING_STOCK.get(code, on_hand - incoming + outgoing)
                expected = opening + incoming - outgoing
                log("   مخزون %s: موجود %.2f | متوقع %.2f (افتتاحي %.2f + داخل %.2f - خارج %.2f)" % (
                    code, on_hand, expected, opening, incoming, outgoing
                ))

    if "hr.employee" in env:
        employees = env["hr.employee"].search_count(
            [("identification_id", "=like", HR_MARK + "-%")]
        )
        leaves = env["hr.leave"].search_count([]) if "hr.leave" in env else 0
        attendance = env["hr.attendance"].search_count([]) if "hr.attendance" in env else 0
        log("   HR: %d موظف، %d إجازة، %d سجل حضور" % (employees, leaves, attendance))

    if "account.move" in env:
        entries = env["account.move"].search_count([("ref", "=", ACC_MARK)])
        invoices = env["account.move"].search([("move_type", "=", "out_invoice"), ("state", "=", "posted")])
        bills = env["account.move"].search([("move_type", "=", "in_invoice"), ("state", "=", "posted")])
        log("   المحاسبة: %d قيد تسوية، %d فاتورة عميل، %d فاتورة مورد" % (
            entries, len(invoices), len(bills)
        ))
        # trial balance: debits must equal credits
        total_debit = total_credit = 0.0
        for line in env["account.move.line"].search([("parent_state", "=", "posted")]):
            total_debit += line.debit
            total_credit += line.credit
        log("   ميزان المراجعة: مدين %.2f | دائن %.2f | الفرق %.2f" % (
            total_debit, total_credit, round(total_debit - total_credit, 2)
        ))
        if "sale.order" in env:
            sales = sum(env["sale.order"].search([("state", "=", "sale")]).mapped("amount_untaxed"))
            invoiced = sum(invoices.mapped("amount_untaxed"))
            from_orders = env["account.move"].search_count([
                ("move_type", "=", "out_invoice"),
                ("state", "=", "posted"),
                ("invoice_origin", "!=", False),
            ])
            log("   أوامر بيع مؤكدة %.2f | فواتير مرحلة %.2f (منها %d فاتورة متولدة من أمر بيع)" % (
                sales, invoiced, from_orders
            ))

    if "stock.picking" in env:
        pickings = env["stock.picking"].search([("origin", "=", STK_MARK)])
        log("   مستندات المخزن: %d (%d مرحل) في %d مخزن" % (
            len(pickings),
            len(pickings.filtered(lambda p: p.state == "done")),
            env["stock.warehouse"].search_count([("company_id", "=", company.id)]),
        ))
    log("=" * 60)


fill()
