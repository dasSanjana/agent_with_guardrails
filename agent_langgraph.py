from langchain_core.tools import tool
from langchain_ollama import ChatOllama
from tools import run_sql_query
from agent_loop import api_retry, max_steps, MAX_TOKENS, MAX_COST_INR,run_agent
from schemas import AgentState,AgentResult
from langchain.messages import SystemMessage,ToolMessage,AIMessage,HumanMessage
from langgraph.graph import StateGraph,START,END
from agent_loop import build_system_prompt
from langfuse import observe,get_client
from langfuse.langchain import CallbackHandler



model = ChatOllama(model="qwen2.5:7b",temperature=0)

@tool
def sql_tool(sql: str) -> str:
    """Execute a read-only SQLite SELECT query against the customer order database.
    For questions about 'paid', 'spend', or 'revenue', you MUST filter by p.payment_status = 'PAID'."""
    return str(run_sql_query(sql))

@tool
def currency_tool(amount: float, from_currency: str, to_currency: str) -> str:
   '''Convert a monetary amount from one currency (e.g., USD) to another (e.g., INR, EUR).'''
   return str(api_retry(amount,from_currency,to_currency))

TOOLS_BY_NAME = {
    "sql_tool": sql_tool,
    "currency_tool": currency_tool,}

TOOLS_MAP = {'sql_tool' : "run_sql",
             'currency_tool' : "convert_currency"}
llm_with_tools = model.bind_tools([sql_tool, currency_tool])

def agent_node(state:AgentState):
    steps_taken = state["steps_used"] +1
    
    response = llm_with_tools.invoke(state["messages"])
    if not response.tool_calls and not (response.content or "").strip():
        response = model.invoke(
            state["messages"]
            + [
                HumanMessage(
                    content="Respond in one clear sentence. If any tool returned an error, failure, or refusal, explicitly state that it failed or could not be completed alongside any valid result you did retrieve."
                )
            ]
        )


    usage = response.usage_metadata or {}
    input_tokens = usage.get("input_tokens",0)
    output_tokens = usage.get("output_tokens", 0)

    total_tokens = state["total_tokens"] + input_tokens + output_tokens
    total_cost_inr = state["total_cost_inr"] + (input_tokens * 9.0 + output_tokens * 18.0) / 1_000_000

    failure_reason = None
    if steps_taken > max_steps:
        failure_reason = "Max steps reached"
    elif total_tokens > MAX_TOKENS or total_cost_inr > MAX_COST_INR :
        failure_reason = "Budget Exceeded"
    
    return {
        "messages": [response],
        "steps_used": steps_taken,
        "total_tokens": total_tokens,
        "total_cost_inr": round(total_cost_inr, 6),
        "failure_reason": failure_reason,
    }

def tools_node(state:AgentState):
    last_message = state["messages"][-1]
    call_counts = dict(state.get("call_counts") or {})
    tool_messages : list[ToolMessage] = []
    
    for tc in last_message.tool_calls:
        name = tc["name"]
        args = tc["args"]
        call_id = tc["id"]

        if name == 'sql_tool':
            sig = f"sql_tool:{''.join(args['sql'].lower().split())}"
        elif name == "currency_tool":
            sig = (
                f"currency_tool:{round(float(args['amount']), 2)}:"
                f"{args['from_currency'].strip().upper()}:{args['to_currency'].strip().upper()}")
        else:
            sig = f"{name}:{args}"
        call_counts[sig] = call_counts.get(sig,0) + 1
        if call_counts[sig] >= 3:
            return {
                'messages' : tool_messages,
                'call_counts': call_counts,
                "failure_reason": "Loop detected: repeated identical tool call"
            }

        if call_counts[sig] == 2:
            tool_messages.append(
                ToolMessage(
                    content="Loop Warning: You already executed this exact action. Change your query/arguments or provide your final answer now.",
                    tool_call_id=call_id,
                )
            )
            continue
        tool_fn = TOOLS_BY_NAME[name]
        obs = tool_fn.invoke(args)
        tool_messages.append(ToolMessage(content=str(obs),tool_call_id = call_id))

    return {
        "messages": tool_messages,
        "call_counts": call_counts,
        "failure_reason": None,
    }



def route_after_agent(state : AgentState) -> str:
    if state.get('failure_reason'):
        return END
    last_message = state['messages'][-1]
    if getattr(last_message,'tool_calls',None):
        return 'tools'
    return END

def route_after_loop(state : AgentState) -> str :
    if state.get('failure_reason'):
        return END
    return 'agent'


workflow = StateGraph(AgentState)
workflow.add_node('agent',agent_node)
workflow.add_node('tools',tools_node)
workflow.add_edge(START,'agent')
workflow.add_conditional_edges('agent',route_after_agent,{'tools':'tools',END:END})
workflow.add_conditional_edges('tools',route_after_loop,{'agent':'agent',END:END})
app = workflow.compile()


def run_langgraph_agent(query:str) -> AgentResult:
    langfuse_handler = CallbackHandler()
    initial_state : AgentState = {
        'messages' : [
            SystemMessage(content= build_system_prompt()),
            HumanMessage(content= query),
        ],
        'steps_used' : 0,
        'total_tokens' : 0,
        'total_cost_inr' : 0.0,
        'call_counts' : {},
        'failure_reason' : None,
    }
    trace :list[dict] = []
    final_state = app.invoke(initial_state, config={"callbacks": [langfuse_handler]})
    for message in final_state['messages']:
        if isinstance(message,AIMessage) and message.tool_calls:
            for msg in message.tool_calls:
                mapped_value = TOOLS_MAP.get(msg['name'],msg['name'])
                trace.append({'action': mapped_value,'args' : msg['args']})
    failure_reason = final_state.get("failure_reason")
    last_msg = final_state['messages'][-1]
    answer = last_msg.content if (not failure_reason and isinstance(last_msg,AIMessage)) else None

    return  AgentResult(
        status= 'Success' if not failure_reason else 'Failed',
        answer= answer,
        steps_used=final_state["steps_used"],
        total_tokens=final_state["total_tokens"],
        total_cost_inr=final_state["total_cost_inr"],
        failure_reason=failure_reason,
        trace=trace,
    )
    
if __name__ == "__main__":
    res = run_langgraph_agent("What is Aarav Sharma's total paid spend in INR?")
    print(res.model_dump_json(indent=2))
    get_client().flush()
