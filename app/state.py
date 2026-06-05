from typing import List, Optional, Literal
from typing_extensions import TypedDict
from pydantic import BaseModel, Field

class ClauseRedline(BaseModel):
    id: str = Field(description="Unique identifier for the clause/chunk")
    clause_type: str = Field(description="Type classified by Scout (e.g., Indemnification)")
    original_text: str = Field(description="The exact text extracted from the document")
    proposed_redline: Optional[str] = Field(default=None, description="The surgical edit proposed by the Drafter")
    rationale: Optional[str] = Field(default=None, description="Legal reasoning behind the edit or compliance verification")
    risk_level: Literal["Low", "Medium", "High", "Unclassified"] = Field(default="Unclassified")
    status: Literal["pending", "approved", "rejected"] = Field(default="pending")
    critic_validation: Optional[str] = Field(default=None, description="Feedback or pass status from the Critic")

class DocumentMetadata(BaseModel):
    party_name: str = Field(default="Unknown Counterparty")
    contract_type: str = Field(default="Unknown Contract Type")

class RedlineState(TypedDict):
    """
    The global state object maintained throughout the LangGraph execution pipeline.
    """
    document_metadata: DocumentMetadata
    raw_chunks: List[str]
    current_chunk_index: int
    clauses: List[ClauseRedline]
    errors: List[str]