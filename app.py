import sqlite3
from datetime import date
import pandas as pd
import streamlit as st

DB_NAME = "expenses.db"

# -------------------- DATABASE SETUP --------------------
def get_connection():
    conn = sqlite3.connect(DB_NAME, check_same_thread=False)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()

    # 1. Tables & Constraints
    cur.executescript("""
    CREATE TABLE IF NOT EXISTS USERS (
        user_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        monthly_income REAL NOT NULL CHECK (monthly_income >= 0)
    );

    CREATE TABLE IF NOT EXISTS CATEGORIES (
        category_id INTEGER PRIMARY KEY AUTOINCREMENT,
        category_name TEXT UNIQUE NOT NULL,
        category_type TEXT NOT NULL CHECK (category_type IN ('Essential', 'Non-Essential'))
    );

    CREATE TABLE IF NOT EXISTS PAYMENT_METHODS (
        method_id INTEGER PRIMARY KEY AUTOINCREMENT,
        method_name TEXT UNIQUE NOT NULL
    );

    CREATE TABLE IF NOT EXISTS EXPENSES (
        expense_id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        category_id INTEGER NOT NULL,
        method_id INTEGER NOT NULL,
        amount REAL NOT NULL CHECK (amount > 0),
        expense_date DATE NOT NULL,
        description TEXT,
        FOREIGN KEY (user_id) REFERENCES USERS(user_id) ON DELETE CASCADE,
        FOREIGN KEY (category_id) REFERENCES CATEGORIES(category_id),
        FOREIGN KEY (method_id) REFERENCES PAYMENT_METHODS(method_id)
    );

    CREATE TABLE IF NOT EXISTS BUDGETS (
        budget_id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        category_id INTEGER NOT NULL,
        month_year TEXT NOT NULL,
        limit_amount REAL NOT NULL CHECK (limit_amount > 0),
        UNIQUE (user_id, category_id, month_year),
        FOREIGN KEY (user_id) REFERENCES USERS(user_id) ON DELETE CASCADE,
        FOREIGN KEY (category_id) REFERENCES CATEGORIES(category_id)
    );

    CREATE TABLE IF NOT EXISTS BUDGET_ALERTS (
        alert_id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        category_id INTEGER NOT NULL,
        month_year TEXT NOT NULL,
        alert_message TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES USERS(user_id) ON DELETE CASCADE,
        FOREIGN KEY (category_id) REFERENCES CATEGORIES(category_id)
    );

    CREATE INDEX IF NOT EXISTS idx_expenses_date ON EXPENSES(expense_date);
    CREATE INDEX IF NOT EXISTS idx_expenses_category ON EXPENSES(category_id);

    -- Trigger for Budget Alerts
    CREATE TRIGGER IF NOT EXISTS trg_budget_exceeded
    AFTER INSERT ON EXPENSES
    BEGIN
        INSERT INTO BUDGET_ALERTS (user_id, category_id, month_year, alert_message)
        SELECT 
            b.user_id,
            b.category_id,
            b.month_year,
            'Budget exceeded for ' || c.category_name || ' in ' || b.month_year ||
            ' (Limit: ₹' || b.limit_amount || ')'
        FROM BUDGETS b
        JOIN CATEGORIES c ON b.category_id = c.category_id
        WHERE b.user_id = NEW.user_id
          AND b.category_id = NEW.category_id
          AND b.month_year = strftime('%Y-%m', NEW.expense_date)
          AND (
              SELECT SUM(e.amount)
              FROM EXPENSES e
              WHERE e.user_id = NEW.user_id
                AND e.category_id = NEW.category_id
                AND strftime('%Y-%m', e.expense_date) = b.month_year
          ) > b.limit_amount;
    END;

    -- View 1: Monthly Budget vs. Actual
    CREATE VIEW IF NOT EXISTS vw_monthly_budget_status AS
    SELECT 
        u.name AS user_name,
        b.month_year,
        c.category_name,
        b.limit_amount,
        COALESCE(SUM(e.amount), 0) AS total_spent,
        (b.limit_amount - COALESCE(SUM(e.amount), 0)) AS remaining_balance,
        CASE 
            WHEN COALESCE(SUM(e.amount), 0) > b.limit_amount THEN 'Over Budget'
            ELSE 'Within Budget'
        END AS status
    FROM BUDGETS b
    JOIN USERS u ON b.user_id = u.user_id
    JOIN CATEGORIES c ON b.category_id = c.category_id
    LEFT JOIN EXPENSES e 
        ON e.user_id = b.user_id 
        AND e.category_id = b.category_id 
        AND strftime('%Y-%m', e.expense_date) = b.month_year
    GROUP BY b.budget_id;

    -- View 2: Category Summary
    CREATE VIEW IF NOT EXISTS vw_category_summary AS
    SELECT 
        c.category_name,
        c.category_type,
        COUNT(e.expense_id) AS transaction_count,
        COALESCE(SUM(e.amount), 0) AS total_spent,
        ROUND(COALESCE(AVG(e.amount), 0), 2) AS avg_transaction
    FROM CATEGORIES c
    LEFT JOIN EXPENSES e ON c.category_id = e.category_id
    GROUP BY c.category_id;
    """)

    # Seed sample data only if USERS table is empty
    cur.execute("SELECT COUNT(*) FROM USERS;")
    if cur.fetchone()[0] == 0:
        cur.executescript("""
        INSERT INTO USERS (name, email, monthly_income) VALUES
        ('Aarav Sharma', 'aarav@example.com', 15000.00);

        INSERT INTO CATEGORIES (category_name, category_type) VALUES
        ('Food & Dining', 'Essential'),
        ('Transport', 'Essential'),
        ('Utilities & Recharge', 'Essential'),
        ('Education & Books', 'Essential'),
        ('Entertainment', 'Non-Essential'),
        ('Shopping', 'Non-Essential');

        INSERT INTO PAYMENT_METHODS (method_name) VALUES
        ('UPI'), ('Cash'), ('Debit Card'), ('Credit Card');

        INSERT INTO BUDGETS (user_id, category_id, month_year, limit_amount) VALUES
        (1, 1, '2026-11', 4000.00),
        (1, 2, '2026-11', 1500.00),
        (1, 3, '2026-11', 1000.00),
        (1, 4, '2026-11', 1500.00),
        (1, 5, '2026-11', 1000.00),
        (1, 6, '2026-11', 2000.00);

        INSERT INTO EXPENSES (user_id, category_id, method_id, amount, expense_date, description) VALUES
        (1, 1, 1, 180.00, '2026-11-02', 'Lunch - Biryani'),
        (1, 2, 1, 60.00,  '2026-11-02', 'Metro card recharge'),
        (1, 3, 1, 299.00, '2026-11-04', 'Mobile data pack'),
        (1, 4, 3, 650.00, '2026-11-06', 'DBMS textbook & notes'),
        (1, 1, 2, 95.00,  '2026-11-08', 'Evening snacks & tea'),
        (1, 5, 1, 450.00, '2026-11-10', 'Movie ticket'),
        (1, 2, 1, 140.00, '2026-11-12', 'Auto & bus fare'),
        (1, 6, 4, 1850.00,'2026-11-15', 'Running shoes'),
        (1, 1, 1, 320.00, '2026-11-18', 'Dinner with friends'),
        (1, 5, 1, 700.00, '2026-11-22', 'Weekend outing'),
        (1, 6, 3, 450.00, '2026-11-25', 'Backpack accessories');
        """)

    conn.commit()
    conn.close()


