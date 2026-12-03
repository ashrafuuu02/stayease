from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file
from datetime import datetime
from io import BytesIO
import os, sys
from contextlib import closing
from werkzeug.utils import secure_filename

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from app.database import get_conn, init_db

from functools import wraps

app = Flask(__name__)
app.secret_key = 'SATYA ELITE2026'
init_db()

def db_query(query, args=(), one=False, commit=False):
    conn = get_conn()
    try:
        res = conn.execute(query, args)
        if commit: conn.commit()
        return res.fetchone() if one else res.fetchall()
    finally:
        conn.close()

@app.context_processor
def inject_now():
    return {'now': datetime.now}

def login_required(role=None):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not session.get('role'): return redirect(url_for('login'))
            if role and session.get('role') != role:
                flash(f'Access denied.', 'error')
                return redirect(url_for('login'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator


# -------------------------------------------------------
# HOME PAGE
# -------------------------------------------------------

@app.route('/')
def public_index():
    return render_template('index.html', rooms=db_query("SELECT * FROM rooms WHERE status='Vacant'"))


@app.route('/book', methods=['POST'])
def book_pg():
    db_query("INSERT INTO inquiries (name, phone, pg_preference, message, created_at) VALUES (?, ?, ?, ?, ?)",
             (request.form['name'], request.form['phone'], request.form['pg_preference'], 
              request.form.get('message', ''), datetime.now().strftime("%Y-%m-%d %H:%M")), commit=True)
    flash('Booking request sent!', 'success')
    return redirect(url_for('public_index'))


# -------------------------------------------------------
# LOGIN / LOGOUT
# -------------------------------------------------------

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        u_type, pw = request.form.get('user_type'), request.form.get('password')
        if u_type == 'admin' and pw == 'admin123':
            session['role'] = 'admin'
            return redirect(url_for('admin_dashboard'))
        if u_type == 'tenant':
            tenant = db_query("SELECT * FROM tenants WHERE phone=? AND password=? AND status='Active'", (request.form.get('phone', ''), pw), one=True)
            if tenant:
                session.update({'role': 'tenant', 'tenant_id': tenant['tenant_id'], 'tenant_name': tenant['name']})
                return redirect(url_for('tenant_dashboard'))
        flash('Invalid credentials', 'error')
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


# -------------------------------------------------------
# ADMIN - DASHBOARD
# -------------------------------------------------------

@app.route('/admin/dashboard')
@login_required(role='admin')
def admin_dashboard():
    stats = {
        'total_rooms': db_query("SELECT COUNT(*) FROM rooms", one=True)[0],
        'vacant_rooms': db_query("SELECT COUNT(*) FROM rooms WHERE status='Vacant'", one=True)[0],
        'total_tenants': db_query("SELECT COUNT(*) FROM tenants WHERE status='Active'", one=True)[0],
        'pending_payments': db_query("SELECT COUNT(*) FROM payments WHERE status='Pending'", one=True)[0],
        'total_revenue': db_query("SELECT COALESCE(SUM(amount),0) FROM payments WHERE status='Paid'", one=True)[0],
        'open_maintenance': db_query("SELECT COUNT(*) FROM maintenance WHERE status!='Resolved'", one=True)[0],
        'new_inquiries': db_query("SELECT COUNT(*) FROM inquiries", one=True)[0]
    }
    
    recent_p = db_query("SELECT p.payment_id, t.name, r.room_number, p.amount, p.month, p.status, p.paid_date FROM payments p JOIN tenants t ON p.tenant_id = t.tenant_id JOIN rooms r ON p.room_id = r.room_id ORDER BY p.due_date DESC LIMIT 8")
    recent_t = db_query("SELECT t.tenant_id, t.name, t.phone, r.room_number, t.move_in_date FROM tenants t LEFT JOIN rooms r ON t.room_id = r.room_id WHERE t.status = 'Active' ORDER BY t.tenant_id DESC LIMIT 5")
    maint = db_query("SELECT m.request_id, m.issue, m.priority, m.reported_on, m.status, t.name, r.room_number FROM maintenance m LEFT JOIN tenants t ON m.tenant_id = t.tenant_id LEFT JOIN rooms r ON m.room_id = r.room_id WHERE m.status != 'Resolved' ORDER BY m.reported_on DESC LIMIT 5")
    room_types = db_query("SELECT room_type, COUNT(*) as cnt FROM rooms GROUP BY room_type")
    
    rev = db_query("SELECT strftime('%Y-%m', paid_date) as mk, strftime('%b %Y', paid_date) as ml, SUM(amount) as total FROM payments WHERE status='Paid' AND paid_date IS NOT NULL GROUP BY mk ORDER BY mk DESC LIMIT 6")
    
    return render_template('admin/dashboard.html', stats=stats, recent_payments=recent_p, recent_tenants=recent_t, maintenance=maint, room_types=room_types, monthly_revenue=list(reversed(rev)))


@app.route('/admin/tenants')
@login_required(role='admin')
def admin_tenants():
    return render_template('admin/tenants.html', tenants=db_query("SELECT t.*, r.room_number FROM tenants t LEFT JOIN rooms r ON t.room_id = r.room_id ORDER BY t.tenant_id DESC"))


@app.route('/admin/tenants/add', methods=['GET', 'POST'])
@login_required(role='admin')
def admin_add_tenant():
    with closing(get_conn()) as conn:
        if request.method == 'POST':
            print(f"DEBUG: Adding tenant - Name: {request.form.get('name')}, Phone: {request.form.get('phone')}")
            name, phone, password = request.form.get('name', '').strip(), request.form.get('phone', '').strip(), request.form.get('password', '').strip()
            if not all([name, phone, password]):
                flash('Name, phone and password are required.', 'error')
                return render_template('admin/add_tenant.html', rooms=conn.execute("SELECT * FROM rooms WHERE status='Vacant'").fetchall(), form=request.form)

            if conn.execute("SELECT 1 FROM tenants WHERE phone=?", (phone,)).fetchone():
                flash('Phone number already registered.', 'error')
                return render_template('admin/add_tenant.html', rooms=conn.execute("SELECT * FROM rooms WHERE status='Vacant'").fetchall(), form=request.form)

            room_id = request.form.get('room_id') or None
            security_deposit = float(request.form.get('security_deposit') or 0)

            try:
                cur = conn.cursor()
                cur.execute("INSERT INTO tenants (name, phone, password, email, aadhar, emergency_contact, move_in_date, security_deposit, room_id, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Active')", 
                            (name, phone, password, request.form.get('email', ''), request.form.get('aadhar', ''), request.form.get('emergency_contact', ''), request.form.get('move_in_date') or datetime.now().strftime('%Y-%m-%d'), security_deposit, room_id))
                tenant_id = cur.lastrowid

                payment_id = None
                if room_id:
                    cur.execute("UPDATE rooms SET status='Occupied' WHERE room_id=?", (room_id,))
                    room = cur.execute("SELECT monthly_rent FROM rooms WHERE room_id=?", (room_id,)).fetchone()
                    if room:
                        month = datetime.now().strftime('%B %Y')
                        total_amount = room['monthly_rent'] + security_deposit
                        cur.execute("INSERT INTO payments (tenant_id, room_id, amount, month, due_date, status, paid_date, method, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                     (tenant_id, room_id, total_amount, month, datetime.now().strftime('%Y-%m-%d'), 'Paid', datetime.now().strftime('%Y-%m-%d'), 'Cash', 'Initial Bill'))
                        payment_id = cur.lastrowid
                
                conn.commit()
                if payment_id:
                    return redirect(url_for('admin_tenant_success', tenant_id=tenant_id, payment_id=payment_id))
                
                flash(f'Tenant {name} added!', 'success')
                return redirect(url_for('admin_tenants'))
            except Exception as e:
                print(f"DEBUG: Tenant Add Error: {str(e)}")
                conn.rollback()
                flash(f'Database Error: {str(e)}', 'error')
                return render_template('admin/add_tenant.html', rooms=conn.execute("SELECT * FROM rooms WHERE status='Vacant'").fetchall(), form=request.form)

        return render_template('admin/add_tenant.html', rooms=conn.execute("SELECT * FROM rooms WHERE status='Vacant'").fetchall())


@app.route('/admin/tenants/success/<int:tenant_id>/<int:payment_id>')
@login_required(role='admin')
def admin_tenant_success(tenant_id, payment_id):
    tenant = db_query("SELECT t.*, r.room_number, r.monthly_rent FROM tenants t LEFT JOIN rooms r ON t.room_id = r.room_id WHERE t.tenant_id=?", (tenant_id,), one=True)
    if not tenant: return redirect(url_for('admin_tenants'))
    return render_template('admin/tenant_success.html', tenant=tenant, payment_id=payment_id)


@app.route('/admin/tenants/edit/<int:tenant_id>', methods=['GET', 'POST'])
@login_required(role='admin')
def admin_edit_tenant(tenant_id):
    with closing(get_conn()) as conn:
        if request.method == 'POST':
            conn.execute("""
                UPDATE tenants SET name=?, phone=?, email=?, aadhar=?, emergency_contact=?, status=?, move_in_date=?, security_deposit=?
                WHERE tenant_id=?
            """, (request.form['name'], request.form['phone'], request.form.get('email', ''), request.form.get('aadhar', ''), request.form.get('emergency_contact', ''), request.form.get('status', 'Active'), request.form.get('move_in_date', ''), request.form.get('security_deposit') or 0, tenant_id))
            conn.commit()
            flash('Tenant updated!', 'success')
            return redirect(url_for('admin_tenants'))

        tenant = conn.execute("SELECT t.*, r.room_number FROM tenants t LEFT JOIN rooms r ON t.room_id = r.room_id WHERE t.tenant_id=?", (tenant_id,)).fetchone()
    return render_template('admin/edit_tenant.html', tenant=tenant)


@app.route('/admin/vacate_tenant/<int:tenant_id>', methods=['POST'])
@login_required(role='admin')
def admin_vacate_tenant(tenant_id):
    with closing(get_conn()) as conn:
        tenant = conn.execute("SELECT * FROM tenants WHERE tenant_id=?", (tenant_id,)).fetchone()
        if tenant:
            conn.execute("UPDATE tenants SET status='Left' WHERE tenant_id=?", (tenant_id,))
            conn.execute("UPDATE rooms SET status='Vacant' WHERE room_id=?", (tenant['room_id'],))
            conn.commit()
            flash(f'{tenant["name"]} vacated.', 'success')
    return redirect(url_for('admin_tenants'))


@app.route('/admin/rooms')
@login_required(role='admin')
def admin_rooms():
    return render_template('admin/rooms.html', rooms=db_query("SELECT * FROM rooms"))

@app.route('/admin/rooms/add', methods=['GET', 'POST'])
@login_required(role='admin')
def admin_add_room():
    if request.method == 'POST':
        try:
            db_query("INSERT INTO rooms (room_number, floor, room_type, is_ac, monthly_rent, status, description) VALUES (?,?,?,?,?,?,?)",
                     (request.form['room_number'], request.form.get('floor', 1), request.form.get('room_type', 'Single'), 1 if request.form.get('is_ac') == 'on' else 0, request.form.get('monthly_rent') or 0, request.form.get('status', 'Vacant'), request.form.get('description', '')), commit=True)
            flash('Room added!', 'success')
        except: flash('Error adding room.', 'error')
        return redirect(url_for('admin_rooms'))
    return render_template('admin/add_room.html')


@app.route('/admin/rooms/edit/<int:room_id>', methods=['GET', 'POST'])
@login_required(role='admin')
def admin_edit_room(room_id):
    with closing(get_conn()) as conn:
        if request.method == 'POST':
            conn.execute("""
                UPDATE rooms SET room_number=?, floor=?, room_type=?, is_ac=?, monthly_rent=?, status=?, description=?
                WHERE room_id=?
            """, (request.form['room_number'], request.form.get('floor', 1), request.form['room_type'], 1 if request.form.get('is_ac') == 'on' else 0, request.form.get('monthly_rent') or 0, request.form['status'], request.form.get('description', ''), room_id))
            conn.commit()
            flash('Room updated!', 'success')
            return redirect(url_for('admin_rooms'))
        room = conn.execute("SELECT * FROM rooms WHERE room_id=?", (room_id,)).fetchone()
    return render_template('admin/edit_room.html', room=room)


@app.route('/admin/payments')
@login_required(role='admin')
def admin_payments():
    p = db_query("SELECT p.*, t.name, r.room_number FROM payments p LEFT JOIN tenants t ON p.tenant_id = t.tenant_id LEFT JOIN rooms r ON p.room_id = r.room_id ORDER BY p.due_date DESC, p.payment_id DESC")
    t = db_query("SELECT tenant_id, name, room_id FROM tenants WHERE status='Active'")
    return render_template('admin/payments.html', payments=p, active_tenants=t, now_month=datetime.now().strftime('%Y-%m'))

@app.route('/admin/generate_rent', methods=['POST'])
@login_required(role='admin')
def admin_generate_rent():
    try:
        month = request.form.get('month')
        if not month: raise ValueError
        ml, dd = datetime.strptime(month, '%Y-%m').strftime('%B %Y'), f"{month}-01"
    except:
        flash('Invalid month selected.', 'error')
        return redirect(url_for('admin_payments'))

    tenants = db_query("SELECT t.tenant_id, t.room_id, r.monthly_rent FROM tenants t JOIN rooms r ON t.room_id = r.room_id WHERE t.status = 'Active'")
    c = 0
    for t in tenants:
        if not db_query("SELECT 1 FROM payments WHERE tenant_id=? AND month=?", (t[0], ml), one=True):
            db_query("INSERT INTO payments (tenant_id, room_id, amount, month, due_date, status) VALUES (?,?,?,?,?,?)", (t[0], t[1], t[2], ml, dd, 'Pending'), commit=True)
            c += 1
    flash(f'Created {c} records.', 'success')
    return redirect(url_for('admin_payments'))


@app.route('/admin/payments/add', methods=['POST'])
@login_required(role='admin')
def admin_add_payment():
    tid = request.form.get('tenant_id')
    amount = request.form.get('amount')
    month = request.form.get('month')
    status = request.form.get('status', 'Pending')
    
    if not all([tid, amount, month]):
        flash('All fields are required.', 'error')
        return redirect(url_for('admin_payments'))
    
    tenant = db_query("SELECT room_id FROM tenants WHERE tenant_id=?", (tid,), one=True)
    if not tenant:
        flash('Tenant not found.', 'error')
        return redirect(url_for('admin_payments'))
    
    try:
        month_str = datetime.strptime(month, '%Y-%m').strftime('%B %Y')
        due_date = f"{month}-01"
    except:
        month_str = month
        due_date = datetime.now().strftime('%Y-%m-01')

    db_query("INSERT INTO payments (tenant_id, room_id, amount, month, due_date, status) VALUES (?,?,?,?,?,?)",
             (tid, tenant['room_id'], amount, month_str, due_date, status), commit=True)
    
    flash('Payment record created!', 'success')
    return redirect(url_for('admin_payments'))


# -------------------------------------------------------
# ADMIN - MAINTENANCE
# -------------------------------------------------------

@app.route('/admin/maintenance')
@login_required(role='admin')
def admin_maintenance():
    with closing(get_conn()) as conn:
        requests = conn.execute("""
            SELECT m.*, t.name, r.room_number FROM maintenance m
            LEFT JOIN tenants t ON m.tenant_id = t.tenant_id
            LEFT JOIN rooms r ON m.room_id = r.room_id
            ORDER BY m.reported_on DESC
        """).fetchall()
    return render_template('admin/maintenance.html', requests=requests)

@app.route('/admin/resolve_maintenance/<int:maint_id>', methods=['POST'])
@login_required(role='admin')
def admin_resolve_maintenance(maint_id):
    with closing(get_conn()) as conn:
        conn.execute("UPDATE maintenance SET status='Resolved' WHERE request_id=?", (maint_id,))
        conn.commit()
    flash('Resolved.', 'success')
    return redirect(url_for('admin_maintenance'))


@app.route('/admin/inquiries')
@login_required(role='admin')
def admin_inquiries():
    with closing(get_conn()) as conn:
        inquiries = conn.execute("SELECT * FROM inquiries ORDER BY created_at DESC").fetchall()
    return render_template('admin/inquiries.html', inquiries=inquiries)


# -------------------------------------------------------
# TENANT - DASHBOARD & PROFILE
# -------------------------------------------------------

@app.route('/tenant/dashboard')
@login_required(role='tenant')
def tenant_dashboard():
    tid = session['tenant_id']
    tenant = db_query("SELECT t.*, r.room_number, r.monthly_rent FROM tenants t LEFT JOIN rooms r ON t.room_id = r.room_id WHERE t.tenant_id = ?", (tid,), one=True)
    payments = db_query("SELECT * FROM payments WHERE tenant_id=? ORDER BY due_date DESC LIMIT 5", (tid,))
    notices = db_query("SELECT * FROM notices ORDER BY created_on DESC LIMIT 5")
    return render_template('tenant/dashboard.html', tenant=tenant, payments=payments, notices=notices)


@app.route('/tenant/profile')
@login_required(role='tenant')
def tenant_profile():
    tenant = db_query("SELECT t.*, r.room_number, r.monthly_rent FROM tenants t LEFT JOIN rooms r ON t.room_id = r.room_id WHERE t.tenant_id = ?", (session['tenant_id'],), one=True)
    return render_template('tenant/profile.html', tenant=tenant)

@app.route('/tenant/update_profile_photo', methods=['POST'])
@login_required(role='tenant')
def update_profile_photo():
    file = request.files.get('profile_photo')
    if file and file.filename:
        fname = secure_filename(f"t_{session['tenant_id']}_{file.filename}")
        file.save(os.path.join('static', 'uploads', 'profiles', fname))
        db_query("UPDATE tenants SET profile_photo = ? WHERE tenant_id = ?", (fname, session['tenant_id']), commit=True)
        flash('Photo updated!', 'success')
    return redirect(url_for('tenant_profile'))


# -------------------------------------------------------
# TENANT - PAYMENTS
# -------------------------------------------------------

@app.route('/tenant/payments')
@login_required(role='tenant')
def tenant_payments():
    tid = session['tenant_id']
    with closing(get_conn()) as conn:
        payments = conn.execute("""
            SELECT * FROM payments WHERE tenant_id=? ORDER BY due_date DESC
        """, (tid,)).fetchall()
        
        total_paid = conn.execute("""
            SELECT SUM(amount) FROM payments WHERE tenant_id=? AND status='Paid'
        """, (tid,)).fetchone()[0] or 0
        
        total_pending = conn.execute("""
            SELECT SUM(amount) FROM payments WHERE tenant_id=? AND status='Pending'
        """, (tid,)).fetchone()[0] or 0
        
    return render_template('tenant/payments.html',
                           payments=payments, 
                           total_paid=total_paid, 
                           total_pending=total_pending)


@app.route('/tenant/pay/<int:payment_id>', methods=['POST'])
@login_required(role='tenant')
def tenant_pay_rent(payment_id):
    pay = db_query("SELECT * FROM payments WHERE payment_id=? AND tenant_id=?", (payment_id, session['tenant_id']), one=True)
    if pay and pay['status'] == 'Pending':
        db_query("UPDATE payments SET status='Paid', paid_date=?, method='Online' WHERE payment_id=?", (datetime.now().strftime("%Y-%m-%d"), payment_id), commit=True)
        flash('Paid!', 'success')
    return redirect(request.referrer or url_for('tenant_dashboard'))


# -------------------------------------------------------
# TENANT - MAINTENANCE, NOTICES, FEEDBACK
# -------------------------------------------------------

@app.route('/tenant/maintenance', methods=['GET', 'POST'])
@login_required(role='tenant')
def tenant_maintenance():
    tid = session['tenant_id']
    if request.method == 'POST':
        room = db_query("SELECT room_id FROM tenants WHERE tenant_id=?", (tid,), one=True)
        db_query("INSERT INTO maintenance (room_id, tenant_id, issue, reported_on, priority) VALUES (?,?,?,?,?)", (room[0], tid, request.form['issue'], datetime.now().strftime("%Y-%m-%d %H:%M"), request.form.get('priority', 'Medium')), commit=True)
        flash('Submitted!', 'success'); return redirect(url_for('tenant_maintenance'))
    return render_template('tenant/maintenance.html', requests=db_query("SELECT * FROM maintenance WHERE tenant_id=? ORDER BY reported_on DESC", (tid,)))

@app.route('/tenant/notices')
@login_required(role='tenant')
def tenant_notices():
    return render_template('tenant/notices.html', notices=db_query("SELECT * FROM notices ORDER BY created_on DESC"))

@app.route('/tenant/feedback', methods=['GET', 'POST'])
@login_required(role='tenant')
def tenant_feedback():
    if request.method == 'POST':
        db_query("INSERT INTO feedback (tenant_id, category, message, rating, submitted_on) VALUES (?,?,?,?,?)", (session['tenant_id'], request.form.get('category', 'General'), request.form['message'], request.form.get('rating', 5), datetime.now().strftime("%Y-%m-%d %H:%M")), commit=True)
        flash('Thanks!', 'success'); return redirect(url_for('tenant_dashboard'))
    return render_template('tenant/feedback.html', feedbacks=db_query("SELECT * FROM feedback WHERE tenant_id=? ORDER BY submitted_on DESC", (session['tenant_id'],)))


@app.route('/tenant/change_password', methods=['POST'])
def tenant_change_password():
    if session.get('role') != 'tenant':
        return redirect(url_for('login'))
    tenant = db_query("SELECT * FROM tenants WHERE tenant_id=?", (session['tenant_id'],), one=True)
    current = request.form.get('current_password')
    new     = request.form.get('new_password')
    confirm = request.form.get('confirm_password')

    if tenant['password'] != current:
        flash('Current password is wrong.', 'error')
    elif new != confirm:
        flash('New passwords do not match.', 'error')
    elif len(new) < 4:
        flash('Password too short (min 4 characters).', 'error')
    else:
        db_query("UPDATE tenants SET password=? WHERE tenant_id=?",
                 (new, session['tenant_id']), commit=True)
        flash('Password changed successfully!', 'success')
    return redirect(url_for('tenant_profile'))


# -------------------------------------------------------
# PDF RECEIPT DOWNLOAD
# -------------------------------------------------------

@app.route('/download_bill/<int:payment_id>')
@login_required()
def download_bill(payment_id):
    p = db_query("SELECT p.*, t.name, r.room_number FROM payments p JOIN tenants t ON p.tenant_id = t.tenant_id JOIN rooms r ON p.room_id = r.room_id WHERE p.payment_id=?", (payment_id,), one=True)
    if not p: flash('Bill not found.', 'error'); return redirect(request.referrer or url_for('admin_payments'))
    try:
        from fpdf import FPDF
        pdf = FPDF(); pdf.add_page()
        pdf.set_font("Helvetica", 'B', 22); pdf.set_text_color(99, 102, 241)
        pdf.cell(0, 12, "SATYA ELITE PG", new_x="LMARGIN", new_y="NEXT", align="C")
        pdf.set_font("Helvetica", '', 10); pdf.set_text_color(120, 120, 120)
        pdf.cell(0, 6, "support@SATYA ELITE.com  |  +91 9876543210", new_x="LMARGIN", new_y="NEXT", align="C"); pdf.ln(4)
        pdf.line(10, pdf.get_y(), 200, pdf.get_y()); pdf.ln(5); pdf.set_font("Helvetica", 'B', 16); pdf.set_text_color(0,0,0)
        title = "PAYMENT RECEIPT" if p['status'] == 'Paid' else "INVOICE"
        pdf.cell(0, 10, title, new_x="LMARGIN", new_y="NEXT", align="C"); pdf.ln(5)
        date_val = p['paid_date'] if p['paid_date'] else p['due_date']
        method_val = p['method'] or 'N/A'
        for l,v in [("Bill No", f"BILL-{payment_id:04d}"), ("Date", date_val), ("Tenant", p['name']), ("Room", p['room_number']), ("Month", p['month']), ("Method", method_val)]:
            pdf.set_font("Helvetica", 'B', 11); pdf.cell(50, 8, f"{l}:"); pdf.set_font("Helvetica", '', 11); pdf.cell(0, 8, str(v), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(5); pdf.set_fill_color(240); pdf.set_font("Helvetica", 'B', 11); pdf.cell(140, 10, " Description", border=1, fill=True)
        pdf.cell(50, 10, " Amount (INR)", border=1, new_x="LMARGIN", new_y="NEXT", align="R", fill=True)
        
        pdf.set_font("Helvetica", '', 11)
        if p['notes'] == 'Initial Bill':
            tenant = db_query("SELECT security_deposit, monthly_rent FROM tenants t JOIN rooms r ON t.room_id = r.room_id WHERE t.tenant_id=?", (p['tenant_id'],), one=True)
            if tenant:
                pdf.cell(140, 10, f" Monthly Rent ({p['month']})", border=1)
                pdf.cell(50, 10, f" {tenant['monthly_rent']:,.2f}", border=1, new_x="LMARGIN", new_y="NEXT", align="R")
                pdf.cell(140, 10, " Security Deposit", border=1)
                pdf.cell(50, 10, f" {tenant['security_deposit']:,.2f}", border=1, new_x="LMARGIN", new_y="NEXT", align="R")
            else:
                pdf.cell(140, 12, f" Initial Charges", border=1)
                pdf.cell(50, 12, f" {p['amount']:,.2f}", border=1, new_x="LMARGIN", new_y="NEXT", align="R")
        else:
            pdf.cell(140, 12, f" Rent for {p['month']}", border=1)
            pdf.cell(50, 12, f" {p['amount']:,.2f}", border=1, new_x="LMARGIN", new_y="NEXT", align="R")
        
        pdf.set_font("Helvetica", 'B', 12); pdf.cell(140, 12, " Total Paid", border=1, align="R")
        pdf.cell(50, 12, f" {p['amount']:,.2f}", border=1, new_x="LMARGIN", new_y="NEXT", align="R")
        return send_file(BytesIO(pdf.output()), mimetype='application/pdf', as_attachment=True, download_name=f"bill_{payment_id}.pdf")
    except Exception as e:
        flash(f"PDF Error: {str(e)}", "error")
        return redirect(request.referrer or url_for('admin_payments'))


# -------------------------------------------------------
# RUN APP
# -------------------------------------------------------

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8000))
    app.run(host='0.0.0.0', port=port, debug=False)