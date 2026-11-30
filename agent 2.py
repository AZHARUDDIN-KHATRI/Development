import os
import subprocess
import tempfile
from typing import TypedDict, List, Literal
from pydantic import BaseModel, Field

import chromadb
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_community.tools.tavily_search import TavilySearchResults
from langchain_core.messages import HumanMessage
from langgraph.graph import StateGraph, START, END

# --- 1. LONG-TERM VECTOR MEMORY ---
chroma_client = chromadb.PersistentClient(path="./agent_memory")
memory_collection = chroma_client.get_or_create_collection(name="episodic_memory")

def save_memory(fact: str):
    doc_id = f"mem_{memory_collection.count() + 1}"
    memory_collection.add(documents=[fact], ids=[doc_id])

def recall_memory(query: str, n_results: int = 3) -> str:
    if memory_collection.count() == 0:
        return "No prior memories found."
    results = memory_collection.query(query_texts=[query], n_results=min(n_results, memory_collection.count()))
    return "\n".join(results["documents"][0])

# --- 2. SANDBOXED PYTHON INTERPRETER ---
def run_python_code(code: str) -> str:
    """Executes Python code in a temporary isolated subprocess."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as tmp:
        tmp.write(code)
        tmp_path = tmp.name
    try:
        result = subprocess.run(
            ["python", tmp_path],
            capture_output=True,
            text=True,
            timeout=15
        )
        output = result.stdout if result.returncode == 0 else result.stderr
        return output.strip() or "Code executed successfully with no stdout."
    except Exception as e:
        return f"Execution error: {str(e)}"
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

# --- 3. AGENT STATE & STRUCTURED OUTPUTS ---
class AgentState(TypedDict):
    goal: str
    memories: str
    plan: List[str]
    current_step: int
    execution_logs: List[str]
    critique: str
    is_complete: bool
    final_answer: str

class PlanSchema(BaseModel):
    steps: List[str] = Field(description="Ordered list of concrete steps to achieve the goal.")

class ActionSchema(BaseModel):
    tool: Literal["web_search", "python_exec", "reason_only"]
    tool_input: str = Field(description="Search query, raw Python script, or reasoning notes.")

class CritiqueSchema(BaseModel):
    is_satisfactory: bool
    feedback: str
    final_response: str = Field(description="Final synthesized answer if satisfactory, else empty.")

# --- 4. COGNITIVE ENGINE (LLM) ---
llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash", temperature=0.2)
search_tool = TavilySearchResults(max_results=3)

# --- 5. GRAPH NODES ---
def memory_retrieval_node(state: AgentState):
    print("\n[1. MEMORY] Recalling relevant context...")
    past_context = recall_memory(state["goal"])
    return {"memories": past_context, "execution_logs": [], "current_step": 0}

def planner_node(state: AgentState):
    print("[2. PLANNER] Decomposing goal into steps...")
    planner = llm.with_structured_output(PlanSchema)
    prompt = f"""Goal: {state['goal']}
Past Memories: {state['memories']}
Previous Critique (if replanning): {state.get('critique', 'None')}

Break this goal down into 2 to 4 concrete, actionable steps."""
    result = planner.invoke([HumanMessage(content=prompt)])
    for i, step in enumerate(result.steps, 1):
        print(f"   Step {i}: {step}")
    return {"plan": result.steps, "current_step": 0}

def executor_node(state: AgentState):
    step_idx = state["current_step"]
    current_task = state["plan"][step_idx]
    print(f"\n[3. EXECUTOR] Running Step {step_idx + 1}: {current_task}")

    actor = llm.with_structured_output(ActionSchema)
    prompt = f"""Goal: {state['goal']}
Current Step: {current_task}
Prior Logs: {state['execution_logs']}

Choose a tool to execute this step:
- 'web_search': fetch real-time facts from the web.
- 'python_exec': run Python code for math, data analysis, or file generation.
- 'reason_only': synthesize information without external tools."""

    decision = actor.invoke([HumanMessage(content=prompt)])
    
    if decision.tool == "web_search":
        print(f"   -> Searching web for: {decision.tool_input}")
        obs = search_tool.invoke({"query": decision.tool_input})
    elif decision.tool == "python_exec":
        print(f"   -> Executing Python script...")
        obs = run_python_code(decision.tool_input)
    else:
        print(f"   -> Reasoning internally...")
        obs = llm.invoke([HumanMessage(content=f"Complete this step: {current_task}\nContext: {state['execution_logs']}")]).content

    updated_logs = state["execution_logs"] + [f"Step {step_idx + 1} ({decision.tool}): {str(obs)[:1000]}"]
    return {"execution_logs": updated_logs, "current_step": step_idx + 1}

def critic_node(state: AgentState):
    print("\n[4. CRITIC] Evaluating execution results...")
    critic = llm.with_structured_output(CritiqueSchema)
    prompt = f"""Goal: {state['goal']}
Execution Logs:
{chr(10).join(state['execution_logs'])}

Evaluate whether the goal has been thoroughly and accurately satisfied.
If accurate, set is_satisfactory=True and write a comprehensive final_response.
If missing data or errors occurred, set is_satisfactory=False and explain what needs fixing."""

    review = critic.invoke([HumanMessage(content=prompt)])
    
    if review.is_satisfactory:
        save_memory(f"Goal: {state['goal']} | Outcome: {review.final_response[:300]}")
        print("   -> Approved! Saved outcome to long-term memory.")
    else:
        print(f"   -> Rejected. Feedback: {review.feedback}")

    return {
        "is_complete": review.is_satisfactory,
        "critique": review.feedback,
        "final_answer": review.final_response
    }

# --- 6. ROUTING LOGIC ---
def should_continue_execution(state: AgentState) -> Literal["executor", "critic"]:
    if state["current_step"] < len(state["plan"]):
        return "executor"
    return "critic"

def should_replan(state: AgentState) -> Literal["planner", "__end__"]:
    if state["is_complete"]:
        return "__end__"
    return "planner"

# --- 7. COMPILE GRAPH ---
builder = StateGraph(AgentState)
builder.add_node("memory", memory_retrieval_node)
builder.add_node("planner", planner_node)
builder.add_node("executor", executor_node)
builder.add_node("critic", critic_node)

builder.add_edge(START, "memory")
builder.add_edge("memory", "planner")
builder.add_edge("planner", "executor")
builder.add_conditional_edges("executor", should_continue_execution)
builder.add_conditional_edges("critic", should_replan)

agi_agent = builder.compile()

# --- 8. RUN AUTONOMOUS LOOP ---
if __name__ == "__main__":
    user_goal = input("Enter a complex goal for the agent: ")
    final_state = agi_agent.invoke({"goal": user_goal})
    print("\n================ FINAL OUTPUT ================\n")
    print(final_state["final_answer"])
