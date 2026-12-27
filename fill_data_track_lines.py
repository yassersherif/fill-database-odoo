# -*- coding: utf-8 -*-
"""
fill_data_track_lines.py
========================
English demo data for the Sales Person Sales & Collections module (Odoo 18).

Assumes fiad_track_line is installed. It creates:

  - sales teams (crm.team) and track lines (sales.track.line) with every required
    field (journal, analytic distribution, team, sub track lines, users and
    approval users) plus aged approval rows (30 / 60 / 90 days with different users).
  - sub.track.line records and sales areas (fiad.sales.area).
  - customers spread over the track lines, plus customers with no track line.
  - products with tags, so the Total Track Line Tags report shows real columns.
  - confirmed sale orders, posted customer invoices over the last 120 days, and
    payments (full and partial), so First Balance / Collections / Last Balance
    differ from one customer to the next.

How to run it (from the server folder):

    odoo-bin shell -c odoo.conf -d <db> < fill_data_track_lines.py

The script is idempotent: running it more than once does not duplicate anything.
"""

from datetime import date, timedelta

from odoo import fields

TODAY = date.today()
PREFIX = 'TLDATA'


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def log(message):
    print(message)


def get_or_create(model, domain, values):
    record = env[model].search(domain, limit=1)
    if record:
        return record, False
    return env[model].create(values), True


def company_account(account_type):
    # env.company is used directly because this runs before `company` is defined below
    return env['account.account'].search(
        [('account_type', '=', account_type), ('company_ids', 'in', env.company.id)], limit=1)


DEFAULT_RECEIVABLE = company_account('asset_receivable')
DEFAULT_PAYABLE = company_account('liability_payable')


def prepare_partner(partner, customer=True, supplier=False):
    """Prepare a partner before any invoice or credit note (or vendor bill):

    - customer_rank > 0 (and supplier_rank for vendors).
    - is_customer = True when the module has that field (as fiad_contact_validation does).
    - property_account_receivable_id set to the receivable account the invoice will
      land on; when it is empty it is set to the company default receivable.
      The same applies to vendors with property_account_payable_id.

    Works on the partner and on its commercial_partner_id, and never touches a
    value that is already set.
    """
    for record in (partner | partner.commercial_partner_id):
        values = {}
        if customer:
            if record.customer_rank < 1:
                values['customer_rank'] = 1
            if 'is_customer' in record._fields and not record.is_customer:
                values['is_customer'] = True
            if ('property_account_receivable_id' in record._fields
                    and not record.property_account_receivable_id and DEFAULT_RECEIVABLE):
                values['property_account_receivable_id'] = DEFAULT_RECEIVABLE.id
        if supplier:
            if record.supplier_rank < 1:
                values['supplier_rank'] = 1
            if 'is_vendor' in record._fields and not record.is_vendor:
                values['is_vendor'] = True
            if ('property_account_payable_id' in record._fields
                    and not record.property_account_payable_id and DEFAULT_PAYABLE):
                values['property_account_payable_id'] = DEFAULT_PAYABLE.id
        if values:
            record.write(values)
    return partner


def ensure_module():
    module = env['ir.module.module'].search([('name', '=', 'fiad_track_line')], limit=1)
    if not module or module.state != 'installed':
        raise Exception(
            'The fiad_track_line module is not installed on this database. Install it first, then run the script.'
        )


ensure_module()
company = env.company
log('== Preparing track line demo data on database: %s ==' % env.cr.dbname)

# ---------------------------------------------------------------------------
# 1) users
# ---------------------------------------------------------------------------
sales_group = env.ref('sales_team.group_sale_salesman')
account_group = env.ref('account.group_account_invoice')

USERS = [
    ('tl.ahmed', 'Ahmed Mostafa'),
    ('tl.mona', 'Mona Abdel Rahman'),
    ('tl.khaled', 'Khaled El Sherif'),
    ('tl.hoda', 'Hoda El Sayed'),
    ('tl.tarek', 'Tarek Fathy'),
    ('tl.sara', 'Sara Mansour'),
]
users = {}
for login, name in USERS:
    user, _created = get_or_create(
        'res.users', [('login', '=', login)],
        {'name': name, 'login': login,
         'groups_id': [(6, 0, [sales_group.id, account_group.id, env.ref('base.group_user').id])]},
    )
    users[login] = user

u_ahmed, u_mona, u_khaled = users['tl.ahmed'], users['tl.mona'], users['tl.khaled']
u_hoda, u_tarek, u_sara = users['tl.hoda'], users['tl.tarek'], users['tl.sara']

