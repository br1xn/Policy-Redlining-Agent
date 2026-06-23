import os
from typing import Literal
from dotenv import load_dotenv

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq

from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.output_parsers import PydanticOutputParser
from langgraph.graph import StateGraph, END
from pydantic import BaseModel, Field
from app.state import RedlineState, ClauseRedline

load_dotenv()


# Initialize AI models
gemini_model = ChatGoogleGenerativeAI(
    model="gemini-2.0-flash",
    google_api_key=os.getenv("GEMINI_API_KEY"),
    temperature=0.0,
    max_retries=0
)

# High TPM resilience from image_8a8206.png
groq_scout_model = ChatGroq(
    model="meta-llama/llama-4-scout-17b-16e-instruct", 
    api_key=os.getenv("GROQ_API_KEY"),
    temperature=0.0
)

# High reasoning for complex editing from image_8a8206.png
groq_reasoning_model = ChatGroq(
    model="llama-3.3-70b-versatile",
    api_key=os.getenv("GROQ_API_KEY"),
    temperature=0.0
)

# Creating resilient cascading chains
scout_llm = gemini_model.with_fallbacks([groq_scout_model])
drafter_critic_llm = gemini_model.with_fallbacks([groq_reasoning_model])

# Define a strict structural output schema for the Scout Agent using Pydantic
class ScoutClassification(BaseModel):
    clause_type: str = Field(description="The primary category of the clause (e.g., Indemnification, Limitation of Liability, Governing Law, Payment Terms, Boilerplate).")
    requires_review: bool = Field(description="True if this clause typically contains high-risk liabilities that require business policy auditing, False if it is routine boilerplate.")

# Define the structured output for the Drafter
class DrafterRedline(BaseModel):
    proposed_redline: str = Field(description="The rewritten text executing a minimal-diff edit. If the original text is already compliant, return the original text.")
    rationale: str = Field(description="The legal reasoning for the edit based strictly on the injected risk policy.")
    risk_level: Literal["Low", "Medium", "High"] = Field(description="The severity of the risk found in the original text.")

class CriticValidation(BaseModel):
    validation_status: Literal["Pass", "Fail"] = Field(description="Pass if the redline is correct and formatting is preserved. Fail if formatting is lost, text is hallucinated, or policy is applied wrong.")
    critic_feedback: str = Field(description="If Fail, explicitly state what the Drafter did wrong so it can fix it. If Pass, output 'Approved'.")

def scout_node(state: RedlineState) -> dict:
    """
    Node 1: The Scout Agent.
    Inspects the current chunk, classifies its legal domain, and determines review necessity.
    """
    chunks = state.get("raw_chunks", [])
    index = state.get("current_chunk_index", 0)
    
    if index >= len(chunks):
        return {}
        
    current_text = chunks[index]
    
    # Initialize the parser with our Pydantic schema
    parser = PydanticOutputParser(pydantic_object=ScoutClassification)
    
    system_prompt = (
        "You are an expert legal operations extraction agent. Your job is to analyze the provided contract text chunk "
        "and classify its clause type accurately. Be precise. If it is standard text with no specific liability, "
        "classify it as 'Boilerplate'.\n\n"
        "CRITICAL INSTRUCTIONS:\n"
        f"{parser.get_format_instructions()}"
    )
    
    try:
        # Standard LLM invoke (bypassing the bugged with_structured_output method)
        raw_response = scout_llm.invoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=f"Analyze this contract text chunk:\n\n{current_text}")
        ])
        
        # Parse the raw text response into our strict Pydantic object
        response: ScoutClassification = parser.invoke(raw_response)
        
        # Build the new clause structure based on Scout's assessment
        new_clause = ClauseRedline(
            id=f"clause-{index:03d}",
            clause_type=response.clause_type,
            original_text=current_text,
            risk_level="Unclassified",
            status="pending",
            critic_validation="Awaiting Drafter" if response.requires_review else "Skipped - Compliant Boilerplate"
        )
        
        if not response.requires_review:
            new_clause.proposed_redline = current_text
            new_clause.rationale = "Routine boilerplate clause. No policy violations identified."
            
        updated_clauses = list(state.get("clauses", []))
        updated_clauses.append(new_clause)
        
        return {
            "clauses": updated_clauses
        }
    except Exception as e:
        updated_errors = list(state.get("errors", []))
        updated_errors.append(f"Scout Node Error at chunk {index}: {str(e)}")
        return {"errors": updated_errors}
    

def drafter_node(state: RedlineState) -> dict:
    """
    Node 2: The Drafter Agent.
    Evaluates high-risk clauses against the company playbook and surgically redlines them.
    """
    clauses = state.get("clauses", [])
    if not clauses:
        return {}
        
    current_clause = clauses[-1]
    
    # Mock Risk Policy (In an enterprise app, this is retrieved via RAG/VectorDB)
    COMPANY_POLICY = """
    COMPANY RISK POLICY:
    1. Limitation of Liability: Vendor liability must be capped at $1,000,000 or greater. Unlimited liability is rejected.
    2. Payment Terms: We only accept Net-30 or Net-45 payment terms. Reject Net-60 or upon-receipt.
    3. Force Majeure: Must explicitly exclude payment obligations. (i.e., A disaster does not excuse them from paying us what they owe).
    """
    
    parser = PydanticOutputParser(pydantic_object=DrafterRedline)
    
    system_prompt = (
        "You are an expert In-House Counsel. Your job is to review the provided contract clause against the COMPANY RISK POLICY.\n"
        "PHILOSOPHY: You are a 'Surgical Editor'. Execute a MINIMAL DIFF. Only change the specific words necessary to achieve compliance. "
        "Do not rewrite the entire paragraph just to improve the style.\n\n"
        f"{COMPANY_POLICY}\n\n"
        "CRITICAL INSTRUCTIONS:\n"
        f"{parser.get_format_instructions()}"
    )
    
    try:
        raw_response = drafter_critic_llm.invoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=f"Review and redline this clause:\n\n{current_clause.original_text}")
        ])
        
        response: DrafterRedline = parser.invoke(raw_response)
        
        # Update the specific clause in our state
        current_clause.proposed_redline = response.proposed_redline
        current_clause.rationale = response.rationale
        current_clause.risk_level = response.risk_level
        current_clause.critic_validation = "Awaiting Critic"
        
        # Replace the last clause with our updated one
        updated_clauses = list(state.get("clauses", []))
        updated_clauses[-1] = current_clause
        
        return {"clauses": updated_clauses}
        
    except Exception as e:
        updated_errors = list(state.get("errors", []))
        updated_errors.append(f"Drafter Node Error: {str(e)}")
        return {"errors": updated_errors}
    
