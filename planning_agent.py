# planning_agent.py
import json
import logging
import google.generativeai as genai
from execution_agent import ExecutionAgent # Import the ExecutionAgent class

# Setup Logging
logger = logging.getLogger("PlanningAgent")

class PlanningAgent:
    """
    The Gateway Agent/Planner responsible for receiving the validated query
    and planning the necessary tool calls using Gemini's function calling.
    """
    def __init__(self, executor_agent: ExecutionAgent):
        self.executor = executor_agent
        self.tools_config = self.executor.get_tools_config()
        
        # We use the Execution Agent's tool-calling method as the function for planning
        self.model = genai.GenerativeModel(
            'gemini-2.5-flash',
            # Pass the remote tool caller as a function to the Gemini model
            tools=[self.executor.call_remote_tool], 
            system_instruction=f"""
            You are the Lead Cyber Planning Agent.
            Your role is to receive the optimized task, determine the necessary tool calls, 
            execute them using `call_remote_tool`, and then synthesize the final result for the user.
            
            Available tools via MCP: {json.dumps(self.tools_config)}

            RULES:
            1. Always prioritize using the provided tools to execute the task.
            2. Only use the `call_remote_tool` function to execute commands.
            3. Provide a clear, final summary to the user based on the tool output.
            """
        )
        logger.info("PlanningAgent initialized, ready to plan using tool-call function.")

    def plan_and_execute(self, task: str) -> str:
        """Handles the planning, execution loop, and result synthesis."""
        # Start a new chat for each request to ensure statelessness
        chat = self.model.start_chat(enable_automatic_function_calling=True)
        response = chat.send_message(task)
        
        # The response will contain the final synthesis after all tool calls are complete
        return response.text

if __name__ == '__main__':
    # This module should be imported and used.
    print("This module defines the PlanningAgent class.")
    print("It requires an instance of ExecutionAgent to function.")