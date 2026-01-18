# planning_agent.py
import json
import logging
import os
from anthropic import Anthropic
from config import Config
from execution_agent import ExecutionAgent
from wallet_validator import validate_wallet

# Setup Logging
logger = logging.getLogger("PlanningAgent")

class PlanningAgent:
    """
    The Gateway Agent/Planner responsible for receiving the validated query
    and planning the necessary tool calls.
    
    Refactored to use a "Plan-Execute-Synthesize" pattern for robust execution.
    """
    def __init__(self, executor_agent: ExecutionAgent):
        self.executor = executor_agent
        self.tools_config = self.executor.get_tools_config()
        
        if not Config.ANTHROPIC_API_KEY:
            raise ValueError("ANTHROPIC_API_KEY not found in configuration")
            
        self.client = Anthropic(
            api_key=Config.ANTHROPIC_API_KEY
        )
        logger.info("PlanningAgent initialized (Plan-Execute-Synthesize Mode).")

    def create_plan(self, task: str) -> list:
        """
        Step 1: Ask LLM to generate a strict JSON list of tools to run.
        """
        prompt = f"""
        You are the Lead Cyber Planning Agent.
        Your goal is to accept a cyber-investigation task and create a PRECISE EXECUTION PLAN.
        
        AVAILABLE TOOLS:
        {json.dumps(self.tools_config, indent=2)}

        TASK:
        {task}

        INSTRUCTIONS (MAXIMUM COVERAGE MODE):
        1. Identify the core target string (whether it looks like a wallet, domain, IP, or username).
        2. YOU MUST SCHEDULE **EVERY SINGLE LISTED TOOL** AGAINST THIS TARGET.
        3. Do not filter based on "suitability". The user wants to force-run all tools to see if they yield *anything*.
        
        >> MANDATORY EXECUTION LIST (Run ALL of these for the target):
           1. `blockchair_lookup` (query=target)
           2. `dehashed_lookup` (query=target)
           3. `spiderfoot_scan` (target=target, modules='sfp_bitcoin,sfp_pastesites,sfp_darkweb,sfp_accounts,sfp_email,sfp_github,sfp_social_media')
           4. `sherlock_scan` (username=target) -> Even if it's a wallet, try it.
           5. `theharvester_scan` (domain=target) -> Even if it's a wallet, try it.
           6. `recon_ng_scan` (target=target)

        4. If a tool requires a specific flag (like theHarvester's source), use defaults.
        5. IGNORE standard logic about "wallets don't have domains". Just run it.
        
        JSON FORMAT (Strict):
        [
            {{ "tool_name": "string", "arguments": {{ "arg_name": "value" }} }},
            ...
        ]
        
        Do not include markdown formatting like ```json. Return ONLY the JSON string.
        """
        try:
            response = self.client.messages.create(
                model=Config.CLAUDE_MODEL,
                max_tokens=Config.MAX_TOKENS_PLANNING,
                messages=[
                    {"role": "user", "content": prompt}
                ]
            )
            text = response.content[0].text.strip()
            # Cleanup potential markdown
            if text.startswith("```"):
                text = text.split("\n", 1)[1]
                if text.endswith("```"):
                    text = text.rsplit("\n", 1)[0]
            text = text.replace("```json", "").replace("```", "").strip()
            
            plan = json.loads(text)
            if not isinstance(plan, list):
                logger.error("Planner output is not a list.")
                return []
            return plan
        except Exception as e:
            logger.error(f"Planning failed: {e}")
            return []

    def execute_plan(self, plan: list) -> list:
        """
        Step 2: Iterate through the plan and execute tools via the Execution Agent.
        """
        results = []
        for step in plan:
            tool_name = step.get("tool_name")
            args = step.get("arguments", {})
            try:
                logger.info(f"Executing Plan Step: {tool_name} with {args}")
                output = self.executor.call_remote_tool(tool_name, args)
                results.append({
                    "tool": tool_name,
                    "args": args,
                    "output": output,
                    "status": "success"
                })
            except Exception as e:
                logger.error(f"Step failed: {tool_name} - {e}")
                results.append({
                    "tool": tool_name,
                    "args": args,
                    "error": str(e),
                    "status": "failed"
                })
        return results

    def synthesize_report(self, task: str, results: list) -> str:
        """
        Step 3: Feed the gathered results back to the LLM for a final summary.
        """
        prompt = f"""
        ### COMPREHENSIVE OSINT INTELLIGENCE REPORT ###
        
        ORIGINAL TASK:
        {task}

        EXECUTION RESULTS:
        {json.dumps(results, indent=2)}

        INSTRUCTIONS:
        1. Analyze the execution results above from ALL tools (SpiderFoot, Recon-ng, Blockchair, DeHashed, etc.).
        2. Create a 'Straight to the Point' NLP report. Do not use fluff.
        3. **CRITICAL**: Create a dedicated section titled "PII EXTRACTED" listing all emails, phone numbers, names, and addresses found.
        4. Create a "TECHNICAL FINDINGS" section for IPs, ports, and vulnerabilities.
        5. If a tool failed, check if others succeeded and use their data.
        6. Return the report in Markdown format.
        """
        try:
            response = self.client.messages.create(
                model=Config.CLAUDE_MODEL,
                max_tokens=Config.MAX_TOKENS_SYNTHESIS,
                messages=[
                    {"role": "user", "content": prompt}
                ]
            )
            return response.content[0].text
        except Exception as e:
            logger.error(f"Synthesis failed: {e}")
            return "Error generating final report."

    def _analyze_request_target(self, task: str) -> dict:
        """
        Pre-flight check to classify the target.
        """
        prompt = f"""
        Analyze this task and extract the primary target entity.
        TASK: {task}
        
        Return ONLY a JSON object:
        {{
            "target": "string (the actual domain, wallet, email, etc)",
            "type": "WALLET" | "DOMAIN" | "EMAIL" | "OTHER"
        }}
        """
        try:
            response = self.client.messages.create(
                model=Config.CLAUDE_MODEL,
                max_tokens=Config.MAX_TOKENS_ANALYSIS,
                messages=[
                    {"role": "user", "content": prompt}
                ]
            )
            text = response.content[0].text.replace("```json", "").replace("```", "").strip()
            return json.loads(text)
        except:
            return {"target": "", "type": "OTHER"}

    def plan_and_execute(self, task: str) -> str:
        """Orchestrates the Plan -> Execute -> Synthesize flow."""
        logger.info(f"Received Task: {task}")

        # 0. Pre-Flight Validation
        target_info = self._analyze_request_target(task)
        logger.info(f"Target Analysis: {target_info}")
        
        if target_info.get("type") == "WALLET":
            target = target_info.get("target")
            is_valid, chain, msg = validate_wallet(target)
            if not is_valid:
                logger.warning(f"🛑 Wallet Validation Failed: {msg}")
                return f"EXECUTION HALTED: The target '{target}' was identified as a potential wallet address but failed strict validation format checks. Reason: {msg}"
            logger.info(f"✅ Wallet confirmed as valid {chain} address.")
        
        # 1. Plan
        plan = self.create_plan(task)
        logger.info(f"Generated Plan with {len(plan)} steps.")
        
        if not plan:
            return "Failed to generate a valid execution plan. Please try again."

        # 2. Execute
        results = self.execute_plan(plan)
        logger.info(f"Execution finished. Collected {len(results)} results.")

        # 3. Synthesize
        final_report = self.synthesize_report(task, results)
        return final_report

if __name__ == '__main__':
    # This module should be imported and used.
    print("This module defines the PlanningAgent class.")
    print("It requires an instance of ExecutionAgent to function.")