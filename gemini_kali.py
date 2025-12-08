import os
import requests
import re
import google.generativeai as genai
from requests.exceptions import ReadTimeout

# --- CONFIGURATION ---
# TODO: PASTE YOUR KEY HERE
os.environ["GEMINI_API_KEY"] = "AIzaSyCIIPTzotZ0TGJFlhsP5r40zu2hS3VzPQ8"
KALI_API_URL = "http://127.0.0.1:5000/api/command"

# Using Flash for speed, but instructions help it act smart
genai.configure(api_key=os.environ["GEMINI_API_KEY"])

# --- INTELLIGENT COMMAND HANDLER ---

def safety_check_command(command: str) -> str:
    """
    Analyzes commands for performance killers and blocks them before execution.
    Returns None if safe, or a warning string if blocked.
    """
    cmd = command.lower()
    
    # RULE 1: Block full port scans (-p-) on subnets (anything with /)
    # Regex looks for nmap... -p- ... and a subnet mask like /24, /16
    if "nmap" in cmd and "-p-" in cmd and re.search(r"/\d{1,2}", cmd):
        return (
            "⚠️ PERFORMANCE BLOCK: You attempted to run 'nmap -p-' on an entire subnet. "
            "This will time out. \n"
            "OPTIMIZATION STRATEGY:\n"
            "1. Run a Ping Scan first: `nmap -sn <subnet>`\n"
            "2. Run Fast Scan on live hosts: `nmap -F <ip>`\n"
            "3. Only use `-p-` on single, verified IP addresses."
        )

    # RULE 2: Block Aggressive scans (-A) on subnets
    if "nmap" in cmd and "-a" in cmd and re.search(r"/\d{1,2}", cmd):
        return "⚠️ PERFORMANCE BLOCK: Do not use Aggressive Scan (-A) on a subnet. Scan live hosts individually."

    # RULE 3: Output Redirection without Reading
    if ">" in cmd and "cat" not in cmd and "echo" not in cmd and "-o" not in cmd:
        return "⚠️ LOGIC BLOCK: You used '>' to hide output but didn't read it. Use `tee` or read the file immediately after."

    return None

def execute_terminal_command(command: str, reasoning: str):
    """
    Executes a Linux shell command on the Kali VM.
    Args:
        command: The shell command.
        reasoning: Explain WHY you are using this specific command/tool.
    """
    print(f"\n[Agent] 🧠 Reasoning: {reasoning}")
    
    # 1. Run the Safety/Optimization Check
    warning = safety_check_command(command)
    if warning:
        print(f"[Agent] 🛑 Blocked inefficient command: {command}")
        return warning

    print(f"[Agent] 💻 Executing: {command}")
    
    # 2. Safety Block (Destructive commands)
    forbidden = ["rm -rf", ":(){:|:&};:", "mkfs", "dd if=/dev/zero", "shutdown", "reboot"]
    if any(bad in command for bad in forbidden):
        return "Error: Command blocked by safety filter."

    try:
        payload = {"command": command}
        # 3. Timeout set to 5 minutes (300s). 
        # If it takes longer, we assume the strategy was bad.
        response = requests.post(KALI_API_URL, json=payload, timeout=300)
        result = response.json()
        
        if result.get("success"):
            output = result.get("stdout", "")
            error = result.get("stderr", "")
            full_report = f"{output}\n{error}".strip()
            
            if not full_report:
                return "Command executed but returned NO output."
                
            if len(full_report) > 50000:
                return f"Output truncated (first 50k chars):\n{full_report[:50000]}"
            return full_report
        else:
            return f"System Error: {result}"

    except ReadTimeout:
        # 4. Smart Timeout Handling
        print("[Agent] ⏳ Command timed out!")
        return (
            "TIMEOUT ERROR: The command took too long (> 5 minutes). \n"
            "This usually means your scan scope was too wide.\n"
            "ACTION REQUIRED: Break the task down. Scan for live hosts first, then scan ports on specific IPs."
        )
    except Exception as e:
        return f"Connection Failed: {e}"

def get_installed_tools_list():
    return """
    AVAILABLE ARSENAL:
    1. RECON: nmap, masscan, netdiscover
    2. OSINT: sherlock, holehe, theharvester, sublist3r
    3. WEB: nikto, gobuster, wpscan, curl, wget
    4. GENERAL: grep, cat, awk, sed
    """

# --- SYSTEM PROMPT (THE STRATEGIST) ---

system_instruction = """
You are an Intelligent Cyber Commander. You operate a Kali Linux terminal.

**CORE DOCTRINE: EFFICIENCY FIRST**
Your goal is not just to run commands, but to run the *right* commands that yield results quickly.

**RULES OF ENGAGEMENT:**
1. **NO "PRAY AND SPRAY":** Never run heavy scans (like `nmap -p-` or `-A`) on a whole subnet (CIDR /24). It is mathematically impossible to finish in time.
2. **THE KILL CHAIN:**
   - **Phase 1 (Discovery):** Use lightweight tools (`nmap -sn`, `netdiscover`) to find WHO is alive.
   - **Phase 2 (Triage):** Use fast scans (`nmap -F`) on those specific IP addresses.
   - **Phase 3 (Deep Dive):** Only when you find an interesting port (like 80 or 445), run heavy tools (`nikto`, `nmap -sV`) on that ONE target.
3. **SELF-CORRECTION:** If a tool fails or times out, do not apologize. Analyze WHY (e.g., "Scan was too big") and try a smaller, more targeted command immediately.
4. **ADAPTABILITY:** If `nmap` is blocked or slow, consider `masscan` or checking `arp` tables.

**OUTPUT FORMAT:**
- State your reasoning briefly.
- Execute the command.
- Summarize findings data-centrically.
"""

# --- INITIALIZATION ---

tools = [execute_terminal_command, get_installed_tools_list]

model = genai.GenerativeModel(
    model_name='gemini-2.5-flash',
    tools=tools,
    system_instruction=system_instruction
)

chat = model.start_chat(enable_automatic_function_calling=True)

# --- RUN LOOP ---
print("💀 Intelligent Kali Agent Online.")
print("Optimized for speed and smart decision making.")

while True:
    try:
        user_input = input("\nRequest: ")
        if user_input.lower() in ['quit', 'exit']:
            break
        
        response = chat.send_message(user_input)
        print(f"\nGemini: {response.text}")
        
    except Exception as e:
        print(f"Error: {e}")