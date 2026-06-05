import uuid
import re
import traceback
from fastapi import FastAPI, UploadFile, File, BackgroundTasks, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from app.state import RedlineState, DocumentMetadata
from app.graph import graph

app = FastAPI(title="Automated Contract Redlining API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

JOB_DB = {}

def execute_agent_pipeline(job_id: str, raw_text: str):
    print(f"\n[⚙️ ENGINE] Starting multi-agent pipeline for Job: {job_id}")
    try:
        # Robust chunking using regex to handle both \n\n and \r\n\r\n
        chunks = [p.strip() for p in re.split(r'\n\s*\n', raw_text) if p.strip()]
        print(f"[⚙️ ENGINE] Document successfully parsed into {len(chunks)} chunks.")
        
        initial_state: RedlineState = {
            "document_metadata": DocumentMetadata(party_name="Detecting...", contract_type="Detecting..."),
            "raw_chunks": chunks,
            "current_chunk_index": 0,
            "clauses": [],
            "errors": []
        }
        
        JOB_DB[job_id].update({
            "status": "processing",
            **initial_state
        })
        
        # Invoke our compiled LangGraph workflow
        final_state = graph.invoke(initial_state)
        
        JOB_DB[job_id].update({
            "status": "completed",
            "clauses": [c.model_dump() if hasattr(c, "model_dump") else c for c in final_state.get("clauses", [])],
            "current_chunk_index": final_state.get("current_chunk_index", 0),
            "errors": final_state.get("errors", [])
        })
        
        print(f"[✅ SUCCESS] Pipeline completed gracefully for Job: {job_id}")
        
    except Exception as e:
        print(f"\n[❌ FAILED] Pipeline crashed for Job: {job_id}")
        print("--- PIPELINE CRASH TRACEBACK ---")
        traceback.print_exc()
        print("--------------------------------\n")
        
        JOB_DB[job_id]["status"] = "failed"
        JOB_DB[job_id]["errors"].append(f"System Error: {repr(e)}")

@app.post("/api/v1/analyze")
async def analyze_contract(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    if not file.filename.endswith('.pdf') and not file.filename.endswith('.txt'):
        raise HTTPException(status_code=400, detail="Only .pdf or .txt files are supported.")
    
    job_id = str(uuid.uuid4())
    JOB_DB[job_id] = {
        "status": "queued",
        "document_metadata": {"party_name": "Pending", "contract_type": "Pending"},
        "clauses": [],
        "errors": []
    }
    
    try:
        contents = await file.read()
        raw_text = contents.decode("utf-8", errors="ignore")
        
        print(f"\n[📥 INTAKE] Received file: {file.filename} | Assigned Job ID: {job_id}")
        background_tasks.add_task(execute_agent_pipeline, job_id, raw_text)
        
        return {
            "job_id": job_id,
            "status": "queued",
            "message": "Contract received. Processing pipeline started in the background."
        }
    except Exception as e:
        JOB_DB[job_id]["status"] = "failed"
        JOB_DB[job_id]["errors"].append(str(e))
        return {"job_id": job_id, "status": "failed", "detail": str(e)}

@app.get("/api/v1/results/{job_id}")
async def get_results(job_id: str):
    # Notice we intentionally do not print anything here so polling remains silent
    if job_id not in JOB_DB:
        raise HTTPException(status_code=404, detail="Job ID not found.")
    return JOB_DB[job_id]