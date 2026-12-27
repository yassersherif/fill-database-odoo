# -*- coding: utf-8 -*-
"""
clean_mojibake.py
=================
تنظيف البيانات التجريبية اللي اتخزنت كعلامات استفهام (?) بدل الحروف العربية
(لأن السكربت القديم عدّى على PowerShell فالعربي اتكسر قبل ما يوصل Python).

بيحذف صفوف الاستفهام بس، وكل اللي متعلق بيها، وبيسيب أي بيانات سليمة زي ما هي.

الترتيب (مهم عشان الـ foreign keys):
    1) الدفعات (draft الأول وبعدين حذف)
    2) القيود/الفواتير (button_draft وبعدين حذف)
    3) أوامر البيع (إلغاء وبعدين حذف)
    4) العملاء
    5) خطوط البيع
    6) فرق البيع
    7) الـ sub track lines
    8) مناطق البيع
    9) المنتجات (variants وبعدين templates)

طريقة التشغيل (من فولدر السيرفر):

    odoo-bin shell -c odoo.conf -d <db> < clean_mojibake.py

كل خطوة لوحدها في savepoint، ولو خطوة فشلت بيتعمل rollback للـ savepoint بتاعها بس،
فالخطوات اللي بعدها بتكمل عادي، والخطوات اللي نجحت بتتحفظ (commit بعد كل خطوة).
السكربت مش بيعتمد على ORM search للبحث عن الاستفهام، بيستخدم SQL مباشر بيتعامل مع
الأعمدة المترجمة (jsonb) واللي مش مترجمة، فمفيش اعتماد على unaccent ولا على أي domain.
السكربت آمن للتكرار: لو شغّلته تاني مش هيلاقي حاجة يحذفها.
"""

MARK = '?'

log = print


def fetch_ids(query, params=None):
    env.cr.execute(query, params or ())
    return [row[0] for row in env.cr.fetchall()]


def fetch_one(query, params=None):
    env.cr.execute(query, params or ())
    row = env.cr.fetchone()
    return row[0] if row else 0


def text_expression(table, column):
    """يرجّع تعبير SQL نصي للأعمدة المترجمة (jsonb) وغير المترجمة."""
    data_type = fetch_one(
        "SELECT data_type FROM information_schema.columns"
        " WHERE table_name = %s AND column_name = %s",
        (table, column))
    if data_type == 'jsonb':
        return "COALESCE(%s->>'en_US', '') || COALESCE(%s->>'ar_001', '')" % (column, column)
    return "COALESCE(%s::text, '')" % column


def matching_ids(table, column, mark=MARK):
    expression = text_expression(table, column)
    return fetch_ids("SELECT id FROM %s WHERE %s LIKE %%s" % (table, expression),
                     ('%' + mark + '%',))


def count_matching(table, column, mark=MARK):
    expression = text_expression(table, column)
    return fetch_one("SELECT count(*) FROM %s WHERE %s LIKE %%s" % (table, expression),
                     ('%' + mark + '%',))


# ---------------------------------------------------------------------------
# 0) تصفير حالة الترنزاكشن
#    لو الترنزاكشن كان واقع من خطوة قديمة، أي أمر بعده بيرمي InFailedSqlTransaction
#    (pgcode 25P02) وده مش الخطأ الحقيقي، الخطأ الحقيقي هو أول أمر فشل قبله.
# ---------------------------------------------------------------------------
try:
    env.cr.rollback()
    log('تم تصفير حالة الترنزاكشن.')
except Exception as exc:
    log('تحذير: rollback ابتدائي فشل: %s' % exc)

RESULTS = []


def step(label, func):
    """تنفيذ خطوة واحدة بأمان: savepoint + commit لو نجحت."""
    try:
        with env.cr.savepoint():
            value = func()
        env.cr.commit()
        RESULTS.append((label, True, value))
        log('  [تم]      %-38s %s' % (label, value))
        return value
    except Exception as exc:
        # الـ savepoint اترجع لوحده والترنزاكشن لسه سليم لباقي الخطوات
        env.cr.commit()
        RESULTS.append((label, False, str(exc).strip()[:200]))
        log('  [فشلت]    %-38s %s' % (label, str(exc).strip()[:200]))
        return None


# ---------------------------------------------------------------------------
# 1) التقاط الصفوف المطلوبة قبل أي حذف
# ---------------------------------------------------------------------------
log('')
log('== البحث عن صفوف الاستفهام ==')

partner_ids = step('عملاء فيهم ?', lambda: matching_ids('res_partner', 'name')) or []

# استبعاد شريك الشركة وشريك المستخدمين (مش بيانات تجريبية)
protected = set(fetch_ids("SELECT partner_id FROM res_company WHERE partner_id IS NOT NULL"))
protected |= set(fetch_ids("SELECT partner_id FROM res_users WHERE partner_id IS NOT NULL"))
partner_ids = [pid for pid in partner_ids if pid not in protected]

