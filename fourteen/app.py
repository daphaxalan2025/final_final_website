from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory, Response
import os, datetime, csv, io
from database import init_db, get_conn
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user

# Initialize DB and app
init_db()
app = Flask(__name__)
app.secret_key = 'change-this-secret'
BASE_DIR = os.path.dirname(__file__)
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

login_manager = LoginManager()
login_manager.login_view = 'login'
login_manager.init_app(app)

class User(UserMixin):
    def __init__(self, id, email, role):
        self.id = str(id)
        self.email = email
        self.role = role

@login_manager.user_loader
def load_user(user_id):
    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT * FROM users WHERE id=?', (user_id,))
    row = cur.fetchone(); conn.close()
    if not row:
        return None
    return User(row['id'], row['email'], row['role'])

def seed_admin():
    conn = get_conn(); cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE email=?", ('admin@dalhia.local',))
    if not cur.fetchone():
        pw = generate_password_hash('admin')
        cur.execute("INSERT INTO users (name,age,gender,address,email,password,role) VALUES (?,?,?,?,?,?,?)",
                    ('Administrator',0,'N/A','Dalhia','admin@dalhia.local', pw, 'admin'))
        conn.commit()
    conn.close()

seed_admin()

@app.route('/static/uploads/<path:filename>')
def uploaded_file(filename):
    return send_from_directory(os.path.join(app.root_path, 'static','uploads'), filename)

@app.context_processor
def inject_user():
    return dict(current_user=current_user)

@app.route('/')
def home():
    return render_template('home.html')