# ---------------------------------------------------------------------------
# 2) teams
# ---------------------------------------------------------------------------
TEAMS = [
    'Delta Team',
    'Cairo Team',
    'Alexandria Team',
    'Upper Egypt Team',
]
teams = {}
for name in TEAMS:
    team, _created = get_or_create('crm.team', [('name', '=', name)], {'name': name})
    teams[name] = team

# ---------------------------------------------------------------------------
# 3) sub track lines and sales areas
# ---------------------------------------------------------------------------
SUBS = ['Wholesale', 'Retail', 'Projects & Contracting']
subs = {}
for name in SUBS:
    sub, _created = get_or_create('sub.track.line', [('sub_track_line_name', '=', name)],
                                  {'sub_track_line_name': name})
    subs[name] = sub

egypt = env.ref('base.eg', raise_if_not_found=False) or env['res.country'].search([], limit=1)
# fiad.sales.area requires country + state, so every area is tied to an Egyptian governorate
AREAS = [
    ('Delta', 'GH'),             # Gharbia
    ('Greater Cairo', 'C'),      # Cairo
    ('Alexandria', 'ALX'),       # Alexandria
    ('Upper Egypt', 'AST'),      # Assiut
]
default_state = env['res.country.state'].search([('country_id', '=', egypt.id)], limit=1)
areas = {}
for name, state_code in AREAS:
    state = env['res.country.state'].search(
        [('country_id', '=', egypt.id), ('code', '=', state_code)], limit=1) or default_state
    area, _created = get_or_create(
        'fiad.sales.area', [('area_name', '=', name)],
        {'area_name': name, 'country_id': egypt.id, 'state': state.id},
    )
    areas[name] = area

# ---------------------------------------------------------------------------
# 4) analytic account, journals and warehouse
# ---------------------------------------------------------------------------
plan = env['account.analytic.plan'].search([], limit=1) or env['account.analytic.plan'].create({'name': 'Analytic'})
analytic = env['account.analytic.account'].search([], limit=1) or env['account.analytic.account'].create(
    {'name': 'Sales Department', 'plan_id': plan.id})
analytic_distribution = {str(analytic.id): 100}

warehouse = env['stock.warehouse'].search([('company_id', '=', company.id)], limit=1)

bank_journal = env['account.journal'].search([('type', '=', 'bank'), ('company_id', '=', company.id)], limit=1)
if not bank_journal:
    bank_journal = env['account.journal'].create(
        {'name': 'National Bank of Egypt', 'code': 'BNK1', 'type': 'bank', 'company_id': company.id})

# ---------------------------------------------------------------------------
# 5) track lines
# ---------------------------------------------------------------------------
TRACK_LINES = [
    # (name, team, journal code, users, approval users)
    ('Delta Track - Wholesale', 'Delta Team', 'TLD1', [u_ahmed, u_hoda], [u_khaled, u_tarek]),
    ('Delta Track - Retail', 'Delta Team', 'TLD2', [u_hoda, u_ahmed], [u_khaled, u_sara]),
    ('Cairo Track - Wholesale', 'Cairo Team', 'TLC1', [u_mona, u_sara], [u_tarek, u_khaled]),
    ('Cairo Track - Projects', 'Cairo Team', 'TLC2', [u_sara, u_mona], [u_tarek, u_ahmed]),
    ('Alexandria Track - Wholesale', 'Alexandria Team', 'TLA1', [u_khaled, u_tarek], [u_ahmed, u_mona]),
    ('Upper Egypt Track - Retail', 'Upper Egypt Team', 'TLS1', [u_tarek, u_khaled], [u_mona, u_hoda]),
]

track_lines = {}
for name, team_name, code, tl_users, approval_users in TRACK_LINES:
    journal, _created = get_or_create(
        'account.journal', [('code', '=', code)],
        {'name': 'Sales %s' % name, 'code': code, 'type': 'sale', 'company_id': company.id})
    track_line = env['sales.track.line'].search([('track_line_name', '=', name)], limit=1)
    if not track_line:
        track_line = env['sales.track.line'].create({
            'track_line_name': name,
            'team_id': teams[team_name].id,
            'track_line_journal_id': journal.id,
            'warehouse_id': warehouse.id if warehouse else False,
            'analytic_distribution': analytic_distribution,
            'sub_track_ids': [(6, 0, [subs['Wholesale'].id, subs['Retail'].id])],
            'user_ids': [(6, 0, [u.id for u in tl_users])],
            'price_approval_user_ids': [(6, 0, [u.id for u in approval_users])],
            'cost_approval_user_ids': [(6, 0, [u.id for u in approval_users])],
            'credit_limit_approval_user_ids': [(6, 0, [u.id for u in approval_users])],
            # sales.track.line.create() refuses an empty track_line_aged_ids
            'track_line_aged_ids': [
                (0, 0, {'no_of_days': 30, 'user_ids': [(6, 0, [approval_users[0].id])]}),
                (0, 0, {'no_of_days': 60, 'user_ids': [(6, 0, [approval_users[-1].id])]}),
                (0, 0, {'no_of_days': 90, 'user_ids': [(6, 0, [u.id for u in tl_users])]}),
            ],
        })
    track_lines[name] = track_line

