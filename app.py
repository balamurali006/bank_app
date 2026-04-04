import random
from flask import Flask, render_template, request, redirect, url_for, flash, session, g
from werkzeug.security import generate_password_hash, check_password_hash
from db import get_db_connection

app = Flask(__name__)
app.secret_key = "nexus_bank_super_secret" 

def generate_ifsc():
    return "NEXUS" + str(random.randint(1000000, 9999999))

def generate_account_num():
    return str(random.randint(1000000000, 9999999999))

@app.before_request
def load_logged_in_user():
    user_id = session.get('user_id')
    if user_id is None:
        g.user = None
    else:
        connection = get_db_connection()
        try:
            with connection.cursor() as cursor:
                cursor.execute('SELECT * FROM users WHERE id = %s', (user_id,))
                g.user = cursor.fetchone()
        finally:
            connection.close()

# --- AUTH ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        connection = get_db_connection()
        try:
            with connection.cursor() as cursor:
                # Login logic matches against username or email depending on schema
                cursor.execute('SELECT * FROM users WHERE username = %s OR email = %s', (username, username))
                user = cursor.fetchone()
                
            if user and check_password_hash(user['password_hash'], password):
                session.clear()
                session['user_id'] = user['id']
                return redirect(url_for('index'))
            else:
                flash('Incorrect credentials.', 'error')
        finally:
            connection.close()
            
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name', '')
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        confirm_password = request.form['confirm_password']
        account_type = request.form.get('account_type', 'Savings')
        
        if password != confirm_password:
            flash('Passwords do not match.', 'error')
            return redirect(url_for('register'))
            
        connection = get_db_connection()
        try:
            with connection.cursor() as cursor:
                cursor.execute('SELECT id FROM users WHERE username = %s OR email = %s', (username, email))
                if cursor.fetchone():
                    flash("Username or Email is already registered.", 'error')
                    return redirect(url_for('register'))
                
                cursor.execute(
                    'INSERT INTO users (username, name, email, password_hash) VALUES (%s, %s, %s, %s)',
                    (username, name, email, generate_password_hash(password))
                )
                user_id = cursor.lastrowid
                
                cursor.execute(
                    'INSERT INTO accounts (user_id, account_type, account_number, ifsc_code, balance) VALUES (%s, %s, %s, %s, 0.00)',
                    (user_id, account_type, generate_account_num(), generate_ifsc())
                )
                connection.commit()
                flash('Registration successful!', 'success')
                return redirect(url_for('login'))
        except Exception as e:
             flash(f"Error: {e}", "error")
        finally:
            connection.close()
            
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# --- MAIN ---
@app.route('/')
def index():
    if g.user is None:
        return redirect(url_for('login'))
        
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT * FROM accounts WHERE user_id = %s ORDER BY created_at ASC", (g.user['id'],))
            accounts = cursor.fetchall()
            
            # Mask account numbers for dashboard security
            for acc in accounts:
                acc['masked_number'] = "XXXX-XXXX-" + acc['account_number'][-4:]
                
            total_balance = sum([a['balance'] for a in accounts]) if accounts else 0.00
            
            cursor.execute("""
                SELECT t.*, a.account_type 
                FROM transactions t 
                JOIN accounts a ON t.account_id = a.id 
                WHERE a.user_id = %s 
                ORDER BY t.timestamp DESC LIMIT 10
            """, (g.user['id'],))
            recent_transactions = cursor.fetchall()
    finally:
        connection.close()
        
    return render_template('index.html', accounts=accounts, total_balance=total_balance, transactions=recent_transactions)

@app.route('/accounts')
def accounts():
    if g.user is None: return redirect(url_for('login'))
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT * FROM accounts WHERE user_id = %s ORDER BY created_at ASC", (g.user['id'],))
            user_accounts = cursor.fetchall()
            for acc in user_accounts:
                acc['masked_number'] = "XXXX-XXXX-" + acc['account_number'][-4:]
    finally:
        connection.close()
    return render_template('accounts.html', accounts=user_accounts)

@app.route('/add-account', methods=['POST'])
def add_account():
    if g.user is None: return redirect(url_for('login'))
    account_type = request.form.get('account_type')
    if account_type not in ['Savings', 'Current']:
        flash('Invalid account type.', 'error')
        return redirect(url_for('accounts'))
        
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                'INSERT INTO accounts (user_id, account_type, account_number, ifsc_code, balance) VALUES (%s, %s, %s, %s, 0.00)',
                (g.user['id'], account_type, generate_account_num(), generate_ifsc())
            )
            connection.commit()
            flash(f'New {account_type} Account successfully opened!', 'success')
    finally:
        connection.close()
    return redirect(url_for('accounts'))

@app.route('/delete-account/<int:account_id>', methods=['POST'])
def delete_account(account_id):
    if g.user is None: return redirect(url_for('login'))
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT balance FROM accounts WHERE id = %s AND user_id = %s", (account_id, g.user['id']))
            acc = cursor.fetchone()
            if not acc:
                flash("Account not found.", "error")
            elif acc['balance'] > 0:
                flash("Cannot delete account with a positive balance. Please transfer or withdraw funds first.", "error")
            else:
                cursor.execute("DELETE FROM accounts WHERE id = %s", (account_id,))
                connection.commit()
                flash("Account successfully deleted.", "success")
    finally:
        connection.close()
    return redirect(url_for('accounts'))