@app.route('/register', methods=['GET','POST'])
def register():
    if request.method=='POST':
        name = request.form.get('name') or ''
        age = request.form.get('age') or None
        gender = request.form.get('gender') or 'Other'
        address = request.form.get('address') or ''
        email = request.form.get('email') or ''
        password = request.form.get('password') or ''
        profile = request.files.get('profile_picture')

        if 'dalhia' not in address.lower():
            flash('Address must contain Dalhia (case-insensitive).', 'danger')
            return redirect(url_for('register'))

        pic_path = None
        if profile and profile.filename:
            pic_path = f"profile_{int(datetime.datetime.utcnow().timestamp())}_{profile.filename}"
            profile.save(os.path.join(UPLOAD_FOLDER, pic_path))

        hashed = generate_password_hash(password)
        conn = get_conn(); cur = conn.cursor()

        try:
            cur.execute('INSERT INTO users (name,age,gender,address,email,password,profile_picture) VALUES (?,?,?,?,?,?,?)',
                        (name, age, gender, address, email, hashed, pic_path))
            conn.commit()
            flash('Registration success. Please log in.', 'success')
            return redirect(url_for('login'))
        except Exception as e:
            flash('Registration error: {}'.format(e), 'danger')
            return redirect(url_for('register'))
        finally:
            conn.close()

    return render_template('register.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method=='POST':
        email = request.form.get('email') or ''
        password = request.form.get('password') or ''
        conn = get_conn(); cur = conn.cursor()
        cur.execute('SELECT * FROM users WHERE email=?', (email,))
        user = cur.fetchone(); conn.close()

        if user and check_password_hash(user['password'], password):
            user_obj = User(user['id'], user['email'], user['role'])
            login_user(user_obj)
            flash('Logged in', 'success')
            return redirect(url_for('dashboard'))

        flash('Invalid credentials', 'danger')
        return redirect(url_for('login'))

    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Logged out', 'info')
    return redirect(url_for('home'))

@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html')

@app.route('/submit', methods=['GET','POST'])
@login_required
def submit_report():
    if request.method=='POST':
        violator = request.form.get('violator')
        witness = request.form.get('witness')
        violation = request.form.get('violation')
        location = request.form.get('location')
        dt = request.form.get('datetime') or datetime.datetime.utcnow().isoformat()
        evidence = request.files.get('evidence'); fname=None

        if evidence and evidence.filename:
            fname = f"evidence_{int(datetime.datetime.utcnow().timestamp())}_{evidence.filename}"
            evidence.save(os.path.join(UPLOAD_FOLDER, fname))

        conn = get_conn(); cur = conn.cursor()
        cur.execute('INSERT INTO reports (citizen_id,violator_name,witness_name,violation,location,datetime,evidence) VALUES (?,?,?,?,?,?,?)',
                    (int(current_user.id),violator,witness,violation,location,dt,fname))
        conn.commit(); conn.close()

        flash('Report submitted','success')
        return redirect(url_for('dashboard'))

    return render_template('submit.html')

@app.route('/view_reports', methods=['GET'])
@login_required
def view_reports():
    if not current_user.is_authenticated or current_user.role != 'admin':
        flash('Admin access required','warning')
        return redirect(url_for('dashboard'))

    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT r.*, u.name as submitter FROM reports r LEFT JOIN users u ON u.id=r.citizen_id WHERE r.condition="active" ORDER BY r.datetime DESC')
    reports = cur.fetchall(); conn.close()

    return render_template('view_reports.html', reports=reports)

@app.route('/update_punishment/<int:report_id>', methods=['POST'])
@login_required
def update_punishment(report_id):
    if current_user.role != 'admin':
        flash('Admin required','danger');
        return redirect(url_for('view_reports'))

    punishment = request.form.get('punishment') or ''
    conn = get_conn(); cur = conn.cursor()

    cur.execute('UPDATE reports SET punishment=? WHERE id=?',(punishment, report_id))
    conn.commit(); conn.close()

    flash('Punishment updated','success')
    return redirect(url_for('view_reports'))

@app.route('/update_status', methods=['POST'])
@login_required
def update_status():
    if current_user.role != 'admin':
        flash('Admin required', 'danger')
        return redirect(url_for('view_reports'))

    report_id = request.form.get('report_id')
    new_status = request.form.get('status')

    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT * FROM reports WHERE id=?', (report_id,))
    r = cur.fetchone()

    if not r:
        conn.close(); flash('Report not found','warning')
        return redirect(url_for('view_reports'))

    cur.execute('UPDATE reports SET status=? WHERE id=?', (new_status, report_id))

    if new_status.lower() == 'done':
        cur.execute('SELECT * FROM resolved_cases WHERE report_id=?', (report_id,))
        if not cur.fetchone():
            cur.execute('INSERT INTO resolved_cases (report_id, violator_pic, violator_name, violation, punishment, timestamp) VALUES (?,?,?,?,?,?)',
                        (r['id'], r['evidence'], r['violator_name'], r['violation'], r['punishment'] or '', datetime.datetime.utcnow().isoformat()))

    conn.commit(); conn.close()

    if new_status.lower() == 'done':
        return redirect(url_for('resolved_cases'))
    return redirect(url_for('view_reports'))


# -----------------------------------------------------------------------------------
# ✔ FIXED: ARCHIVING — MATCHED EXACT DATABASE COLUMNS EXACTLY
# -----------------------------------------------------------------------------------
@app.route('/update_condition', methods=['POST'])
@login_required
def update_condition():
    if current_user.role != 'admin':
        flash('Admin required','danger')
        return redirect(url_for('view_reports'))

    report_id = request.form.get('report_id')
    new_condition = request.form.get('condition')

    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT * FROM reports WHERE id=?', (report_id,))
    r = cur.fetchone()

    if not r:
        conn.close()
        flash('Report not found','warning')
        return redirect(url_for('view_reports'))

    # ARCHIVE = INSERT EXACT FIELDS ONLY
    if new_condition == 'archived':
        cur.execute('''
            INSERT INTO archived_reports 
            (original_report_id, violator_name, violation, datetime, evidence, punishment, status, condition, deleted_at)
            VALUES (?,?,?,?,?,?,?,?,?)
        ''',
        (
            r['id'],
            r['violator_name'],
            r['violation'],
            r['datetime'],
            r['evidence'],
            r['punishment'],
            r['status'],
            r['condition'],
            datetime.datetime.utcnow().isoformat()
        ))

    cur.execute('UPDATE reports SET condition=? WHERE id=?', (new_condition, report_id))

    conn.commit()
    conn.close()

    flash('Condition updated','success')
    return redirect(url_for('view_reports'))


@app.route('/archived')
@login_required
def archived_reports():
    if current_user.role != 'admin':
        flash('Admin required','warning')
        return redirect(url_for('dashboard'))

    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT * FROM archived_reports ORDER BY deleted_at DESC')
    items = cur.fetchall(); conn.close()

    return render_template('archived.html', reports=items)

@app.route('/restore/<int:archived_id>', methods=['POST'])
@login_required
def restore_report(archived_id):
    if current_user.role != 'admin':
        flash('Admin required','danger')
        return redirect(url_for('archived_reports'))

    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT * FROM archived_reports WHERE id=?',(archived_id,)); item = cur.fetchone()

    if item:
        cur.execute('UPDATE reports SET condition="active" WHERE id=?',(item['original_report_id'],))
        cur.execute('DELETE FROM archived_reports WHERE id=?',(archived_id,))
        conn.commit()

    conn.close()
    flash('Report restored','success')
    return redirect(url_for('archived_reports'))

@app.route('/download_csv')
@login_required
def download_csv():
    if current_user.role != 'admin':
        flash('Admin required to download CSV','warning')
        return redirect(url_for('dashboard'))

    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT id, citizen_id, violator_name, witness_name, violation, location, datetime, status, condition FROM reports')
    rows = cur.fetchall(); conn.close()

    si = io.StringIO()
    cw = csv.writer(si)
    cw.writerow(['id','citizen_id','violator_name','witness_name','violation','location','datetime','status','condition'])

    for r in rows:
        cw.writerow([r['id'], r['citizen_id'], r['violator_name'], r['witness_name'],
                     r['violation'], r['location'], r['datetime'], r['status'], r['condition']])

    output = si.getvalue()
    return Response(output, mimetype='text/csv',
                    headers={'Content-Disposition':'attachment;filename=reports.csv'})


# -----------------------------------------------------------------------------------
# RESOLVED + COMMENTS
# -----------------------------------------------------------------------------------
@app.route('/resolved')
@login_required
def resolved_cases():
    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT * FROM resolved_cases ORDER BY timestamp DESC')
    raw_posts = cur.fetchall()
    posts = []

    for p in raw_posts:
        post = dict(p)

        # ✔ FIXED SQL (triple quotes)
        cur.execute("""
            SELECT c.*, u.name as username
            FROM comments c
            LEFT JOIN users u ON u.id = c.user_id
            WHERE c.report_id = ?
            ORDER BY c.timestamp ASC
        """, (post.get('report_id'),))

        comm_rows = cur.fetchall()

        comments = []
        for c in comm_rows:
            comments.append({
                'id': c['id'],
                'username': c['username'] or 'Anonymous',
                'text': c['comment'],
                'timestamp': c['timestamp']
            })

        post['comments'] = comments
        posts.append(post)

    conn.close()
    return render_template('resolved.html', posts=posts)


@app.route('/comment', methods=['POST'])
@login_required
def add_comment():
    report_id = request.form.get('report_id')
    comment = request.form.get('comment') or ''

    if not report_id:
        flash('Missing report id','warning')
        return redirect(url_for('resolved_cases'))

    conn = get_conn(); cur = conn.cursor()
    cur.execute('INSERT INTO comments (report_id,user_id,comment,timestamp) VALUES (?,?,?,?)',
                (int(report_id), int(current_user.id), comment, datetime.datetime.utcnow().isoformat()))
    conn.commit(); conn.close()

    flash('Comment posted','success')
    return redirect(url_for('resolved_cases'))


@app.route('/delete_comment', methods=['POST'])
@login_required
def delete_comment():
    comment_id = request.form.get('comment_id') or request.args.get('comment_id')

    if not comment_id:
        flash('Comment id missing','warning')
        return redirect(url_for('resolved_cases'))

    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT * FROM comments WHERE id=?',(comment_id,))
    c = cur.fetchone()

    if not c:
        conn.close()
        flash('Comment not found','warning')
        return redirect(url_for('resolved_cases'))

    if current_user.role=='admin' or c['user_id']==int(current_user.id):
        cur.execute('DELETE FROM comments WHERE id=?',(comment_id,))
        conn.commit()
        flash('Comment deleted','info')
    else:
        flash('Not authorized','danger')

    conn.close()
    return redirect(url_for('resolved_cases'))


# -----------------------------------------------------------------------------------
# PROFILE PAGE
# -----------------------------------------------------------------------------------
@app.route('/profile', methods=['GET','POST'])
@login_required
def profile():
    conn = get_conn(); cur = conn.cursor()

    if request.method=='POST':
        name = request.form.get('name') or ''
        email = request.form.get('email') or ''
        age = request.form.get('age') or None
        password = request.form.get('password') or None
        profile = request.files.get('profile_picture')

        if profile and profile.filename:
            fname = f"profile_{int(datetime.datetime.utcnow().timestamp())}_{profile.filename}"
            profile.save(os.path.join(UPLOAD_FOLDER, fname))
            cur.execute('UPDATE users SET profile_picture=? WHERE id=?',(fname, int(current_user.id)))

        if name:
            cur.execute('UPDATE users SET name=? WHERE id=?',(name, int(current_user.id)))

        if email:
            cur.execute('UPDATE users SET email=? WHERE id=?',(email, int(current_user.id)))

        if age:
            cur.execute('UPDATE users SET age=? WHERE id=?',(age, int(current_user.id)))

        if password:
            cur.execute('UPDATE users SET password=? WHERE id=?',
                        (generate_password_hash(password), int(current_user.id)))

        conn.commit()

    cur.execute('SELECT * FROM users WHERE id=?',(int(current_user.id),))
    user = cur.fetchone()

    # ✔ FIXED SQL (triple quotes)
    cur.execute("""
        SELECT c.*, r.violation AS report_violation
        FROM comments c
        LEFT JOIN reports r ON r.id = c.report_id
        WHERE c.user_id = ?
        ORDER BY c.timestamp DESC
    """, (int(current_user.id),))

    raw_comments = cur.fetchall()
    comments = []

    for c in raw_comments:
        comments.append({
            'id': c['id'],
            'comment': c['comment'],
            'timestamp': c['timestamp'],
            'report_violation': c['report_violation']
        })

    cur.execute('SELECT * FROM reports WHERE citizen_id=? ORDER BY datetime DESC',
                (int(current_user.id),))

    reports = cur.fetchall()
    conn.close()

    return render_template('profile.html', user=user, comments=comments, reports=reports)


@app.route('/about')
def about():
    return render_template('about.html')


if __name__=='__main__':
    app.run(debug=True)

