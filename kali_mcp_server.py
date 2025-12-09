#!/usr/bin/env python3

# This script merges the robust execution logic of MCP-Kali-Server
# with a Model Context Protocol (MCP) JSON-RPC interface.

import os
import sys
import json
import logging
import argparse
import subprocess
import threading
import traceback
import requests
from typing import Dict, Any
from flask import Flask, request, jsonify

# --- CONFIGURATION ---
MCP_PORT = int(os.environ.get("MCP_PORT", 5000))
MCP_HOST = "0.0.0.0"
COMMAND_TIMEOUT = 600  # 10 minutes default timeout

# Setup Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [MCP-SERVER] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("MCP")

app = Flask(__name__)

# --- ROBUST COMMAND EXECUTOR ---
class CommandExecutor:
    """Class to handle command execution with better timeout management"""
    
    def __init__(self, command: str, timeout: int = COMMAND_TIMEOUT):
        self.command = command
        self.timeout = timeout
        self.process = None
        self.stdout_data = ""
        self.stderr_data = ""
        self.stdout_thread = None
        self.stderr_thread = None
        self.return_code = None
        self.timed_out = False
    
    def _read_stdout(self):
        """Thread function to continuously read stdout"""
        if self.process and self.process.stdout:
            for line in iter(self.process.stdout.readline, ''):
                self.stdout_data += line
    
    def _read_stderr(self):
        """Thread function to continuously read stderr"""
        if self.process and self.process.stderr:
            for line in iter(self.process.stderr.readline, ''):
                self.stderr_data += line
    
    def execute(self) -> Dict[str, Any]:
        """Execute the command and handle timeout gracefully"""
        logger.info(f"Executing command: {self.command}")
        
        try:
            self.process = subprocess.Popen(
                self.command,
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1  # Line buffered
            )
            
            # Start threads to read output continuously
            self.stdout_thread = threading.Thread(target=self._read_stdout)
            self.stderr_thread = threading.Thread(target=self._read_stderr)
            self.stdout_thread.daemon = True
            self.stderr_thread.daemon = True
            self.stdout_thread.start()
            self.stderr_thread.start()
            
            # Wait for the process to complete or timeout
            try:
                self.return_code = self.process.wait(timeout=self.timeout)
                # Process completed, join the threads
                self.stdout_thread.join()
                self.stderr_thread.join()
            except subprocess.TimeoutExpired:
                # Process timed out but we might have partial results
                self.timed_out = True
                logger.warning(f"Command timed out after {self.timeout} seconds. Terminating process.")
                
                # Try to terminate gracefully first
                self.process.terminate()
                try:
                    self.process.wait(timeout=5)  # Give it 5 seconds to terminate
                except subprocess.TimeoutExpired:
                    # Force kill if it doesn't terminate
                    logger.warning("Process not responding to termination. Killing.")
                    self.process.kill()
                
                # Update final output
                self.return_code = -1
            
            # Always consider it a success if we have output, even with timeout
            success = True if self.timed_out and (self.stdout_data or self.stderr_data) else (self.return_code == 0)
            
            return {
                "stdout": self.stdout_data,
                "stderr": self.stderr_data,
                "return_code": self.return_code,
                "success": success,
                "timed_out": self.timed_out
            }
        
        except Exception as e:
            logger.error(f"Error executing command: {str(e)}")
            logger.error(traceback.format_exc())
            return {
                "stdout": self.stdout_data,
                "stderr": f"Error executing command: {str(e)}\n{self.stderr_data}",
                "success": False
            }

def execute_command(command: str) -> Dict[str, Any]:
    executor = CommandExecutor(command)
    return executor.execute()

# --- MCP TOOL REGISTRY ---
TOOLS = {}

def register(name, description, schema):
    def decorator(func):
        TOOLS[name] = {
            "name": name,
            "description": description,
            "inputSchema": schema,
            "function": func
        }
        return func
    return decorator

# --- TOOL DEFINITIONS ---

@register("nmap_scan", "Execute Nmap network scan", {
    "type": "object",
    "properties": {
        "target": {"type": "string", "description": "IP or hostname to scan"},
        "scan_type": {"type": "string", "description": "Flags like -sCV, -F (default: -sCV)", "default": "-sCV"},
        "ports": {"type": "string", "description": "Specific ports (e.g., 80,443)"},
        "additional_args": {"type": "string", "description": "Extra arguments like -T4 -Pn"}
    },
    "required": ["target"]
})
def tool_nmap(args):
    target = args.get("target")
    scan_type = args.get("scan_type", "-sCV")
    ports = args.get("ports", "")
    additional_args = args.get("additional_args", "-T4 -Pn")
    
    command = f"nmap {scan_type}"
    if ports:
        command += f" -p {ports}"
    if additional_args:
        command += f" {additional_args}"
    command += f" {target}"
    
    return execute_command(command)

