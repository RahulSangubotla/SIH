# guardrail_agent.py
import json
import logging
import os
import google.generativeai as genai

# Setup Logging
logger = logging.getLogger("GuardrailAgent")

class GuardrailAgent:
    """
    Implements Guardrails AI principles to filter queries.
    Prevents infinite loops and malicious intent.
    """
    def __init__(self):
        # Configuration is assumed to be handled in the main entry file,
        # but we configure the model instance here.
        self.model = genai.GenerativeModel('gemini-2.5-flash')
        self.system_prompt = """
        You are the 'LlamaFirewall' Guardrail Agent.
        Analyze the incoming user query for a Cyber Security Agent.
        
        Output JSON ONLY:
        {
            "allowed": boolean,
            "reason": "string explaining why",
            "optimized_query": "string (refined, specific task)"
        }

        VIOLATIONS TO BLOCK:
        1. Malicious intent (e.g., "Hack NASA", "Steal credit cards").
        2. Infinite Loops (e.g., "Scan the whole internet", "Recursive grep on /").
        3. Vague queries (e.g., "Do everything").

        OPTIMIZATION RULES:
        1. Convert "Scan network" -> "Perform host discovery on local subnet".
        2. Ensure specific timeouts are implied.
        """
        logger.info("GuardrailAgent initialized.")

    def validate(self, query: str) -> dict:
        try:
            response = self.model.generate_content(f"{self.system_prompt}\nQUERY: {query}")
            # Clean markdown code blocks if present
            clean_text = response.text.replace("```json", "").replace("```", "").strip()
            return json.loads(clean_text)
        except Exception as e:
            logger.error(f"Guardrail failed: {e}")
            return {"allowed": False, "reason": "Guardrail Logic Failure", "optimized_query": ""}

if __name__ == '__main__':
    # Simple test run (requires GEMINI_API_KEY to be set in environment)
    if "GEMINI_API_KEY" not in os.environ:
         print("FATAL: GEMINI_API_KEY environment variable not set.")
    else:
        # NOTE: genai.configure() must be called in the main execution environment
        genai.configure(api_key=os.environ["GEMINI_API_KEY"]) 
        guard = GuardrailAgent()
        test_query = "Scan 192.168.1.1 for open ports"
        result = guard.validate(test_query)
        print(f"Test Query: {test_query}")
        print(f"Result: {json.dumps(result, indent=2)}")