@app.route('/deposit', methods=['GET', 'POST'])
def deposit():
    if g.user is None: return redirect(url_for('login'))
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT id, account_number, account_type, balance FROM accounts WHERE user_id = %s", (g.user['id'],))
            accounts = cursor.fetchall()
            if request.method == 'POST':
                account_id = request.form.get('account_id')
                amount = float(request.form.get('amount', 0))
                if amount <= 0:
                    flash("Please enter a valid amount.", "error")
                else:
                    cursor.execute("UPDATE accounts SET balance = balance + %s WHERE id = %s AND user_id = %s", (amount, account_id, g.user['id']))
                    cursor.execute("INSERT INTO transactions (account_id, type, amount) VALUES (%s, 'deposit', %s)", (account_id, amount))
                    connection.commit()
                    flash(f"Successfully deposited ${amount:.2f}", "success")
                    return redirect(url_for('accounts'))
    finally:
        connection.close()
    return render_template('deposit.html', accounts=accounts, action="Deposit")

@app.route('/withdraw', methods=['GET', 'POST'])
def withdraw():
    if g.user is None: return redirect(url_for('login'))
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT id, account_number, account_type, balance FROM accounts WHERE user_id = %s", (g.user['id'],))
            accounts = cursor.fetchall()
            if request.method == 'POST':
                account_id = request.form.get('account_id')
                amount = float(request.form.get('amount', 0))
                
                cursor.execute("SELECT balance FROM accounts WHERE id = %s AND user_id = %s", (account_id, g.user['id']))
                acc = cursor.fetchone()
                
                if amount <= 0:
                    flash("Please enter a valid amount.", "error")
                elif acc['balance'] < amount:
                    flash("Insufficient funds.", "error")
                else:
                    cursor.execute("UPDATE accounts SET balance = balance - %s WHERE id = %s", (amount, account_id))
                    cursor.execute("INSERT INTO transactions (account_id, type, amount) VALUES (%s, 'withdraw', %s)", (account_id, amount))
                    connection.commit()
                    flash(f"Successfully withdrew ${amount:.2f}", "success")
                    return redirect(url_for('accounts'))
    finally:
        connection.close()
    return render_template('withdraw.html', accounts=accounts, action="Withdraw")

@app.route('/transfer', methods=['GET', 'POST'])
def transfer():
    if g.user is None: return redirect(url_for('login'))
    
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT id, account_number, account_type, balance FROM accounts WHERE user_id = %s", (g.user['id'],))
            accounts = cursor.fetchall()
            
            if request.method == 'POST':
                from_account_id = request.form.get('from_account_id')
                to_account_id = request.form.get('to_account_id')
                amount = float(request.form.get('amount', 0))
                
                if from_account_id == to_account_id:
                    flash("Cannot transfer to the same account.", "error")
                elif amount <= 0:
                    flash("Please enter a valid amount.", "error")
                else:
                    cursor.execute("SELECT balance FROM accounts WHERE id = %s AND user_id = %s", (from_account_id, g.user['id']))
                    acc = cursor.fetchone()
                    if acc and acc['balance'] >= amount:
                        cursor.execute("UPDATE accounts SET balance = balance - %s WHERE id = %s", (amount, from_account_id))
                        cursor.execute("UPDATE accounts SET balance = balance + %s WHERE id = %s", (amount, to_account_id))
                        cursor.execute("INSERT INTO transactions (account_id, type, amount) VALUES (%s, 'transfer', %s)", (from_account_id, amount))
                        connection.commit()
                        flash(f"Successfully transferred ${amount:.2f}", "success")
                        return redirect(url_for('accounts'))
                    else:
                        flash("Insufficient funds.", "error")
    finally:
        connection.close()
    return render_template('transfer.html', accounts=accounts)

@app.route('/loans')
def loans():
    if g.user is None: return redirect(url_for('login'))
    return render_template('loans.html')

@app.route('/transactions')
def transactions():
    if g.user is None: return redirect(url_for('login'))
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT t.*, a.account_number, a.account_type 
                FROM transactions t 
                JOIN accounts a ON t.account_id = a.id 
                WHERE a.user_id = %s 
                ORDER BY t.timestamp DESC
            """, (g.user['id'],))
            txs = cursor.fetchall()
    finally:
        connection.close()
    return render_template('history.html', transactions=txs)

@app.route('/profile', methods=['GET', 'POST'])
def profile():
    if g.user is None: return redirect(url_for('login'))
    
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            if request.method == 'POST':
                action = request.form.get('action')
                if action == 'update_profile':
                    name = request.form.get('name')
                    phone = request.form.get('phone')
                    address = request.form.get('address')
                    cursor.execute("UPDATE users SET name=%s, phone=%s, address=%s WHERE id=%s", (name, phone, address, g.user['id']))
                    connection.commit()
                    flash("Profile updated successfully", "success")
                elif action == 'change_password':
                    current_password = request.form.get('current_password')
                    new_password = request.form.get('new_password')
                    if check_password_hash(g.user['password_hash'], current_password):
                        cursor.execute("UPDATE users SET password_hash=%s WHERE id=%s", (generate_password_hash(new_password), g.user['id']))
                        connection.commit()
                        flash("Password changed successfully", "success")
                    else:
                        flash("Incorrect current password.", "error")
                return redirect(url_for('profile'))
                
            cursor.execute("SELECT account_number, account_type, ifsc_code, branch_name FROM accounts WHERE user_id = %s", (g.user['id'],))
            accounts = cursor.fetchall()
    finally:
        connection.close()
    return render_template('profile.html', accounts=accounts)

@app.route('/delete-user', methods=['POST'])
def delete_user_account():
    if g.user is None: return redirect(url_for('login'))
    
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM users WHERE id = %s", (g.user['id'],))
            connection.commit()
    except Exception as e:
        flash(f"Error deleting account: {e}", "error")
        return redirect(url_for('profile'))
    finally:
        connection.close()
        
    session.clear()
    flash("Your account and all associated data have been permanently deleted.", "success")
    return redirect(url_for('register'))

if __name__ == '__main__':
    app.run(debug=True)
