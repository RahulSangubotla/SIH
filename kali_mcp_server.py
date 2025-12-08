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

# --- ROBUST COMMAND EXECUTOR (From kali_server.py) ---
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

# --- TOOL DEFINITIONS (Ported from kali_server.py) ---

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

@register("dirb_scan", "Web content scanner", {
    "type": "object",
    "properties": {
        "url": {"type": "string"},
        "wordlist": {"type": "string", "default": "/usr/share/wordlists/dirb/common.txt"},
        "additional_args": {"type": "string"}
    },
    "required": ["url"]
})
def tool_dirb(args):
    url = args.get("url")
    wordlist = args.get("wordlist", "/usr/share/wordlists/dirb/common.txt")
    additional_args = args.get("additional_args", "")
    
    command = f"dirb {url} {wordlist}"
    if additional_args:
        command += f" {additional_args}"
    
    return execute_command(command)

@register("nikto_scan", "Web vulnerability scanner", {
    "type": "object",
    "properties": {
        "target": {"type": "string"},
        "additional_args": {"type": "string"}
    },
    "required": ["target"]
})
def tool_nikto(args):
    target = args.get("target")
    additional_args = args.get("additional_args", "")
    
    command = f"nikto -h {target}"
    if additional_args:
        command += f" {additional_args}"
    
    return execute_command(command)

@register("sqlmap_scan", "SQL injection detection and exploitation", {
    "type": "object",
    "properties": {
        "url": {"type": "string"},
        "data": {"type": "string", "description": "POST data string"},
        "additional_args": {"type": "string"}
    },
    "required": ["url"]
})
def tool_sqlmap(args):
    url = args.get("url")
    data = args.get("data", "")
    additional_args = args.get("additional_args", "")
    
    command = f"sqlmap -u {url} --batch"
    if data:
        command += f" --data=\"{data}\""
    if additional_args:
        command += f" {additional_args}"
    
    return execute_command(command)

@register("metasploit_run", "Execute Metasploit modules", {
    "type": "object",
    "properties": {
        "module": {"type": "string", "description": "e.g., exploit/unix/ftp/vsftpd_234_backdoor"},
        "options": {"type": "object", "description": "Key-value pairs for RHOSTS, LPORT, etc."}
    },
    "required": ["module"]
})
def tool_metasploit(args):
    module = args.get("module")
    options = args.get("options", {})
    
    # Create resource script content
    resource_content = f"use {module}\n"
    for key, value in options.items():
        resource_content += f"set {key} {value}\n"
    resource_content += "exploit\n"
    
    # Write to temp file
    resource_file = "/tmp/mcp_msf_resource.rc"
    try:
        with open(resource_file, "w") as f:
            f.write(resource_content)
        
        command = f"msfconsole -q -r {resource_file}"
        result = execute_command(command)
    except Exception as e:
        return {"error": str(e), "success": False}
    finally:
        if os.path.exists(resource_file):
            try:
                os.remove(resource_file)
            except:
                pass
    
    return result

@register("hydra_brute", "Online password cracking", {
    "type": "object",
    "properties": {
        "target": {"type": "string"},
        "service": {"type": "string", "description": "ssh, ftp, telnet, etc."},
        "username": {"type": "string"},
        "password_list": {"type": "string", "description": "Path to password wordlist"},
        "additional_args": {"type": "string"}
    },
    "required": ["target", "service"]
})
def tool_hydra(args):
    target = args.get("target")
    service = args.get("service")
    username = args.get("username", "root")
    password_list = args.get("password_list", "/usr/share/wordlists/rockyou.txt")
    additional_args = args.get("additional_args", "")
    
    command = f"hydra -t 4 -l {username} -P {password_list}"
    if additional_args:
        command += f" {additional_args}"
    command += f" {target} {service}"
    
    return execute_command(command)

@register("enum4linux", "Windows/Samba enumeration", {
    "type": "object",
    "properties": {
        "target": {"type": "string"},
        "additional_args": {"type": "string", "default": "-a"}
    },
    "required": ["target"]
})
def tool_enum4linux(args):
    target = args.get("target")
    additional_args = args.get("additional_args", "-a")
    return execute_command(f"enum4linux {additional_args} {target}")

