# main_mesh_gateway.py
import os
import json
import logging
from flask import Flask, request, jsonify
import google.generativeai as genai

# Import modular agents
from guardrail_agent import GuardrailAgent
from execution_agent import ExecutionAgent
from planning_agent import PlanningAgent

# --- CONFIGURATION ---
# TODO: PASTE YOUR GEMINI API KEY HERE
# NOTE: In a real environment, use a secret manager, not hardcoding.
os.environ["GEMINI_API_KEY"] = "AIzaSyDlXrxlEobxPVMnGOaMLhuycF0X1t3UxTE"
A2A_PORT = 8000

# Setup
logging.basicConfig(level=logging.INFO, format="%(asctime)s [MESH-NODE] %(message)s")
logger = logging.getLogger("A2A_Node")
genai.configure(api_key=os.environ["GEMINI_API_KEY"])
app = Flask(__name__)

# --- AGENT INITIALIZATION ---
guardrail = GuardrailAgent()
executor = ExecutionAgent()
planner = PlanningAgent(executor) # The Planner is initialized with the Executor

# --- A2A GATEWAY (The Listener) ---

@app.route("/.well-known/agent.json", methods=["GET"])
def agent_card():
    """A2A Discovery Endpoint"""
    return jsonify({
        "protocol": "A2A",
        "agent_id": "kali-cyber-mesh-v1",
        "name": "Kali Linux Intelligent Mesh",
        "capabilities": ["network-scan", "web-audit", "security-analysis", "task-planning"]
    })

@app.route("/agent/tasks", methods=["POST"])
def handle_task():
    """Main Entry Point for Requests - Acts as the Gateway"""
    data = request.json
    user_query = data.get("task", "")
    
    logger.info(f"Received A2A Task: {user_query}")
    
    # Step 1: Guardrail Check
    decision = guardrail.validate(user_query)
    
    if not decision["allowed"]:
        logger.warning(f"BLOCKED: {decision['reason']}")
        return jsonify({"status": "rejected", "error": decision["reason"]}), 400
    
    # Step 2: Planning & Execution via Planner Agent
    optimized_query = decision["optimized_query"]
    logger.info(f"Approved. Planning and Executing: {optimized_query}")
    
    try:
        final_result = planner.plan_and_execute(optimized_query)
        
        return jsonify({
            "status": "completed",
            "result": final_result,
            "original_query": user_query
        })
    except Exception as e:
        logger.error(f"Execution/Planning failed: {e}")
        return jsonify({"status": "failed", "error": f"Planning or Execution failure: {str(e)}"}), 500

if __name__ == "__main__":
    logger.info(f"🌐 A2A Mesh Node Online at http://0.0.0.0:{A2A_PORT}")
    # Ensure MCP Server is running (kali_mcp_server.py) before starting this.
    app.run(host="0.0.0.0", port=A2A_PORT)