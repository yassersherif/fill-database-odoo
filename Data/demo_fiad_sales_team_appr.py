# -*- coding: utf-8 -*-
"""Demo data for the module fi_sales_team_appr (Fiad Sales Team Approval) - Odoo 19.

How to run it (same way as the other fill scripts):

    odoo-bin shell -d <database> -c odoo.conf < demo_fiad_sales_team_appr.py

What it builds - only what the three flows need:

  * one sales team, "Fiad Sales Team", with its sales journal, its analytic
    distribution and the approver on the price, cost and credit limit fields;
  * the salesman Karim Adel, who has no approval right at all;
  * the approver Mona Hassan;
  * one product with a clear list price and a clear cost;
  * one customer, "Nile Retail Trading", restricted to the team and carrying a
    credit limit;
  * two draft quotations: one sold under the list price, one over the credit
    limit. The third flow (restricted customer) is shown on the payment of the
    invoice of the first quotation, so it needs no order of its own.

Every record is looked up before it is created, so the script can be run more
than once: the second run updates the settings and never duplicates anything.
Nothing is confirmed and nothing is deleted: both quotations stay draft.
"""

from odoo import fields

DEMO_PASSWORD = 'demo1234'
TEAM_NAME = 'Fiad Sales Team'
CUSTOMER_NAME = 'Nile Retail Trading'
PRODUCT_NAME = 'Executive Desk 140 cm'
LIST_PRICE = 1000.0
COST_PRICE = 700.0
CREDIT_LIMIT = 50000.0

def log(msg):
    print(msg)

def get_or_create(model, domain, vals):
    """Look the record up first, so a second run updates instead of duplicating."""
    record = env[model].search(domain, limit=1)
    if record:
        record.write(vals)
        return record, False
    return env[model].create(vals), True

# ----------------------------------------------------------------------
# 0. Guards
# ----------------------------------------------------------------------
module = env['ir.module.module'].search([('name', '=', 'fi_sales_team_appr')], limit=1)
if not module or module.state != 'installed':
    raise SystemExit(
        "The module fi_sales_team_appr is not installed on this database. "
        "Install it first (Apps > Update Apps List, then install "
        "Fiad Sales Team Approval) and run this script again."
    )

company = env.company
log("Company: %s (%s)" % (company.name, company.currency_id.name))

# ----------------------------------------------------------------------
# 1. Sales journal and analytic distribution
# ----------------------------------------------------------------------
journal = env['account.journal'].search(
    [('type', '=', 'sale'), ('company_id', '=', company.id)], limit=1)
if not journal:
    journal = env['account.journal'].create({
        'name': 'Sales', 'code': 'DEMOSAL', 'type': 'sale',
        'company_id': company.id,
    })

plan, _new = get_or_create('account.analytic.plan', [('name', '=', 'Fiad')],
                           {'name': 'Fiad'})
analytic, _new = get_or_create(
    'account.analytic.account',
    [('code', '=', 'FIAD-MKT'), ('plan_id', '=', plan.id)],
    {'name': 'Fiad Marketing', 'code': 'FIAD-MKT', 'plan_id': plan.id,
     'company_id': company.id},
)
log("Journal: %s / analytic distribution: %s" % (journal.name, analytic.display_name))

# ----------------------------------------------------------------------
# 2. Two users: the salesman, and the approver
# ----------------------------------------------------------------------
def ensure_user(login, name, group_xmlids):
    user = env['res.users'].with_context(active_test=False).search(
        [('login', '=', login)], limit=1)
    vals = {'name': name, 'login': login, 'company_id': company.id,
            'company_ids': [(6, 0, [company.id])]}
    if user:
        user.write(vals)
    else:
        vals['password'] = DEMO_PASSWORD
        user = env['res.users'].create(vals)
    user.group_ids = [(4, env.ref(xmlid).id) for xmlid in group_xmlids]
    return user

karim = ensure_user('karim.adel@fiad.demo', 'Karim Adel',
                    ['base.group_user', 'sales_team.group_sale_salesman',
                     'account.group_account_invoice'])
mona = ensure_user('mona.hassan@fiad.demo', 'Mona Hassan',
                   ['base.group_user', 'sales_team.group_sale_manager',
                    'account.group_account_invoice'])
log("Salesman: %s <%s> / approver: %s <%s>"
    % (karim.name, karim.login, mona.name, mona.login))