@register("wpscan", "WordPress Security Scanner", {
    "type": "object",
    "properties": {
        "url": {"type": "string"},
        "additional_args": {"type": "string"}
    },
    "required": ["url"]
})
def tool_wpscan(args):
    url = args.get("url")
    additional_args = args.get("additional_args", "")
    return execute_command(f"wpscan --url {url} {additional_args}")

@register("spiderfoot_scan", "Automated OSINT collection using SpiderFoot", {
    "type": "object",
    "properties": {
        "target": {"type": "string", "description": "Target domain, IP, hostname, or email address"},
        "modules": {"type": "string", "description": "Comma-separated list of modules to enable (e.g., 'whois,s3bucket'). Leave empty for all modules."},
        "additional_args": {"type": "string", "description": "Extra flags (e.g., '-q' for quiet)"}
    },
    "required": ["target"]
})
def tool_spiderfoot(args):
    target = args.get("target")
    modules = args.get("modules", "")
    additional_args = args.get("additional_args", "")
    
    # -s forces CLI mode (scan target)
    command = f"spiderfoot -s {target}"
    
    if modules:
        command += f" -m {modules}"
        
    if additional_args:
        command += f" {additional_args}"
    
    # Note: SpiderFoot scans can be long. Consider increasing COMMAND_TIMEOUT
    # in the configuration section if you plan to run full scans.
    return execute_command(command)

# --- NEW OSINT TOOLS FROM AWESOME LISTS ---

@register("osint_discovery", "List all available OSINT tools on the server", {
    "type": "object",
    "properties": {},
    "required": []
})
def tool_osint_discovery(args):
    """
    Helps the LLM know what tools are installed and ready to use.
    """
    tools = [
        "sherlock (Username availability)",
        "theHarvester (Emails, subdomains, IPs)",
        "amass (Deep DNS enumeration)",
        "sublist3r (Fast subdomain enumeration)",
        "recon-ng (Web Reconnaissance framework)",
        "dnsrecon (DNS enumeration)"
    ]
    return {"status": "available", "tools": tools}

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
    # Sherlock takes time, so we limit to specific popular sites to keep it fast
    # Remove '--site ...' if you want a full scan (warning: slow)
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
def tool_theharvester(args):
    domain = args.get("domain")
    limit = args.get("limit", 500)
    source = args.get("source", "all")
    command = f"theHarvester -d {domain} -l {limit} -b {source}"
    return execute_command(command)

@register("amass_enum", "Deep DNS Enumeration (Amass)", {
    "type": "object",
    "properties": {
        "domain": {"type": "string", "description": "Target domain"},
        "passive": {"type": "boolean", "description": "Run passive scan only (faster)", "default": True}
    },
    "required": ["domain"]
})
def tool_amass(args):
    domain = args.get("domain")
    passive = args.get("passive", True)
    flags = "-passive" if passive else "-active"
    command = f"amass enum {flags} -d {domain}"
    return execute_command(command)

@register("sublist3r_scan", "Fast Subdomain Enumeration (Sublist3r)", {
    "type": "object",
    "properties": {
        "domain": {"type": "string", "description": "Target domain"},
        "threads": {"type": "integer", "default": 10}
    },
    "required": ["domain"]
})
def tool_sublist3r(args):
    domain = args.get("domain")
    threads = args.get("threads", 10)
    command = f"sublist3r -d {domain} -t {threads}"
    return execute_command(command)

@register("get_blockchain_address_info", "Retrieve public intelligence and transaction history for blockchain address", {
    "type": "object",
    "properties": {
        "address": {"type": "string", "description": "The crypto wallet address (e.g. 0x...)"}
    },
    "required": ["address"]
})
def tool_blockchain_info(args):
    address = args.get("address")
    # Using BlockCypher free tier for ETH
    # NOTE: This is a public API and might have rate limits.
    url = f"https://api.blockcypher.com/v1/eth/main/addrs/{address}"
    command = f"curl -s {url}" 
    return execute_command(command)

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
            
            # Format output for MCP (content array)
            # We serialize the full result (stdout/stderr) into the text block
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