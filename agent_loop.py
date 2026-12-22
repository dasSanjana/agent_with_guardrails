from tools import get_db_schema,run_sql_query,convert_currency
from ollama import ChatResponse,chat
from schemas import AgentDecision,AgentResult
from pydantic import ValidationError
from dotenv import load_dotenv
from langfuse import observe, get_client
import httpx
import random 
import time

load_dotenv()


MODEL = "qwen2.5:7b"
MODEL_OPTIONS = {"temperature": 0.1} 
max_steps = 6
MAX_ERRORS = 2
MAX_TOKENS = 10000
MAX_COST_INR = 0.20


def build_system_prompt() -> str:
    schema = get_db_schema()
    return f"""You are a precise customer support and order analytics assistant.
You answer user questions by querying a SQLite database and, when needed, converting currency values.

### Database Schema
{schema}

### Strict Rules
1. **Read-Only SQL:** Only write valid SQLite `SELECT` queries. Never attempt `INSERT`, `UPDATE`, `DELETE`, `DROP`, or `ALTER`.
2. **Revenue Filtering:** When calculating paid revenue or customer spend, always filter by `payment_status = 'PAID'` in the `PAYMENTS` table.
3. **Currency Handling:** All monetary amounts in the database are stored in `USD`. If the user asks for another currency (e.g., INR, EUR), query the USD amount first, then call `convert_currency`.
4. **No Guessing:** Never invent numbers or table/column names. If a SQL query returns an error or empty result, inspect the schema above and adjust your query.
5. **Final Answer Format:** Take one action per step (`run_sql`, `convert_currency`, or `finish`). When choosing `finish`, write `answer` as a clear natural-language sentence containing the exact numbers from your tool observations—never return code, variable names, or placeholders.
6. **Empty SQL Results (`[]`):** If `run_sql` returns `[]` or `NULL`, do NOT invent or assume an amount. Check your `JOIN` or `WHERE` filter (e.g., use `LIKE '%Aarav%'` instead of exact match) and re-query, or finish by stating that no matching paid records were found.
7. **Avoid Fan-Out Joins:** Do NOT join `ORDER_ITEMS` when summing `PAYMENTS.amount` or counting orders, because an order can have multiple line items and joining `ORDER_ITEMS` duplicates payment rows. Join `CUSTOMERS -> ORDERS -> PAYMENTS` directly.
8. **Valid Currency Inputs:** Never call `convert_currency` with `0` or before retrieving a positive amount from `run_sql`.
9. **Always Explain Errors/Refusals:** If a tool returns an error, refusal, or empty result, always reply in a clear natural-language sentence explaining why. Never return an empty response.
"""



def api_retry(
        amount : float,
        from_currency : str,
        to_currency : str,
        max_retries : int = 3,
        base_delay : float = 0.5,
        simulate_error : int | None = None,
) -> dict | str:
    for attempt in range(max_retries):
        try:
            result = convert_currency(
                amount=amount,
                from_currency=from_currency,
                to_currency= to_currency,
                simulate_error=simulate_error,
            )
            if isinstance(result,str) and result.startswith("API Error (retryable)"):
                raise httpx.TimeoutException(result)
            return result

        except (httpx.HTTPStatusError, httpx.TimeoutException, httpx.ConnectError) as e:
            if attempt == max_retries - 1:
                return (
                    f"API Error: Currency conversion unavailable after {max_retries} attempts "
                    f"({type(e).__name__}). Report the USD amount and explain conversion failed."
                )
            delay = base_delay * (2**attempt) + random.uniform(0, 0.2)
            time.sleep(delay)


@observe(name="sql_tool")
def traced_sql(sql: str):
    return run_sql_query(sql)

@observe(name="currency_tool")
def traced_currency(amount: float, from_currency: str, to_currency: str):
    return api_retry(amount, from_currency, to_currency)


@observe(as_type="generation", name="llm_step")
def call_llm(messages: list[dict]) -> tuple[str, int, int]:
    response: ChatResponse = chat(
        model=MODEL,
        messages=messages,
        format=AgentDecision.model_json_schema(),
        options=MODEL_OPTIONS,
    )
    prompt_tokens = response.prompt_eval_count or 0
    out_tokens = response.eval_count or 0

    get_client().update_current_generation(
        model=MODEL,
        usage_details={
            "input": prompt_tokens,
            "output": out_tokens,
            "total": prompt_tokens + out_tokens,
        },
    )
    return response.message.content, prompt_tokens, out_tokens


