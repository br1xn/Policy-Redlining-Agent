"use client";

import { useState, useEffect } from "react";
import { UploadCloud, CheckCircle, AlertTriangle, ShieldAlert, FileText, Loader2 } from "lucide-react";

export default function Dashboard() {
  const [file, setFile] = useState<File | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [status, setStatus] = useState<string>("idle");
  const [clauses, setClauses] = useState<any[]>([]);

  // The Polling Engine
  useEffect(() => {
    let interval: NodeJS.Timeout;

    if (jobId && (status === "queued" || status === "processing")) {
      interval = setInterval(async () => {
        try {
          const res = await fetch(`http://127.0.0.1:8000/api/v1/results/${jobId}`);
          const data = await res.json();
          
          setStatus(data.status);
          setClauses(data.clauses || []);

          if (data.status === "completed" || data.status === "failed") {
            clearInterval(interval);
          }
        } catch (error) {
          console.error("Polling error:", error);
        }
      }, 2000); // Ping every 2 seconds
    }

    return () => clearInterval(interval);
  }, [jobId, status]);

  const handleUpload = async () => {
    if (!file) return;
    setStatus("uploading");

    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await fetch("http://127.0.0.1:8000/api/v1/analyze", {
        method: "POST",
        body: formData,
      });
      const data = await res.json();
      setJobId(data.job_id);
      setStatus(data.status);
    } catch (error) {
      console.error("Upload failed", error);
      setStatus("failed");
    }
  };

  // UI Helpers
  const getRiskIcon = (level: string) => {
    switch (level) {
      case "High": return <ShieldAlert className="text-red-500 w-5 h-5" />;
      case "Medium": return <AlertTriangle className="text-yellow-500 w-5 h-5" />;
      case "Low": return <CheckCircle className="text-green-500 w-5 h-5" />;
      default: return <FileText className="text-gray-400 w-5 h-5" />;
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col font-sans text-gray-900">
      {/* Top Navbar */}
      <header className="bg-white border-b border-gray-200 px-6 py-4 flex justify-between items-center sticky top-0 z-10">
        <div className="flex items-center gap-2">
          <ShieldAlert className="text-indigo-600 w-6 h-6" />
          <h1 className="text-xl font-bold tracking-tight">Contract AI Defender</h1>
        </div>
        <div className="flex items-center gap-4">
          <span className="text-sm text-gray-500 font-medium px-3 py-1 bg-gray-100 rounded-full">
            Status: <span className="uppercase font-bold text-indigo-600">{status}</span>
          </span>
        </div>
      </header>

      {/* Main Split-Screen Workspace */}
      <main className="flex-1 flex overflow-hidden">
        
        {/* LEFT PANEL: Document Intake */}
        <section className="w-1/3 bg-white border-r border-gray-200 flex flex-col">
          <div className="p-6 border-b border-gray-200 bg-gray-50">
            <h2 className="text-sm font-bold text-gray-500 uppercase tracking-wider mb-4">Document Intake</h2>
            <div className="border-2 border-dashed border-gray-300 rounded-lg p-8 flex flex-col items-center justify-center text-center hover:bg-gray-50 transition-colors">
              <UploadCloud className="w-10 h-10 text-gray-400 mb-2" />
              <input 
                type="file" 
                accept=".txt,.pdf"
                className="mb-4 text-sm text-gray-600 file:mr-4 file:py-2 file:px-4 file:rounded-full file:border-0 file:text-sm file:font-semibold file:bg-indigo-50 file:text-indigo-700 hover:file:bg-indigo-100"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
              />
              <button 
                onClick={handleUpload}
                disabled={!file || status === "processing" || status === "queued"}
                className="w-full py-2 px-4 bg-indigo-600 hover:bg-indigo-700 text-white rounded-md font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed flex justify-center items-center gap-2"
              >
                {(status === "processing" || status === "queued") ? <><Loader2 className="w-4 h-4 animate-spin"/> Processing...</> : "Run AI Audit"}
              </button>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-6">
             <h3 className="text-sm font-bold text-gray-500 uppercase tracking-wider mb-4">Original Document Preview</h3>
             {file ? (
               <div className="text-sm text-gray-600 bg-gray-50 p-4 rounded-md border border-gray-200 h-full">
                 Document loaded. AI is analyzing chunks...
               </div>
             ) : (
               <div className="text-sm text-gray-400 italic">Upload a document to view contents.</div>
             )}
          </div>
        </section>

        {/* RIGHT PANEL: Agent Audit Trail */}
        <section className="w-2/3 bg-gray-50 p-6 overflow-y-auto">
          <div className="max-w-4xl mx-auto">
            <h2 className="text-2xl font-bold mb-6">Automated Redline Report</h2>
            
            {clauses.length === 0 && status !== "processing" && (
              <div className="text-center py-20 text-gray-400">
                <ShieldAlert className="w-16 h-16 mx-auto mb-4 opacity-20" />
                <p>Awaiting document execution. Upload a contract to begin.</p>
              </div>
            )}

            {/* Render the Clauses */}
            <div className="space-y-6">
              {clauses.map((clause, idx) => (
                <div key={idx} className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
                  
                  {/* Clause Header */}
                  <div className="bg-gray-50 px-4 py-3 border-b border-gray-200 flex justify-between items-center">
                    <div className="flex items-center gap-2">
                      {getRiskIcon(clause.risk_level)}
                      <span className="font-semibold text-gray-800">{clause.clause_type}</span>
                    </div>
                    <div className="flex gap-2">
                      <span className={`text-xs font-bold px-2 py-1 rounded-full ${clause.critic_validation?.includes("Fail") ? "bg-red-100 text-red-700" : "bg-green-100 text-green-700"}`}>
                        Critic: {clause.critic_validation?.substring(0, 15)}...
                      </span>
                    </div>
                  </div>

                  {/* Clause Body - Split View */}
                  <div className="p-4 flex gap-4">
                    <div className="w-1/2">
                      <h4 className="text-xs font-bold text-gray-400 uppercase mb-2">Original Text</h4>
                      <p className="text-sm text-gray-600 whitespace-pre-wrap">{clause.original_text}</p>
                    </div>
                    <div className="w-1/2 border-l border-gray-100 pl-4">
                      <h4 className="text-xs font-bold text-indigo-400 uppercase mb-2">Proposed Redline</h4>
                      <p className="text-sm text-gray-900 whitespace-pre-wrap font-medium">
                        {clause.proposed_redline || "Awaiting Drafter..."}
                      </p>
                    </div>
                  </div>

                  {/* AI Rationale & Approval Gates */}
                  {clause.risk_level !== "Unclassified" && (
                    <div className="px-4 py-3 bg-indigo-50/50 border-t border-indigo-100 flex flex-col gap-3">
                      <p className="text-sm text-indigo-900"><span className="font-bold">AI Rationale:</span> {clause.rationale}</p>
                      
                      {/* Human in the Loop Gates */}
                      <div className="flex gap-2 justify-end">
                        <button className="px-3 py-1.5 text-sm font-medium text-gray-600 bg-white border border-gray-300 rounded hover:bg-gray-50">Modify</button>
                        <button className="px-3 py-1.5 text-sm font-medium text-red-600 bg-white border border-red-200 rounded hover:bg-red-50">Reject</button>
                        <button className="px-3 py-1.5 text-sm font-medium text-white bg-indigo-600 rounded hover:bg-indigo-700 shadow-sm">Accept Redline</button>
                      </div>
                    </div>
                  )}

                </div>
              ))}
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}