# ----------------------------------------------------------------------
# 3. The sales team and its approvals
# ----------------------------------------------------------------------
team_vals = {
    'name': TEAM_NAME,
    'company_id': company.id,
    'user_id': mona.id,
    'member_ids': [(6, 0, [karim.id, mona.id])],
    'journal_id': journal.id,
    'analytic_account_ids': [(6, 0, [analytic.id])],
    # only Karim sells to the restricted customers, only Mona collects from them
    'restrict_sales_user_ids': [(6, 0, [karim.id, mona.id])],
    'restrict_collect_user_ids': [(6, 0, [mona.id])],
    # Mona is the only approver
    'price_approval_user_ids': [(6, 0, [mona.id])],
    'cost_approval_user_ids': [(6, 0, [mona.id])],
    'credit_limit_approval_user_ids': [(6, 0, [mona.id])],
}
team = env['crm.team'].with_context(active_test=False).search(
    [('name', '=', TEAM_NAME)], limit=1)
if team:
    team.write(team_vals)
else:
    team = env['crm.team'].create(team_vals)
log("Sales team: %s" % team.name)

# ----------------------------------------------------------------------
# 4. Product
# ----------------------------------------------------------------------
product = env['product.template'].search([('name', '=', PRODUCT_NAME)], limit=1)
product_vals = {
    'name': PRODUCT_NAME,
    'type': 'consu',
    'list_price': LIST_PRICE,
    'standard_price': COST_PRICE,
    'sale_ok': True,
    'purchase_ok': False,
    'taxes_id': [(5, 0, 0)],
}
if product:
    product.write(product_vals)
else:
    product = env['product.template'].create(product_vals)
product = product.product_variant_id
log("Product: %s - list price %.2f, cost %.2f"
    % (product.display_name, product.lst_price, product.standard_price))

# ----------------------------------------------------------------------
# 5. One customer: restricted to the team, with a credit limit
# ----------------------------------------------------------------------
customer = env['res.partner'].search([('name', '=', CUSTOMER_NAME)], limit=1)
customer_vals = {
    'name': CUSTOMER_NAME,
    'customer_rank': 1,
    'company_id': False,
    'restricted_team_id': team.id,
}
if customer:
    customer.write(customer_vals)
else:
    customer = env['res.partner'].create(customer_vals)
customer.with_company(company).credit_limit = CREDIT_LIMIT
log("Customer: %s (restricted to %s, credit limit %.2f)"
    % (customer.name, team.name, CREDIT_LIMIT))

# ----------------------------------------------------------------------
# 6. Two draft quotations, one per approval gate
# ----------------------------------------------------------------------
pricelist = customer.property_product_pricelist or env['product.pricelist'].search(
    [('currency_id', '=', company.currency_id.id)], limit=1)

DEMO_ORDERS = [
    ('DEMO-PRICE', 10, 850.0,
     'under the list price of %.0f' % LIST_PRICE),
    ('DEMO-CREDIT', 60, LIST_PRICE,
     'over the credit limit of %.0f' % CREDIT_LIMIT),
]

orders = env['sale.order']
for reference, qty, price, label in DEMO_ORDERS:
    order = env['sale.order'].search([('client_order_ref', '=', reference)], limit=1)
    if order:
        log("Quotation %s already there: %s (%s)" % (reference, order.name, order.state))
        orders |= order
        continue
    order = env['sale.order'].create({
        'partner_id': customer.id,
        'team_id': team.id,
        'user_id': karim.id,
        'client_order_ref': reference,
        'pricelist_id': pricelist.id if pricelist else False,
        'order_line': [(0, 0, {
            'product_id': product.id,
            'product_uom_qty': qty,
            'price_unit': price,
            'tax_ids': [(6, 0, [])],
        })],
    })
    orders |= order
    log("Quotation %s: %s - %.2f - %s" % (reference, order.name, order.amount_total, label))

env.cr.commit()

# ----------------------------------------------------------------------
# 7. Summary
# ----------------------------------------------------------------------
log("")
log("=" * 70)
log("Demo data ready.")
log("")
log("  Team     : %s" % team.name)
log("  Salesman : %s  (%s / %s)" % (karim.name, karim.login, DEMO_PASSWORD))
log("  Approver : %s  (%s / %s)" % (mona.name, mona.login, DEMO_PASSWORD))
log("  Customer : %s" % customer.name)
log("  Product  : %s - list %.2f / cost %.2f"
    % (product.display_name, LIST_PRICE, COST_PRICE))
log("")
for order in orders.sorted('id'):
    log("  %-12s %-8s %-20s %10.2f  %s"
        % (order.client_order_ref, order.name, order.partner_id.name,
           order.amount_total, order.state))
log("")
log("Both quotations are draft: confirm them as %s to see the gates." % karim.name)
log("=" * 70)
