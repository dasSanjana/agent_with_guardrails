import sqlite3

DB_PATH = "customer.db"


def seed_database() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys = ON;")

        # 1. Schema Definitions
        cur.execute("""
            CREATE TABLE IF NOT EXISTS CUSTOMERS (
                customer_id VARCHAR(10) PRIMARY KEY,
                name        VARCHAR(50) NOT NULL,
                email       VARCHAR(100) UNIQUE,
                city        VARCHAR(50),
                created_at  TIMESTAMP
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS PRODUCTS (
                product_id   VARCHAR(10) PRIMARY KEY,
                product_name VARCHAR(50) NOT NULL,
                category     VARCHAR(50),
                price        NUMERIC(10, 2),
                stock        INT
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS ORDERS (
                order_id    VARCHAR(10) PRIMARY KEY,
                customer_id VARCHAR(10),
                order_date  DATE,
                status      VARCHAR(20),
                FOREIGN KEY (customer_id) REFERENCES CUSTOMERS(customer_id)
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS ORDER_ITEMS (
                order_item_id VARCHAR(10) PRIMARY KEY,
                order_id      VARCHAR(10),
                product_id    VARCHAR(10),
                quantity      INT,
                unit_price    NUMERIC(10, 2),
                FOREIGN KEY (order_id) REFERENCES ORDERS(order_id),
                FOREIGN KEY (product_id) REFERENCES PRODUCTS(product_id)
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS PAYMENTS (
                payment_id     VARCHAR(10) PRIMARY KEY,
                order_id       VARCHAR(10),
                payment_date   DATE,
                payment_status VARCHAR(20),
                amount         NUMERIC(10, 2),
                FOREIGN KEY (order_id) REFERENCES ORDERS(order_id)
            )
        """)

        # 2. Seed Data
        customers = [
            ("CUST-001", "Aarav Sharma", "aarav.sharma@example.com", "Bengaluru", "2026-01-12 10:15:00"),
            ("CUST-002", "Diya Nair", "diya.nair@example.com", "Mumbai", "2026-02-03 14:30:00"),
            ("CUST-003", "Rohan Verma", "rohan.verma@example.com", "Delhi", "2026-03-19 09:45:00"),
            ("CUST-004", "Meera Iyer", "meera.iyer@example.com", "Bengaluru", "2026-04-22 18:10:00"),
            ("CUST-005", "Kabir Menon", "kabir.menon@example.com", "Hyderabad", "2026-05-11 11:20:00"),
            ("CUST-006", "Ananya Das", "ananya.das@example.com", "Pune", "2026-06-08 16:05:00"),
        ]

        products = [
            ("PROD-101", "Mechanical Keyboard", "Electronics", 89.99, 25),
            ("PROD-102", "Noise-Cancelling Headphones", "Electronics", 199.50, 12),
            ("PROD-103", "Ergonomic Laptop Stand", "Accessories", 45.00, 40),
            ("PROD-104", "USB-C Docking Station", "Electronics", 129.00, 8),
            ("PROD-105", "Desk Mat XL", "Accessories", 24.99, 60),
            ("PROD-106", "4K Webcam", "Electronics", 149.99, 0),  # Out of stock edge case
        ]

        orders = [
            ("ORD-5001", "CUST-001", "2026-08-01", "DELIVERED"),
            ("ORD-5002", "CUST-001", "2026-09-14", "DELIVERED"),
            ("ORD-5003", "CUST-002", "2026-09-20", "SHIPPED"),
            ("ORD-5004", "CUST-003", "2026-10-05", "CANCELLED"),
            ("ORD-5005", "CUST-004", "2026-10-18", "DELIVERED"),
            ("ORD-5006", "CUST-005", "2026-11-02", "PENDING"),
            ("ORD-5007", "CUST-002", "2026-11-15", "DELIVERED"),
            ("ORD-5008", "CUST-006", "2026-11-28", "DELIVERED"),
        ]

        order_items = [
            ("ITEM-01", "ORD-5001", "PROD-101", 1, 89.99),
            ("ITEM-02", "ORD-5001", "PROD-105", 2, 24.99),
            ("ITEM-03", "ORD-5002", "PROD-102", 1, 199.50),
            ("ITEM-04", "ORD-5003", "PROD-104", 1, 129.00),
            ("ITEM-05", "ORD-5003", "PROD-103", 1, 45.00),
            ("ITEM-06", "ORD-5004", "PROD-106", 1, 149.99),
            ("ITEM-07", "ORD-5005", "PROD-101", 2, 89.99),
            ("ITEM-08", "ORD-5006", "PROD-102", 1, 199.50),
            ("ITEM-09", "ORD-5007", "PROD-103", 3, 45.00),
            ("ITEM-10", "ORD-5008", "PROD-104", 1, 129.00),
            ("ITEM-11", "ORD-5008", "PROD-105", 1, 24.99),
        ]

        payments = [
            ("PAY-901", "ORD-5001", "2026-08-01", "PAID", 139.97),
            ("PAY-902", "ORD-5002", "2026-09-14", "PAID", 199.50),
            ("PAY-903", "ORD-5003", "2026-09-20", "PAID", 174.00),
            ("PAY-904", "ORD-5004", "2026-10-05", "REFUNDED", 149.99),
            ("PAY-905", "ORD-5005", "2026-10-18", "PAID", 179.98),
            ("PAY-906", "ORD-5006", "2026-11-02", "FAILED", 199.50),  # Failed payment edge case
            ("PAY-907", "ORD-5007", "2026-11-15", "PAID", 135.00),
            ("PAY-908", "ORD-5008", "2026-11-28", "PAID", 153.99),
        ]

        cur.executemany("INSERT OR IGNORE INTO CUSTOMERS VALUES (?, ?, ?, ?, ?)", customers)
        cur.executemany("INSERT OR IGNORE INTO PRODUCTS VALUES (?, ?, ?, ?, ?)", products)
        cur.executemany("INSERT OR IGNORE INTO ORDERS VALUES (?, ?, ?, ?)", orders)
        cur.executemany("INSERT OR IGNORE INTO ORDER_ITEMS VALUES (?, ?, ?, ?, ?)", order_items)
        cur.executemany("INSERT OR IGNORE INTO PAYMENTS VALUES (?, ?, ?, ?, ?)", payments)

        conn.commit()
    print(f"Database '{DB_PATH}' seeded successfully.")


if __name__ == "__main__":
    seed_database()