track_line_ids = step('خطوط بيع فيها ?',
                      lambda: matching_ids('sales_track_line', 'track_line_name')) or []
team_ids = step('فرق بيع فيها ?', lambda: matching_ids('crm_team', 'name')) or []
sub_ids = step('sub track lines فيها ?',
               lambda: matching_ids('sub_track_line', 'sub_track_line_name')) or []
area_ids = step('مناطق بيع فيها ?', lambda: matching_ids('fiad_sales_area', 'area_name')) or []

product_ids = []
try:
    with env.cr.savepoint():
        product_ids = fetch_ids("""
            SELECT pp.id FROM product_product pp
              JOIN product_template pt ON pt.id = pp.product_tmpl_id
             WHERE COALESCE(pt.name->>'en_US', '') LIKE %s
                OR COALESCE(pt.name->>'ar_001', '') LIKE %s
        """, ('%' + MARK + '%', '%' + MARK + '%'))
    env.cr.commit()
    log('  [تم]      %-38s %s' % ('منتجات فيها ?', product_ids))
except Exception as exc:
    env.cr.commit()
    log('  [فشلت]    %-38s %s' % ('منتجات فيها ?', str(exc).strip()[:200]))

partner_tuple = tuple(partner_ids) or (0,)
like = '%' + MARK + '%'

payment_ids = step('دفعات مرتبطة', lambda: fetch_ids("""
    SELECT p.id FROM account_payment p
      LEFT JOIN res_partner rp ON rp.id = p.partner_id
     WHERE p.partner_id IN %s
        OR COALESCE(rp.name::text, '') LIKE %s
        OR COALESCE(p.memo, '') LIKE %s
""", (partner_tuple, like, like))) or []

move_ids = step('قيود/فواتير مرتبطة', lambda: fetch_ids("""
    SELECT am.id FROM account_move am
      LEFT JOIN res_partner rp ON rp.id = am.partner_id
     WHERE am.partner_id IN %s
        OR COALESCE(rp.name::text, '') LIKE %s
        OR COALESCE(am.ref, '') LIKE %s
""", (partner_tuple, like, like))) or []

order_ids = step('أوامر بيع مرتبطة', lambda: fetch_ids("""
    SELECT so.id FROM sale_order so
      LEFT JOIN res_partner rp ON rp.id = so.partner_id
     WHERE so.partner_id IN %s
        OR COALESCE(rp.name::text, '') LIKE %s
        OR COALESCE(so.client_order_ref, '') LIKE %s
""", (partner_tuple, like, like))) or []

log('')
log('== الأعداد قبل الحذف ==')
log('عملاء: %s | خطوط بيع: %s | فرق: %s | sub: %s | مناطق: %s | منتجات: %s' % (
    len(partner_ids), len(track_line_ids), len(team_ids), len(sub_ids),
    len(area_ids), len(product_ids)))
log('دفعات: %s | قيود/فواتير: %s | أوامر بيع: %s' % (
    len(payment_ids), len(move_ids), len(order_ids)))

# ---------------------------------------------------------------------------
# 2) الحذف بالترتيب
# ---------------------------------------------------------------------------
log('')
log('== الحذف ==')


def delete_payments():
    if not payment_ids:
        return 0
    payments = env['account.payment'].browse(payment_ids).exists()
    for payment in payments:
        try:
            with env.cr.savepoint():
                if payment.state != 'draft':
                    payment.action_draft()
        except Exception as exc:
            log('     (draft فشل للدفعة %s: %s)' % (payment.id, str(exc).strip()[:80]))
    payments = payments.exists()
    if payments:
        payments.unlink()
    return len(payment_ids)


def delete_moves():
    if not move_ids:
        return 0
    moves = env['account.move'].browse(move_ids).exists()
    for move in moves:
        try:
            with env.cr.savepoint():
                if move.state == 'posted':
                    move.button_draft()
        except Exception as exc:
            log('     (draft فشل للقيد %s: %s)' % (move.id, str(exc).strip()[:80]))
    moves = moves.exists()
    if moves:
        moves.unlink()
    return len(move_ids)


def delete_orders():
    if not order_ids:
        return 0
    orders = env['sale.order'].browse(order_ids).exists()
    for order in orders:
        try:
            with env.cr.savepoint():
                if order.state != 'cancel':
                    order.action_cancel()
        except Exception:
            pass
        try:
            with env.cr.savepoint():
                if order.state != 'cancel':
                    order.write({'state': 'cancel'})
        except Exception:
            pass
    orders = orders.exists()
    try:
        with env.cr.savepoint():
            orders.unlink()
    except Exception as exc:
        log('     (حذف أمر البيع عن طريق ORM فشل، بنحذف بـ SQL: %s)' % str(exc).strip()[:90])
        env.cr.execute("DELETE FROM sale_order_line WHERE order_id IN %s",
                       (tuple(order_ids),))
        env.cr.execute("DELETE FROM sale_order WHERE id IN %s", (tuple(order_ids),))
    return len(order_ids)