@register("gobuster_dir", "Directory brute forcing", {
    "type": "object",
    "properties": {
        "url": {"type": "string", "description": "Target URL"},
        "mode": {"type": "string", "enum": ["dir", "dns", "fuzz", "vhost"], "default": "dir"},
        "wordlist": {"type": "string", "default": "/usr/share/wordlists/dirb/common.txt"},
        "additional_args": {"type": "string"}
    },
    "required": ["url"]
})
def tool_gobuster(args):
    url = args.get("url")
    mode = args.get("mode", "dir")
    wordlist = args.get("wordlist", "/usr/share/wordlists/dirb/common.txt")
    additional_args = args.get("additional_args", "")
    
    command = f"gobuster {mode} -u {url} -w {wordlist}"
    if additional_args:
        command += f" {additional_args}"
    
    return execute_command(command)

# --- OSINT & RECON TOOLS ---

@register("osint_discovery", "List all available OSINT tools on the server", {
    "type": "object",
    "properties": {},
    "required": []
})
def tool_osint_discovery(args):
    tools = [
        "sherlock (Username availability)",
        "theHarvester (Emails, subdomains, IPs)",
        "spiderfoot (Automated OSINT)",
        "recon_ng (Modular OSINT framework)",
        "blockchair (Crypto address/transaction lookup)",
        "dehashed (Breach data search)"
    ]
    return {"status": "available", "tools": tools}

@register("spiderfoot_list_modules", "List all available SpiderFoot modules and their IDs", {
    "type": "object",
    "properties": {},
    "required": []
})
def tool_spiderfoot_list_modules(args):
    """
    Returns the raw output of 'spiderfoot -M' so the LLM can find the correct sfp_ ID.
    """
    return execute_command("spiderfoot -M")

@register("spiderfoot_scan", "Automated OSINT collection using SpiderFoot", {
    "type": "object",
    "properties": {
        "target": {"type": "string", "description": "Target domain, IP, hostname, email address, OR cryptocurrency wallet address."},
        "modules": {"type": "string", "description": "CRITICAL: Comma-separated list of INTERNAL module IDs (must start with 'sfp_'). Example: 'sfp_whois,sfp_dnsresolve'. Do NOT use friendly names like 'whois'."},
        "additional_args": {"type": "string", "description": "Extra flags (e.g., '-q' for quiet)"}
    },
    "required": ["target"]
})
def tool_spiderfoot(args):
    target = args.get("target")
    modules = args.get("modules", "")
    additional_args = args.get("additional_args", "")
    
    command = f"spiderfoot -s {target}"
    
    if modules:
        # Security/Sanity check: Ensure user is trying to use sfp_ modules
        if "sfp_" not in modules and modules != "all":
            return {"error": "Invalid Module Format. You must use internal IDs starting with 'sfp_'. Use spiderfoot_list_modules to find them.", "success": False}
        command += f" -m {modules}"
    else:
        # Default to 'investigate' use case if no specific modules provided
        # This prevents running ALL modules which takes too long and causes timeouts
        command += " -u investigate"
        
    if additional_args:
        command += f" {additional_args}"
    
    return execute_command(command)

@register("sherlock_scan", "Find usernames across social networks (Sherlock)", {
    "type": "object",
    "properties": {
        "username": {"type": "string", "description": "The username to hunt for"},
        "additional_args": {"type": "string", "description": "--print-found (default) or other flags"}
    },
    "required": ["username"]
})
def tool_sherlock(args):
    username = args.get("username")
    command = f"sherlock {username} --timeout 5 --print-found"
    return execute_command(command)

@register("theharvester_scan", "Gather emails, subdomains, hosts (theHarvester)", {
    "type": "object",
    "properties": {
        "domain": {"type": "string", "description": "Target domain (e.g. example.com)"},
        "limit": {"type": "integer", "description": "Limit results", "default": 500},
        "source": {"type": "string", "description": "Source (google, bing, duckduckgo, etc)", "default": "all"}
    },
    "required": ["domain"]
})
@register("theharvester_scan", "Gather emails, subdomains, hosts (theHarvester)", {
    "type": "object",
    "properties": {
        "domain": {"type": "string", "description": "Target domain (e.g. example.com)"},
        "limit": {"type": "integer", "description": "Limit results", "default": 500},
        "source": {"type": "string", "description": "Source (google, bing, duckduckgo, etc)", "default": "all"}
    },
    "required": ["domain"]
})
def tool_theharvester(args):
    domain = args.get("domain")
    limit = args.get("limit", 500)
    source = args.get("source", "all")
    command = f"theHarvester -d {domain} -l {limit} -b {source}"
    return execute_command(command)

