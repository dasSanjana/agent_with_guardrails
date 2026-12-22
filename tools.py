import sqlite3
import sqlglot
import httpx
from sqlglot import exp
from sqlglot.errors import ParseError
from pathlib import Path


DB_PATH = Path(__file__).parent / "customer.db"
API_URL = "https://api.frankfurter.dev/v2/rate"
def get_db_schema() -> str:
    '''context injection for the LLM's system prompt'''
    uri = f"file:{DB_PATH.as_posix()}?mode=ro"
    lines: list[str] = []

    with sqlite3.connect(uri, uri=True) as conn:
        cur = conn.cursor()
        cur.execute("""
            SELECT name FROM sqlite_schema
            WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
        """)
        tables = cur.fetchall()

        for (table_name,) in tables:
            cur.execute(f"PRAGMA table_info({table_name})")
            columns = cur.fetchall()
            lines.append(f"Table: {table_name}")
            for col in columns:
                lines.append(f"  - {col[1]} ({col[2]})")
            lines.append("")

    return "\n".join(lines).strip()

def run_sql_query(sql : str):
    uri = f"file:{DB_PATH.as_posix()}?mode=ro"
        
    try:
        parsed_sql = sqlglot.parse_one(sql,read = "sqlite")
    except ParseError as e:
        return f"SQL Parse Error: {e}"
    if not isinstance(parsed_sql, exp.Select):
        return f"Security Error: Only select queries are allowed."
    limit_node = parsed_sql.args.get("limit")
    if not limit_node or int(limit_node.expression.this) > 50:
        parsed_sql = parsed_sql.limit(50)
    query = parsed_sql.sql(dialect="sqlite")
    try:
        with sqlite3.connect(uri, uri=True, timeout=3.0) as conn:
            cur = conn.cursor()
            cur.execute(query)
            columns = [desc[0] for desc in cur.description]
            return [dict(zip(columns, row)) for row in cur.fetchall()]
    except sqlite3.Error as e:
        return f"SQL Execution Error: {e}"
    
  
def convert_currency(amount:float,from_currency: str ,to_currency : str,simulate_error : int|None = None) -> dict | str:
    base = from_currency.strip().upper()
    quote = to_currency.strip().upper()
    if simulate_error is not None:
        req = httpx.Request("GET", f"{API_URL}/{base}/{quote}")
        resp = httpx.Response(status_code=simulate_error, request=req)
        raise httpx.HTTPStatusError(
            f"Simulated HTTP {simulate_error}", request=req, response=resp
        )
    if base == quote:
        return {
            "original_amount": amount,
            "from": base,
            "to": quote,
            "converted_amount": round(amount, 2),
        }
    
    try: 
     response = httpx.get(f"{API_URL}/{base}/{quote}",timeout=3.0)
     response.raise_for_status()
     data = response.json()
     converted = round(amount * data['rate'],2)
     return {
            "original_amount": amount,
            "from": base,
            "to": quote,
            "rate": data["rate"],
            "converted_amount": converted}
    except httpx.TimeoutException:
        return "API Error (retryable): Request timed out after 3.0s."
    except httpx.HTTPStatusError as e:
        status = e.response.status_code
        if status in (429, 500, 502, 503, 504):
            raise  # Let Task 12's exponential backoff retry loop catch transient errors
        return f"API Error (non-retryable HTTP {status}): Invalid currency pair {base}->{quote}."





# print(get_db_schema())
# print(run_sql_query("SELECT order_id from ORDERS"))
# print(convert_currency(139.97, "USD", "INR"))