# ---------------------------------------------------------------------------
# 6) products and tags
# ---------------------------------------------------------------------------
TAGS = ['Paints', 'Sanitary Ware', 'Electrical', 'Hand Tools']
tags = {}
for name in TAGS:
    tag, _created = get_or_create('product.tag', [('name', '=', name)], {'name': name})
    tags[name] = tag

PRODUCTS = [
    ('White Plastic Paint 9 L', 1250.0, ['Paints']),
    ('Wall Putty 15 Kg', 480.0, ['Paints']),
    ('Gloss Wood Varnish', 760.0, ['Paints']),
    ('Brass Basin Mixer', 2350.0, ['Sanitary Ware']),
    ('Complete Flush Valve', 640.0, ['Sanitary Ware']),
    ('Kitchen Mixer Set', 1875.0, ['Sanitary Ware']),
    ('Electric Cable 2 mm', 890.0, ['Electrical']),
    ('Three Way Switch', 175.0, ['Electrical']),
    ('12 Way Distribution Board', 3200.0, ['Electrical']),
    ('Screwdriver Set', 420.0, ['Hand Tools']),
    ('Hammer 500 g', 210.0, ['Hand Tools']),
]
products = []
for name, price, tag_names in PRODUCTS:
    product, _created = get_or_create(
        'product.product', [('name', '=', name)],
        {'name': name, 'type': 'consu', 'list_price': price,
         'standard_price': round(price * 0.68, 2), 'sale_ok': True, 'purchase_ok': True},
    )
    product.product_tmpl_id.write({
        'product_tag_ids': [(6, 0, [tags[t].id for t in tag_names])],
        # so an invoice can be created from the sale order directly (policy: ordered quantities)
        'invoice_policy': 'order',
    })
    products.append(product)

# ---------------------------------------------------------------------------
# 7) customers
# ---------------------------------------------------------------------------
CUSTOMERS = [
    # (name, track line, city, area)
    ('Al Amal Trading Est.', 'Delta Track - Wholesale', 'Tanta', 'Delta'),
    ('Delta Contracting Co.', 'Delta Track - Wholesale', 'El Mahalla El Kubra', 'Delta'),
    ('Al Nour Tools Store', 'Delta Track - Wholesale', 'Mansoura', 'Delta'),
    ('Al Safa Paints Showroom', 'Delta Track - Wholesale', 'Damietta', 'Delta'),
    ('Tanta Modern Co.', 'Delta Track - Wholesale', 'Tanta', 'Delta'),
    ('Al Rehab Trading Est.', 'Delta Track - Retail', 'Kafr El Zayat', 'Delta'),
    ('Al Hoda Store', 'Delta Track - Retail', 'Zefta', 'Delta'),
    ('Cairo Supplies Co.', 'Cairo Track - Wholesale', 'Cairo', 'Greater Cairo'),
    ('Al Madina Store', 'Cairo Track - Wholesale', 'Giza', 'Greater Cairo'),
    ('Al Fath Est.', 'Cairo Track - Wholesale', 'Shubra El Kheima', 'Greater Cairo'),
    ('Al Nasr Trading Co.', 'Cairo Track - Wholesale', 'Maadi', 'Greater Cairo'),
    ('Giza Tools Showroom', 'Cairo Track - Wholesale', 'Giza', 'Greater Cairo'),
    ('Nile Projects Co.', 'Cairo Track - Projects', 'New Cairo', 'Greater Cairo'),
    ('Andalusia Construction Co.', 'Cairo Track - Projects', '6th of October City', 'Greater Cairo'),
    ('Alexandria General Co.', 'Alexandria Track - Wholesale', 'Alexandria', 'Alexandria'),
    ('Mediterranean Est.', 'Alexandria Track - Wholesale', 'Alexandria', 'Alexandria'),
    ('Smouha Stores', 'Alexandria Track - Wholesale', 'Alexandria', 'Alexandria'),
    ('Al Agamy Trading Co.', 'Alexandria Track - Wholesale', 'Al Agamy', 'Alexandria'),
    ('Damanhour Showroom', 'Alexandria Track - Wholesale', 'Damanhour', 'Alexandria'),
    ('Assiut Supplies Co.', 'Upper Egypt Track - Retail', 'Assiut', 'Upper Egypt'),
    ('Minya Stores', 'Upper Egypt Track - Retail', 'Minya', 'Upper Egypt'),
    ('Sohag Trading Est.', 'Upper Egypt Track - Retail', 'Sohag', 'Upper Egypt'),
    ('Qena Modern Co.', 'Upper Egypt Track - Retail', 'Qena', 'Upper Egypt'),
    # customers with no track line (they must show in the report with an empty track line)
    ('Cash Customer - No Track Line', False, 'Tanta', 'Delta'),
    ('Al Shorouk Est.', False, 'Cairo', 'Greater Cairo'),
    ('Al Wadi Co.', False, 'Fayoum', 'Upper Egypt'),
]