def critic_node(state: RedlineState) -> dict:
    """
    Node 3: The Critic Agent.
    Audits the Drafter's redline for formatting retention, hallucinations, and minimal-diff compliance.
    """
    clauses = state.get("clauses", [])
    if not clauses:
        return {}
        
    current_clause = clauses[-1]
    
    # If the Drafter decided no redline was needed (Low Risk), auto-pass
    if current_clause.risk_level == "Low" and current_clause.proposed_redline == current_clause.original_text:
        current_clause.critic_validation = "Pass - No Redline Required"
        return {"clauses": clauses}

    parser = PydanticOutputParser(pydantic_object=CriticValidation)
    
    system_prompt = (
        "You are an elite Contract Review Supervisor.\n"
        "Your job is to compare the Original Text against the Drafter's Proposed Redline. You must ensure:\n"
        "1. No headers, clause numbers, or formatting were accidentally deleted.\n"
        "2. The Drafter did not hallucinate new legal concepts outside of the strict rationale.\n"
        "3. The edit is truly a 'minimal diff'.\n\n"
        "If you find an error (like a missing header), FAIL the validation and provide strict feedback.\n\n"
        "CRITICAL INSTRUCTIONS:\n"
        f"{parser.get_format_instructions()}"
    )
    
    try:
        raw_response = drafter_critic_llm.invoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=f"Original Text:\n{current_clause.original_text}\n\nProposed Redline:\n{current_clause.proposed_redline}\n\nDrafter's Rationale:\n{current_clause.rationale}")
        ])
        
        response: CriticValidation = parser.invoke(raw_response)
        
        current_clause.critic_validation = response.critic_feedback
        
        # We store the pass/fail status temporarily to help our router
        # But we append it to the errors array just for our observability
        if response.validation_status == "Fail":
            updated_errors = list(state.get("errors", []))
            updated_errors.append(f"Critic Failed Drafter: {response.critic_feedback}")
            return {"clauses": clauses, "errors": updated_errors, "critic_status": "fail"}
            
        return {"clauses": clauses, "critic_status": "pass"}
        
    except Exception as e:
        updated_errors = list(state.get("errors", []))
        updated_errors.append(f"Critic Node Error: {str(e)}")
        return {"errors": updated_errors}
    
def route_after_scout(state: RedlineState) -> Literal["drafter", "next_chunk"]:
    """
    Conditional router determining if the chunk proceeds to the Drafter or steps forward.
    """
    clauses = state.get("clauses", [])
    if not clauses:
        return "next_chunk"
        
    last_clause = clauses[-1]
    if "Skipped" in (last_clause.critic_validation or ""):
        return "next_chunk"
    return "drafter"

def route_after_critic(state: RedlineState) -> Literal["drafter", "advance_chunk"]:
    """
    If the Critic fails the redline, route back to the Drafter. Otherwise, advance.
    """
    if state.get("critic_status") == "fail":
        return "drafter"
    return "advance_chunk"

def advance_chunk_node(state: RedlineState) -> dict:
    """
    Utility node to systematically progress the index forward through the document matrix.
    """
    return {"current_chunk_index": state.get("current_chunk_index", 0) + 1}

def route_document_loop(state: RedlineState) -> Literal["scout", "__end__"]:
    """
    Determines if there are more chunks remaining to parse or if the graph terminates.
    """
    if state.get("current_chunk_index", 0) < len(state.get("raw_chunks", [])):
        return "scout"
    return "__end__"

# Assemble the State Graph
workflow = StateGraph(RedlineState)

# Add our initialized nodes
workflow.add_node("scout", scout_node)
workflow.add_node("drafter", drafter_node)
workflow.add_node("critic", critic_node) # <-- Add Critic
workflow.add_node("advance_chunk", advance_chunk_node)

workflow.set_entry_point("scout")

workflow.add_conditional_edges(
    "scout",
    route_after_scout,
    {
        "drafter": "drafter",
        "next_chunk": "advance_chunk"
    }
)

# Drafter now always passes its work to the Critic
workflow.add_edge("drafter", "critic")

# Critic uses the conditional router to decide if it loops back or advances
workflow.add_conditional_edges(
    "critic",
    route_after_critic,
    {
        "drafter": "drafter",           # The Retry Loop
        "advance_chunk": "advance_chunk" # The Approval Path
    }
)

workflow.add_conditional_edges(
    "advance_chunk",
    route_document_loop,
    {
        "scout": "scout",
        "__end__": END
    }
)

graph = workflow.compile()