# -------------------- STREAMLIT UI --------------------
st.set_page_config(page_title="Daily Expenses Tracker & Analytics", layout="wide")
init_db()
conn = get_connection()

st.title("💰 Daily Expenses Tracker & DBMS Analytics")

# Navigation Tabs
tab1, tab2, tab3, tab4 = st.tabs([
    "📊 Analytics Dashboard",
    "➕ Add / Manage Expenses",
    "🎯 Monthly Budgets & Alerts",
    "🔍 SQL Insights"
])

# -------------------- TAB 1: ANALYTICS DASHBOARD --------------------
with tab1:
    total_spent = pd.read_sql_query("SELECT COALESCE(SUM(amount), 0) AS total FROM EXPENSES;", conn)["total"][0]
    tx_count = pd.read_sql_query("SELECT COUNT(*) AS cnt FROM EXPENSES;", conn)["cnt"][0]
    avg_tx = pd.read_sql_query("SELECT ROUND(COALESCE(AVG(amount), 0), 2) AS avg_amt FROM EXPENSES;", conn)["avg_amt"][0]
    alert_count = pd.read_sql_query("SELECT COUNT(*) AS cnt FROM BUDGET_ALERTS;", conn)["cnt"][0]

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Spent", f"₹{total_spent:,.2f}")
    col2.metric("Transactions", int(tx_count))
    col3.metric("Avg. Transaction", f"₹{avg_tx:,.2f}")
    col4.metric("Budget Alerts", int(alert_count))

    st.divider()

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Spending by Category (SQL View)")
        df_cat = pd.read_sql_query("SELECT category_name, total_spent FROM vw_category_summary;", conn)
        st.bar_chart(df_cat.set_index("category_name"))

    with c2:
        st.subheader("Daily Spending Trend")
        df_daily = pd.read_sql_query("""
            SELECT expense_date, SUM(amount) AS daily_total
            FROM EXPENSES
            GROUP BY expense_date
            ORDER BY expense_date;
        """, conn)
        if not df_daily.empty:
            st.line_chart(df_daily.set_index("expense_date"))