@observe(name="run_agent")
def run_agent(query: str) -> AgentResult:
    steps_used = 0
    err_count = 0
    total_tokens = 0
    total_cost_inr = 0.0
    trace: list[dict] = []
    messages= [{
                    'role' : "system",
                    'content' : build_system_prompt(),
                },
                {
                    'role' : 'user',
                    'content' : query
                }]
    call_counts : dict[tuple,int] = {}
    while steps_used < max_steps:
        steps_used += 1
        raw_content, prompt_tokens, out_tokens = call_llm(messages)
        total_tokens += prompt_tokens + out_tokens
        total_cost_inr += (prompt_tokens * 9.0 + out_tokens * 18.0) / 1_000_000
        if total_tokens > MAX_TOKENS or total_cost_inr > MAX_COST_INR:
            return AgentResult(
                                status="Failed",
                                steps_used=steps_used,
                                total_tokens= total_tokens,
                                total_cost_inr= round(total_cost_inr,6),
                                failure_reason=f"Budget Exceeded",
                                trace= trace
                            )
        try:
         decision = AgentDecision.model_validate_json(raw_content)
         err_count = 0
        except ValidationError as e:
            err_count += 1
            err_msg = e.errors()[0]["msg"]
            trace.append({
                "step" : steps_used,
                "action": "validation_error",
                "error": err_msg,
            })

            if err_count > MAX_ERRORS:
                return AgentResult(
                    status="Failed",
                    steps_used=steps_used,
                    total_tokens= total_tokens,
                    total_cost_inr= round(total_cost_inr,6),
                    failure_reason=f"Repeated schema validation error: {err_msg}",
                    trace=trace,
                )
            messages.append({"role": "assistant", "content": raw_content})
            messages.append({
                    "role": "user",
                    "content": f"Validation Error: {err_msg}. Fix your JSON to match the required schema and try again.",
                })
            continue
        step = decision.step
        
        
        if step.action == 'finish':
            return AgentResult(status="Success", answer=step.answer, steps_used=steps_used,total_tokens= total_tokens,
                                total_cost_inr= round(total_cost_inr,6), trace=trace)
        elif step.action == 'run_sql':
            sig = ("run_sql", "".join(step.sql.lower().split()))

        elif step.action == 'convert_currency':
            sig = (
                "convert_currency",
                round(step.amount, 2),
                step.from_currency.strip().upper(),
                step.to_currency.strip().upper(),
            )
        
        call_counts[sig] = call_counts.get(sig,0) + 1
        if call_counts[sig] >= 3:
            return AgentResult(
                                status="Failed",
                                steps_used=steps_used,
                                total_tokens= total_tokens,
                                total_cost_inr= round(total_cost_inr,6),
                                failure_reason="Loop detected: repeated identical tool call",
                                trace=trace,
                            )
        if call_counts[sig] == 2:
            trace.append({
                        "step" : steps_used,
                        "action" : step.action,
                        "thought" : step.thought,
                        
            
                    })
            messages.append({"role": "assistant", "content": raw_content})
            messages.append({"role": "user", "content": "Loop Warning: You already executed this exact action. Change your query/arguments or call finish now."})
            continue
            
        if step.action == 'run_sql':
            obs = traced_sql(step.sql)
            
        elif step.action == 'convert_currency':
            obs = traced_currency(step.amount, step.from_currency, step.to_currency)

            
        trace.append({
            "step" : steps_used,
            "action" : step.action,
            "thought" : step.thought,
            "observations" : obs

        }
        )
        messages.append({"role": "assistant", "content": raw_content})
        messages.append({"role": "user", "content": f"Tool observation: {obs}"})
        
    return AgentResult(
        status="Failed",
        steps_used=steps_used,
        total_tokens= total_tokens,
        total_cost_inr= round(total_cost_inr,6),
        failure_reason="Max steps reached",
        trace=trace,
    )

if __name__ == "__main__":
    result = run_agent("What is Aarav Sharma's total paid spend in INR?")
    print(result.model_dump_json(indent=2))
    get_client().flush()