customers = []
for name, track_line_name, city, area_name in CUSTOMERS:
    partner, _created = get_or_create(
        'res.partner', [('name', '=', name)],
        {'name': name, 'company_type': 'company', 'customer_rank': 1,
         'street': 'El Gomhoreya Street', 'city': city,
         'country_id': egypt.id if egypt else False,
         'track_line_id': track_lines[track_line_name].id if track_line_name else False},
    )
    if track_line_name and not partner.track_line_id:
        partner.track_line_id = track_lines[track_line_name].id
    prepare_partner(partner)
    customers.append(partner)

# make sure every customer (new and existing) has its rank before any accounting entry
for partner in customers:
    prepare_partner(partner)
env.cr.commit()

# ---------------------------------------------------------------------------
# 8) confirmed sale orders
# ---------------------------------------------------------------------------
SaleOrder = env['sale.order']
orders = []
for index, partner in enumerate(customers):
    reference = '%s-SO-%02d' % (PREFIX, index + 1)
    order = SaleOrder.search([('client_order_ref', '=', reference)], limit=1)
    if order:
        orders.append(order)
        continue
    track_line = partner.track_line_id
    salesperson = (track_line.user_ids[:1] if track_line and track_line.user_ids else u_mona)
    product = products[index % len(products)]
    order = SaleOrder.create({
        'partner_id': partner.id,
        'client_order_ref': reference,
        'warehouse_id': warehouse.id if warehouse else False,
        'date_order': fields.Datetime.now() - timedelta(days=20 + index),
        'order_line': [
            (0, 0, {'product_id': product.id, 'product_uom_qty': 2 + (index % 4),
                    'price_unit': product.list_price,
                    'user_id': salesperson.id if salesperson else False}),
            (0, 0, {'product_id': products[(index + 3) % len(products)].id,
                    'product_uom_qty': 1 + (index % 3),
                    'price_unit': products[(index + 3) % len(products)].list_price,
                    'user_id': salesperson.id if salesperson else False}),
        ],
    })
    order.action_confirm()
    # the client module moves the order to waiting_approval until it is approved,
    # so put it back in sale state to be able to invoice it
    if order.state not in ('sale', 'done'):
        try:
            order.write({'state': 'sale'})
        except Exception:
            pass
    orders.append(order)

# ---------------------------------------------------------------------------
# 9) invoices and payments
#    every invoice or credit note goes through create_invoice / post_invoice,
#    and those set the customer rank before any accounting entry.
# ---------------------------------------------------------------------------
Move = env['account.move']
PaymentRegister = env['account.payment.register']


def post_invoice(move):
    """Post the invoice after making sure the customer rank is set (fiad_contact_validation)."""
    prepare_partner(move.partner_id)
    move.action_post()
    return move


def create_invoice(partner, invoice_date, lines, move_type='out_invoice', reference=None):
    """The only way this script creates a customer invoice or credit note."""
    prepare_partner(partner)
    move = Move.create({
        'move_type': move_type,
        'partner_id': partner.id,
        'invoice_date': invoice_date,
        'date': invoice_date,
        'ref': reference,
        'invoice_line_ids': lines,
    })
    return post_invoice(move)


def invoice_lines(product, quantity, price=None):
    return [(0, 0, {
        'product_id': product.id,
        'name': product.name,
        'quantity': quantity,
        'price_unit': price if price is not None else product.list_price,
    })]


# payment plan: full / partial / none
PAYMENT_PLAN = ['full', 'partial', 'none', 'full', 'partial']

invoices_created = 0
payments_created = 0
so_invoices_created = 0
refunds_created = 0