# -------------------- TAB 2: ADD / MANAGE EXPENSES --------------------
with tab2:
    st.subheader("Record a New Expense")
    categories = pd.read_sql_query("SELECT category_id, category_name FROM CATEGORIES;", conn)
    methods = pd.read_sql_query("SELECT method_id, method_name FROM PAYMENT_METHODS;", conn)

    with st.form("add_expense_form", clear_on_submit=True):
        col1, col2 = st.columns(2)
        cat_name = col1.selectbox("Category", categories["category_name"])
        method_name = col2.selectbox("Payment Method", methods["method_name"])
        amount = col1.number_input("Amount (₹)", min_value=1.0, step=10.0)
        exp_date = col2.date_input("Date", value=date.today())
        desc = st.text_input("Description", placeholder="e.g., Lunch, Bus ticket, Notebook")
        submitted = st.form_submit_button("Add Expense")

        if submitted:
            cat_id = int(categories.loc[categories["category_name"] == cat_name, "category_id"].values[0])
            method_id = int(methods.loc[methods["method_name"] == method_name, "method_id"].values[0])
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO EXPENSES (user_id, category_id, method_id, amount, expense_date, description)
                VALUES (1, ?, ?, ?, ?, ?);
            """, (cat_id, method_id, amount, str(exp_date), desc))
            conn.commit()
            st.success("Expense added! (Budget trigger checked automatically.)")
            st.rerun()

    st.subheader("Recent Transactions")
    df_exp = pd.read_sql_query("""
        SELECT e.expense_id AS ID, e.expense_date AS Date, c.category_name AS Category,
               p.method_name AS Method, e.amount AS Amount, e.description AS Description
        FROM EXPENSES e
        JOIN CATEGORIES c ON e.category_id = c.category_id
        JOIN PAYMENT_METHODS p ON e.method_id = p.method_id
        ORDER BY e.expense_date DESC, e.expense_id DESC;
    """, conn)
    st.dataframe(df_exp, use_container_width=True, hide_index=True)

    # Delete an expense
    if not df_exp.empty:
        del_id = st.number_input("Enter Expense ID to Delete", min_value=1, step=1)
        if st.button("Delete Expense"):
            cur = conn.cursor()
            cur.execute("DELETE FROM EXPENSES WHERE expense_id = ?;", (int(del_id),))
            conn.commit()
            st.warning(f"Deleted Expense ID {del_id} (if it existed).")
            st.rerun()

# -------------------- TAB 3: BUDGETS & ALERTS --------------------
with tab3:
    st.subheader("Monthly Budget Status (From SQL View: vw_monthly_budget_status)")
    df_budget = pd.read_sql_query("SELECT * FROM vw_monthly_budget_status;", conn)
    st.dataframe(df_budget, use_container_width=True, hide_index=True)

    st.subheader("🚨 Triggered Budget Alerts (From SQL Trigger: trg_budget_exceeded)")
    df_alerts = pd.read_sql_query("""
        SELECT alert_id, month_year, alert_message, created_at
        FROM BUDGET_ALERTS
        ORDER BY alert_id DESC;
    """, conn)
    if df_alerts.empty:
        st.info("No budget alerts triggered yet.")
    else:
        st.dataframe(df_alerts, use_container_width=True, hide_index=True)

# -------------------- TAB 4: SQL INSIGHTS --------------------
with tab4:
    st.subheader("1. Essential vs. Non-Essential Breakdown (JOIN + Aggregation)")
    df_type = pd.read_sql_query("""
        SELECT c.category_type AS Type,
               COUNT(e.expense_id) AS Transactions,
               SUM(e.amount) AS Total_Spent,
               ROUND(SUM(e.amount) * 100.0 / (SELECT SUM(amount) FROM EXPENSES), 2) AS Share_Percent
        FROM EXPENSES e
        JOIN CATEGORIES c ON e.category_id = c.category_id
        GROUP BY c.category_type;
    """, conn)
    st.dataframe(df_type, use_container_width=True, hide_index=True)

    st.subheader("2. Spending by Payment Method (JOIN + Aggregation)")
    df_method = pd.read_sql_query("""
        SELECT p.method_name AS Payment_Method,
               COUNT(e.expense_id) AS Usage_Count,
               SUM(e.amount) AS Total_Amount
        FROM EXPENSES e
        JOIN PAYMENT_METHODS p ON e.method_id = p.method_id
        GROUP BY p.method_name
        ORDER BY Total_Amount DESC;
    """, conn)
    st.dataframe(df_method, use_container_width=True, hide_index=True)

    st.subheader("3. High-Value / Impulse Expenses Above Average (Subquery)")
    df_high = pd.read_sql_query("""
        SELECT e.expense_date AS Date, c.category_name AS Category,
               e.description AS Description, e.amount AS Amount
        FROM EXPENSES e
        JOIN CATEGORIES c ON e.category_id = c.category_id
        WHERE e.amount > (SELECT AVG(amount) FROM EXPENSES)
        ORDER BY e.amount DESC;
    """, conn)
    st.dataframe(df_high, use_container_width=True, hide_index=True)

conn.close()