def clear_transient_partner_refs():
    """مسح مراجع العملاء من الجداول المؤقتة (wizards زي account.payment.register)
    اللي بتفضل في القاعدة وتمنع الحذف بـ foreign key."""
    transient_tables = {
        model._table for model in env.registry.values()
        if getattr(model, '_transient', False) and getattr(model, '_table', None)
    }
    env.cr.execute("""
        SELECT conrelid::regclass::text AS tbl, a.attname
          FROM pg_constraint c
          JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey)
         WHERE c.contype = 'f' AND c.confrelid = 'res_partner'::regclass
    """)
    removed = 0
    for table, column in env.cr.fetchall():
        if table not in transient_tables:
            continue
        try:
            with env.cr.savepoint():
                env.cr.execute(
                    'DELETE FROM "%s" WHERE "%s" IN %%s' % (table, column),
                    (tuple(partner_ids),))
                removed += env.cr.rowcount or 0
        except Exception:
            pass
    return removed


def delete_partners():
    if not partner_ids:
        return 0
    cleared = clear_transient_partner_refs()
    if cleared:
        log('     (اتمسح %s صف مؤقت كان مرتبط بالعملاء)' % cleared)
    partners = env['res.partner'].browse(partner_ids).exists()
    if partners:
        partners.unlink()
    return len(partner_ids)


def delete_track_lines():
    if not track_line_ids:
        return 0
    records = env['sales.track.line'].browse(track_line_ids).exists()
    if records:
        records.unlink()
    return len(track_line_ids)


def delete_teams():
    if not team_ids:
        return 0
    records = env['crm.team'].browse(team_ids).exists()
    if records:
        records.unlink()
    return len(team_ids)


def delete_subs():
    if not sub_ids:
        return 0
    records = env['sub.track.line'].browse(sub_ids).exists()
    if records:
        records.unlink()
    return len(sub_ids)


def delete_areas():
    if not area_ids:
        return 0
    records = env['fiad.sales.area'].browse(area_ids).exists()
    if records:
        records.unlink()
    return len(area_ids)


def delete_products():
    if not product_ids:
        return 0
    products = env['product.product'].browse(product_ids).exists()
    templates = products.product_tmpl_id
    if products:
        products.unlink()
    templates = templates.exists()
    if templates:
        templates.unlink()
    return len(product_ids)


step('حذف الدفعات', delete_payments)
step('حذف القيود/الفواتير', delete_moves)
step('حذف أوامر البيع', delete_orders)
step('حذف العملاء', delete_partners)
step('حذف خطوط البيع', delete_track_lines)
step('حذف فرق البيع', delete_teams)
step('حذف الـ sub track lines', delete_subs)
step('حذف مناطق البيع', delete_areas)
step('حذف المنتجات', delete_products)

# ---------------------------------------------------------------------------
# 3) التحقق بعد الحذف
# ---------------------------------------------------------------------------
log('')
log('== الأعداد بعد الحذف (لازم تكون صفر) ==')
for label, table, column in [
    ('عملاء', 'res_partner', 'name'),
    ('خطوط بيع', 'sales_track_line', 'track_line_name'),
    ('فرق', 'crm_team', 'name'),
    ('sub track lines', 'sub_track_line', 'sub_track_line_name'),
    ('مناطق', 'fiad_sales_area', 'area_name'),
]:
    try:
        with env.cr.savepoint():
            value = count_matching(table, column)
        env.cr.commit()
        log('%-18s: %s' % (label, value))
    except Exception as exc:
        env.cr.commit()
        log('%-18s: تعذر الفحص (%s)' % (label, str(exc).strip()[:90]))

log('')
log('== البيانات السليمة (لازم تفضل زي ما هي) ==')
for label, query in [
    ('عملاء', "SELECT count(*) FROM res_partner"),
    ('فواتير بيع', "SELECT count(*) FROM account_move WHERE move_type = 'out_invoice'"),
    ('دفعات', "SELECT count(*) FROM account_payment"),
    ('أوامر بيع', "SELECT count(*) FROM sale_order"),
    ('خطوط بيع', "SELECT count(*) FROM sales_track_line"),
]:
    try:
        with env.cr.savepoint():
            value = fetch_one(query)
        env.cr.commit()
        log('%-18s: %s' % (label, value))
    except Exception as exc:
        env.cr.commit()
        log('%-18s: تعذر الفحص (%s)' % (label, str(exc).strip()[:90]))

failed = [row for row in RESULTS if not row[1]]
log('')
log('== الخلاصة ==')
log('خطوات نجحت: %s | خطوات فشلت: %s' % (len(RESULTS) - len(failed), len(failed)))
for label, _ok, value in failed:
    log('  فشل: %s -> %s' % (label, value))
log('خلصنا. السكربت آمن للتكرار: شغّله تاني لو فيه خطوات فشلت.')
