# main_mesh_gateway.py
import os
import json
import logging
from flask import Flask, request, jsonify
from anthropic import Anthropic
from config import Config

# Import modular agents
from guardrail_agent import GuardrailAgent
from execution_agent import ExecutionAgent
from planning_agent import PlanningAgent

# --- CONFIGURATION ---
# Load configuration from .env file if it exists
Config.load_from_env_file()

# Validate configuration
config_errors = Config.validate_config()
if config_errors:
    print("❌ Configuration errors:")
    for error in config_errors:
        print(f"   - {error}")
    print("\n📝 Please set your ANTHROPIC_API_KEY environment variable or create a .env file")
    exit(1)

# Setup logging
logging.basicConfig(level=getattr(logging, Config.LOG_LEVEL), format=Config.LOG_FORMAT)
logger = logging.getLogger("A2A_Node")

app = Flask(__name__)

# --- AGENT INITIALIZATION ---
guardrail = GuardrailAgent()
executor = ExecutionAgent()
planner = PlanningAgent(executor) # The Planner is initialized with the Executor

# --- HELPER FUNCTIONS ---

def construct_feed_analysis_prompt(feed_data):
    """
    Turns the raw JSON feed into a structured Cyber-Analysis Directive for the Agent.
    """
    context_block = "### INCOMING INTELLIGENCE FEED ###\n"
    
    # Check if feed_data is a single dict or a list
    if isinstance(feed_data, dict):
        feed_data = [feed_data]

    for entry in feed_data:
        # Extract only the '_thread' (related_thread in your payload example)
        raw_text = entry.get("related_thread", "No thread data found.")
        
        context_block += f"""
        [REPORT ENTRY]
        - Raw Data: "{raw_text}"
        ---------------------------------------------------
        """

    directive = f"""
    {context_block}

    ### MISSION DIRECTIVE ###
    You are an expert **Open Source Intelligence (OSINT) Investigator**.
    Your goal is to identify the **infrastructure and people** behind the report above.
    
    **CRITICAL INSTRUCTION:** The raw data contains MULTIPLE entities (Domains, Emails, Wallets). 
    **YOU MUST INVESTIGATE ALL OF THEM.** Do not stop after finding just one.

    ---
    **EXECUTION PROTOCOL (STRICT):**
    
    **STEP 1: INVENTORY (Mental Checklist)**
    Scan the text and identify every single:
    - **DOMAIN / URL** (e.g. 'bitfinexgiveaway.com', 'ubinexor.com') -> Priority High
    - **USERNAME** 
    - **EMAIL ADDRESS**
    - **CRYPTO WALLET** (BTC, ETH, SOL)

    **STEP 2: BATCH TOOL EXECUTION**
    Run `call_remote_tool` for **EVERY** entity identified in Step 1. Make use of MCP tools 

    **STEP 3: SYNTHESIS**
    Synthesize all findings into a final report only after ALL tools have finished.
    """

    return directive

# --- ENDPOINTS ---

@app.route("/.well-known/agent.json", methods=["GET"])
def agent_card():
    """A2A Discovery Endpoint"""
    return jsonify({
        "protocol": "A2A",
        "agent_id": "kali-cyber-mesh-v1",
        "name": "Kali Linux Intelligent Mesh",
        "capabilities": ["network-scan", "threat-feed-analysis", "osint-investigation"]
    })

@app.route("/agent/process_feed", methods=["POST"])
def handle_threat_feed():
    """
    Specialized endpoint for processing bulk Threat Intelligence Feeds (JSON lists or single objects).
    Bypasses Guardrail to allow processing of 'malicious' text contained in reports.
    """
    try:
        data = request.json
        # Accept both list and single dict
        if not isinstance(data, (list, dict)):
             return jsonify({"status": "error", "message": "Payload must be a list or a dictionary."}), 400

        # If it's a single dict, wrap it in a list for consistent processing length checks
        entries_count = len(data) if isinstance(data, list) else 1
        logger.info(f"📥 Received Threat Feed with {entries_count} entries.")

        # 1. Construct the Meta-Prompt
        analysis_task = construct_feed_analysis_prompt(data)
        logger.info("🧠 Generated Analysis Directive. Sending to Planner Agent...")

        # 2. Direct Execution (Skipping Guardrail for trusted feed ingestion)
        # The Planner will handle the tool selection and execution loop.
        final_result = planner.plan_and_execute(analysis_task)

        logger.info("✅ Analysis Complete.")
        return jsonify({
            "status": "completed",
            "intelligence_report": final_result,
            "processed_entries": entries_count
        })

    except Exception as e:
        logger.error(f"Feed Processing Failed: {e}")
        return jsonify({"status": "failed", "error": str(e)}), 500

@app.route("/agent/tasks", methods=["POST"])
def handle_task():
    """Standard Entry Point for Manual/Single Requests"""
    data = request.json
    user_query = data.get("task", "")
    
    logger.info(f"Received User Task: {user_query}")
    
    # Step 1: Guardrail Check (Critical for user input)
    decision = guardrail.validate(user_query)
    
    if not decision["allowed"]:
        logger.warning(f"BLOCKED: {decision['reason']}")
        return jsonify({"status": "rejected", "error": decision["reason"]}), 400
    
    # Step 2: Planning & Execution
    try:
        final_result = planner.plan_and_execute(decision["optimized_query"])
        return jsonify({
            "status": "completed",
            "result": final_result
        })
    except Exception as e:
        return jsonify({"status": "failed", "error": str(e)}), 500

if __name__ == "__main__":
    logger.info(f"🌐 A2A Mesh Node Online at http://0.0.0.0:{Config.A2A_PORT}")
    logger.info(f"🤖 Using Claude model: {Config.CLAUDE_MODEL}")
    app.run(host="0.0.0.0", port=Config.A2A_PORT)