# (a) invoices created from the confirmed sale orders
for index, order in enumerate(orders[:6]):
    reference = '%s-SOINV-%02d' % (PREFIX, index + 1)
    if Move.search([('ref', '=', reference)], limit=1):
        continue
    if not any(line.qty_to_invoice > 0 for line in order.order_line if not line.display_type):
        continue
    invoice = order._create_invoices()
    invoice.write({
        'ref': reference,
        'invoice_date': TODAY - timedelta(days=10 + index),
        'date': TODAY - timedelta(days=10 + index),
    })
    post_invoice(invoice)
    so_invoices_created += 1

# (b) credit notes (returns) for the same customers
for index, partner in enumerate(customers[:4]):
    reference = '%s-CN-%02d' % (PREFIX, index + 1)
    if Move.search([('ref', '=', reference)], limit=1):
        continue
    create_invoice(
        partner,
        TODAY - timedelta(days=25 + index),
        invoice_lines(products[index % len(products)], 1),
        move_type='out_refund',
        reference=reference,
    )
    refunds_created += 1

# (c) sales invoices and payments
for index, partner in enumerate(customers):
    plan_key = PAYMENT_PLAN[index % len(PAYMENT_PLAN)]
    # an invoice before the period (it builds the First Balance) for every third customer
    plans = []
    if index % 3 == 0:
        plans.append((120 + (index % 10), 1 + (index % 3), None))
    # invoices inside the period (last 90 days)
    plans.append((70 + (index % 20), 2 + (index % 4), PAYMENT_PLAN[(index + 1) % len(PAYMENT_PLAN)]))
    plans.append((15 + (index % 15), 1 + (index % 5), plan_key))

    for position, (days_ago, quantity, payment_plan) in enumerate(plans):
        reference = '%s-INV-%02d-%d' % (PREFIX, index + 1, position)
        if Move.search([('ref', '=', reference)], limit=1):
            continue
        invoice_date = TODAY - timedelta(days=days_ago)
        product = products[(index + position) % len(products)]
        invoice = create_invoice(
            partner, invoice_date,
            invoice_lines(product, quantity),
            reference=reference,
        )
        invoices_created += 1

        if not payment_plan:
            continue
        if payment_plan == 'full':
            amount = invoice.amount_residual
        else:
            amount = round(invoice.amount_residual * 0.4, 2)
        if amount <= 0:
            continue
        payment_date = min(TODAY, invoice_date + timedelta(days=6 + (index % 8)))
        wizard = PaymentRegister.with_context(
            active_model='account.move', active_ids=invoice.ids,
        ).create({
            'payment_date': payment_date,
            'amount': amount,
            'journal_id': bank_journal.id,
        })
        wizard.action_create_payments()
        payments_created += 1

env.cr.commit()

# ---------------------------------------------------------------------------
# 10) English summary
# ---------------------------------------------------------------------------
track_line_count = env['sales.track.line'].search_count([])
customers_with_line = env['res.partner'].search_count([('track_line_id', '!=', False)])
customers_without_line = env['res.partner'].search_count(
    [('track_line_id', '=', False), ('customer_rank', '>', 0)])
invoice_count = Move.search_count([('ref', 'like', PREFIX + '-INV-%')])
order_count = SaleOrder.search_count([('client_order_ref', 'like', PREFIX + '-SO-%')])
payment_count = env['account.payment'].search_count([('partner_type', '=', 'customer')])

log('')
log('================ Data Summary ================')
log('Sales Teams                    : %s' % len(teams))
log('Track Lines                    : %s' % track_line_count)
log('Sub Track Lines                : %s' % len(subs))
log('Sales Areas                    : %s' % len(areas))
log('Users                          : %s' % len(users))
log('Customers                      : %s (%s without a track line)' % (
    customers_with_line + customers_without_line, customers_without_line))
log('Products                       : %s' % len(products))
log('Tags                           : %s' % len(tags))
log('Confirmed Sale Orders          : %s' % order_count)
log('Posted Customer Invoices       : %s' % invoice_count)
log('Invoices From Sale Orders      : %s' % Move.search_count([('ref', 'like', PREFIX + '-SOINV-%')]))
log('Credit Notes (Returns)         : %s' % Move.search_count([('ref', 'like', PREFIX + '-CN-%')]))
log('Registered Payments            : %s' % payment_count)
log('New In This Run                : %s invoices, %s sale-order invoices, %s credit notes, %s payments' % (
    invoices_created, so_invoices_created, refunds_created, payments_created))
log('=============================================')
log('')
log('Report is ready at: Sales > Reporting > Sales Person Sales & Collections')
log('Try the period: from %s to %s' % (TODAY - timedelta(days=90), TODAY))
