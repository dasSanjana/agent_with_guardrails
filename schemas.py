from pydantic import BaseModel,Field,ValidationError
from typing import Literal,Union,Annotated,TypedDict
from langchain.messages import AnyMessage
from langgraph.graph.message import add_messages

class RunSql(BaseModel):
    action : Literal["run_sql"]
    thought : str
    sql : str

class ConvertCurrency(BaseModel):
    action : Literal["convert_currency"]
    thought : str
    amount : float = Field(gt = 0) # guardrail: rejects the value if negative or zero
    from_currency : str = Field(min_length=3, max_length=3)
    to_currency : str = Field(min_length=3, max_length=3)

class FinishAction(BaseModel):
    action : Literal['finish']
    thought : str
    answer : str

class AgentDecision(BaseModel):
    step : Annotated[Union[RunSql,ConvertCurrency,FinishAction],
                     Field(discriminator = 'action')] # type: ignore

class AgentResult(BaseModel):
    '''every run ends in a predictable structure for eval_runner.py and Langfuse'''
    status : Literal['Success','Partial','Failed']
    answer : str | None = None
    steps_used : int
    total_tokens : int = 0
    total_cost_inr : float = 0.0
    failure_reason: str | None = None
    trace : list[dict] = Field(default_factory=list)

class AgentState(TypedDict):
    messages : Annotated[list[AnyMessage],add_messages]
    steps_used: int
    total_tokens: int
    total_cost_inr: float
    call_counts: dict[str, int] 
    failure_reason: str | None

# if __name__ == "__main__":
#     # 1. Valid SQL action JSON (what Ollama will return)
#     valid_json = """
#     {
#         "step": {
#             "action": "run_sql",
#             "thought": "Query Aarav Sharma's total paid orders in USD.",
#             "sql": "SELECT SUM(amount) AS total FROM PAYMENTS WHERE payment_status = 'PAID'"
#         }
#     }
#     """
#     decision = AgentDecision.model_validate_json(valid_json)
#     # print("Valid parsed action:", decision.step.action, "->", decision.step.sql)
#     print(decision)