@register("recon_ng_scan", "Run Recon-ng modules via resource script", {
    "type": "object",
    "properties": {
        "target": {"type": "string", "description": "Target domain or entity"},
        "modules": {"type": "string", "description": "Comma-separated list of modules to run (default: recon/domains-hosts/hackertarget)", "default": "recon/domains-hosts/hackertarget"}
    },
    "required": ["target"]
})
def tool_recon_ng(args):
    target = args.get("target")
    modules = args.get("modules", "recon/domains-hosts/hackertarget")
    
    # Create a temporary resource script
    rc_content = f"workspaces select default\\n"
    for module in modules.split(","):
        module = module.strip()
        rc_content += f"modules load {module}\\n"
        rc_content += f"options set SOURCE {target}\\n"
        rc_content += f"run\\n"
    rc_content += "show hosts\\n"
    rc_content += "exit\\n"
    
    rc_file = "/tmp/mcp_recon.rc"
    try:
        with open(rc_file, "w") as f:
            f.write(rc_content)
    except Exception as e:
        return {"error": f"Failed to write RC file: {e}", "success": False}
        
    # Execute recon-ng with the resource file
    return execute_command(f"recon-ng -r {rc_file} --no-analytics")

@register("blockchair_lookup", "Crypto wallet/transaction lookup via Blockchair", {
    "type": "object",
    "properties": {
        "query": {"type": "string", "description": "Wallet address or Transaction ID"},
        "chain": {"type": "string", "description": "Blockchain to search (bitcoin, ethereum, litecoin, etc.)", "default": "bitcoin"}
    },
    "required": ["query"]
})
def tool_blockchair(args):
    query = args.get("query")
    chain = args.get("chain", "bitcoin")
    api_key = os.environ.get("BLOCKCHAIR_API_KEY", "") # Ideally from env
    
    base_url = f"https://api.blockchair.com/{chain}/dashboards/address/{query}"
    params = {}
    if api_key:
        params["key"] = api_key
        
    try:
        response = requests.get(base_url, params=params, timeout=10)
        if response.status_code == 200:
            return response.json()
        else:
            return {"error": f"API Error: {response.status_code}", "body": response.text}
    except Exception as e:
        return {"error": str(e)}

@register("dehashed_lookup", "Search leaked credentials via DeHashed", {
    "type": "object",
    "properties": {
        "query": {"type": "string", "description": "Email, username, IP, name, etc."},
    },
    "required": ["query"]
})
def tool_dehashed(args):
    query = args.get("query")
    email = os.environ.get("DEHASHED_EMAIL")
    api_key = os.environ.get("DEHASHED_API_KEY")
    
    if not email or not api_key:
        return {"error": "DeHashed API credentials not found in environment (DEHASHED_EMAIL, DEHASHED_API_KEY)."}
        
    url = "https://api.dehashed.com/search"
    params = {"query": query}
    headers = {"Accept": "application/json"}
    
    try:
        response = requests.get(
            url, 
            params=params, 
            headers=headers, 
            auth=(email, api_key),
            timeout=10
        )
        if response.status_code == 200:
            return response.json()
        else:
            return {"error": f"API Error: {response.status_code}", "body": response.text}
    except Exception as e:
        return {"error": str(e)}

# --- MCP JSON-RPC ENDPOINTS ---

@app.route("/mcp", methods=["POST"])
def handle_mcp():
    """Standard MCP Entry Point"""
    req = request.json
    if not req:
        return jsonify({"error": "Invalid JSON"}), 400

    req_id = req.get("id")
    method = req.get("method")
    
    # Capability 1: List Tools
    if method == "tools/list":
        return jsonify({
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "tools": [
                    {"name": t["name"], "description": t["description"], "inputSchema": t["inputSchema"]}
                    for t in TOOLS.values()
                ]
            }
        })

    # Capability 2: Call Tool
    elif method == "tools/call":
        params = req.get("params", {})
        tool_name = params.get("name")
        args = params.get("arguments", {})
        
        if tool_name not in TOOLS:
            return jsonify({
                "jsonrpc": "2.0", 
                "id": req_id, 
                "error": {"code": -32601, "message": f"Tool '{tool_name}' not found"}
            })
        
        try:
            logger.info(f"Calling tool: {tool_name} with args: {args}")
            # Execute the tool function
            result = TOOLS[tool_name]["function"](args)
            
            return jsonify({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(result, indent=2)}]
                }
            })
        except Exception as e:
            logger.error(f"Tool execution failed: {e}")
            return jsonify({
                "jsonrpc": "2.0", 
                "id": req_id, 
                "error": {"code": -32000, "message": str(e)}
            })

    return jsonify({"jsonrpc": "2.0", "error": {"code": -32600, "message": "Invalid Request"}})

@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "online", 
        "protocol": "MCP",
        "tool_count": len(TOOLS),
        "tools": list(TOOLS.keys())
    })

def parse_args():
    parser = argparse.ArgumentParser(description="MCP Kali Linux Server")
    parser.add_argument("--port", type=int, default=MCP_PORT, help=f"Port (default: {MCP_PORT})")
    parser.add_argument("--host", type=str, default=MCP_HOST, help=f"Host (default: {MCP_HOST})")
    return parser.parse_args()

if __name__ == "__main__":
    args = parse_args()
    logger.info(f"🚀 MCP Kali Server running on {args.host}:{args.port}")
    logger.info(f"🔧 Loaded {len(TOOLS)} tools: {', '.join(TOOLS.keys())}")
    app.run(host=args.host, port=args.port)