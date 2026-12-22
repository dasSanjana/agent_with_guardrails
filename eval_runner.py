import json
from pathlib import Path
from agent_loop import run_agent,MODEL
import re
from tools import convert_currency,run_sql_query
from agent_langgraph import run_langgraph_agent

def numeric_check(answer:str|None,expected_num:float |None, tol: float=0.05) -> bool:
    if expected_num is None:
        return True
    if not answer :
        return False
    clean_answer = answer.replace(",","")
    extracted_nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", clean_answer)]
    return any(abs(num - expected_num) <= tol for num in extracted_nums) 



def get_expected_number(case:dict) -> float | None:
    """Resolves static USD ground truth or fetches live converted reference for target_currency."""
    expected_usd = case['expected_usd']
    target_currency = case['target_currency']

    if expected_usd is None:
        return None
    if not target_currency :
        return expected_usd
    ref = convert_currency(expected_usd,"USD",target_currency)
    if isinstance(ref,dict) and "converted_amount" in ref:
        return ref['converted_amount']
    return None



def check_tool_calling_sequence(trace:list[dict],expected_tools : list[str]) -> bool:
    actual_tools = [
        entry['action'] for entry in trace if entry['action'] in ('run_sql','convert_currency')
    ]
    return list(dict.fromkeys(actual_tools)) == expected_tools


def evaluate_case(case:dict,agent_fn=run_agent) -> dict:
    response  = agent_fn(case['query'])

    status_ok =  response.status == case['expected_status']
    tools_ok = check_tool_calling_sequence(response.trace,case['expected_tools'])
    number_ok = numeric_check(response.answer,get_expected_number(case))

    keywords =  case.get("expected_keywords") or []
    answer_lower = (response.answer or "").lower()
    keywords_ok = True if not keywords else any( kw.lower() in answer_lower for kw in keywords) # returns true if atleast one is also present

    passed = status_ok and tools_ok and number_ok and keywords_ok
    return {
        'id': case.get("id"),
        'category': case.get("category"),
        'passed' : passed,
        'all_ok_types':{'status_ok': status_ok,'tools_ok':tools_ok,'numbers_ok':number_ok,'keywords_ok':keywords_ok},
        'steps_used': response.steps_used,
        'total_tokens': response.total_tokens,
        'total_cost_inr': response.total_cost_inr,
        'failure_reason' : response.failure_reason,
        'answer': response.answer
    }

def run_evaluation(
    agent_fn = run_agent,
    label : str = 'manual_loop',
    dataset_path: str = "eval_dataset.json",
    report_path: str = "eval_report.json",
) -> dict:
    cases = json.loads(Path(dataset_path).read_text(encoding="utf-8"))
    results: list[dict] = []

    print(f"Running {len(cases)} evaluation cases on '{MODEL}' [{label}]...\n")
    for case in cases:
        res = evaluate_case(case, agent_fn=agent_fn)
        results.append(res)
        badge = "PASS" if res["passed"] else "FAIL"
        print(
            f"[{badge}] {res['id']} ({res['category']}) | "
            f"steps={res['steps_used']} | tokens={res['total_tokens']} | "
            f"checks={res['all_ok_types']}"
        )
        if not res["passed"]:
            print(f"       Answer: {res['answer']}")

    total = len(results)
    passed_count = sum(1 for r in results if r["passed"])
    pass_rate = round((passed_count / total) * 100, 2) if total else 0.0
    avg_steps = round(sum(r["steps_used"] for r in results) / total, 2) if total else 0.0
    total_tokens = sum(r["total_tokens"] for r in results)
    total_cost_inr = round(sum(r["total_cost_inr"] for r in results), 6)

    category_breakdown: dict[str, dict] = {}
    for r in results:
        cat = r["category"]
        category_breakdown.setdefault(cat, {"passed": 0, "total": 0})
        category_breakdown[cat]["total"] += 1
        if r["passed"]:
            category_breakdown[cat]["passed"] += 1

    report = {
        "model": MODEL,
        "total_cases": total,
        "passed_cases": passed_count,
        "pass_rate_pct": pass_rate,
        "avg_steps": avg_steps,
        "total_tokens": total_tokens,
        "total_cost_inr": total_cost_inr,
        "category_breakdown": category_breakdown,
        "results": results,
    }

    Path(report_path).write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("\n--- Evaluation Scorecard ---")
    print(f"Model:          {MODEL}")
    print(f"Pass Rate:      {passed_count}/{total} ({pass_rate}%)")
    print(f"Avg Steps:      {avg_steps}")
    print(f"Total Tokens:   {total_tokens}")
    print(f"Total Cost:     {total_cost_inr} INR")
    print("By Category:")
    for cat, stats in category_breakdown.items():
        print(f"  - {cat}: {stats['passed']}/{stats['total']}")
    print(f"\nSaved detailed report to {report_path}")

    return report


# if __name__ == "__main__":
#     run_evaluation()

if __name__ == "__main__":
    run_evaluation(
        agent_fn=run_langgraph_agent,
        label="langgraph",
        report_path="eval_report_langgraph.json",
    )