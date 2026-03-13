import sqlite3

conn = sqlite3.connect('oficina.db')
c = conn.cursor()

# Check tables
c.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = c.fetchall()
print("Tables in database:")
for table in tables:
    print(f"  - {table[0]}")

# Check if produtos table exists and has data
try:
    c.execute("SELECT COUNT(*) FROM produtos")
    count = c.fetchone()[0]
    print(f"\nProdutos table: {count} records")
except Exception as e:
    print(f"\nError checking produtos: {e}")

# Check if vendas table exists
try:
    c.execute("SELECT COUNT(*) FROM vendas")
    count = c.fetchone()[0]
    print(f"Vendas table: {count} records")
except Exception as e:
    print(f"Error checking vendas: {e}")

conn.close()
