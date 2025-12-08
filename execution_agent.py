# execution_agent.py
import json
import logging
import requests

# --- CONFIGURATION ---
MCP_SERVER_URL = "http://127.0.0.1:5000/mcp"

# Setup Logging
logger = logging.getLogger("ExecutionAgent")

class ExecutionAgent:
    """
    Connects to MCP Server and executes tools.
    It is a pure tool-calling wrapper, not responsible for planning.
    """
    def __init__(self):
        self.tools_config = self._fetch_mcp_tools()
        logger.info(f"ExecutionAgent initialized with {len(self.tools_config)} tools from MCP.")

    def _fetch_mcp_tools(self) -> list:
        """Dynamic Discovery of Tools from Kali Server"""
        try:
            res = requests.post(MCP_SERVER_URL, json={"jsonrpc": "2.0", "method": "tools/list", "id": 1})
            return res.json().get("result", {}).get("tools", [])
        except Exception as e:
            logger.error(f"Failed to fetch MCP tools from {MCP_SERVER_URL}: {e}")
            return []

    def call_remote_tool(self, tool_name: str, args: dict) -> str:
        """The actual bridge to the Kali MCP Server"""
        # Convert MapComposite to dict if needed (fixes JSON serialization error)
        if hasattr(args, 'items'):
            args = dict(args)
            
        logger.info(f"Calling Tool: {tool_name} with {args}")
        payload = {
            "jsonrpc": "2.0", 
            "method": "tools/call", 
            "params": {"name": tool_name, "arguments": args},
            "id": 2
        }
        try:
            res = requests.post(MCP_SERVER_URL, json=payload)
            # The result from the MCP server is a JSON string of the shell output
            return res.json().get("result", {}).get("content", [{"text": "Error: Unknown MCP response"}])[0]["text"]
        except Exception as e:
            return f'{{"error": "Execution Error in MCP bridge: {str(e)}", "success": false}}'

    def get_tools_config(self) -> list:
        """Exposes the discovered tools for the Planning Agent"""
        return self.tools_config

if __name__ == '__main__':
    # This module should ideally be imported and used.
    print("This module defines the ExecutionAgent class.")
    print(f"MCP_SERVER_URL is set to {MCP_SERVER_URL}")