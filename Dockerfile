# Use the official Kali Linux rolling image
FROM kalilinux/kali-rolling

# Set non-interactive mode (prevents "Select geographic area" prompts)
ENV DEBIAN_FRONTEND=noninteractive

# --- LAYER 1: SYSTEM DEPENDENCIES (Cached unless you change this block) ---
# 1. 'apt-get update' is REQUIRED to find packages, but we SKIP 'upgrade'
# 2. We use --no-install-recommends to keep the image small
# 3. We clean up immediately to reduce image size
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-pip \
    python3-venv \
    curl \
    git \
    # Only the specific tools you listed (No huge metapackages)
    nmap \
    gobuster \
    dirb \
    nikto \
    sqlmap \
    hydra \
    enum4linux \
    wpscan \
    sherlock \
    theharvester \
    amass \
    sublist3r \
    # WARNING: Metasploit is huge. Remove this line if you don't strictly need it to save ~3 mins.
    metasploit-framework \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# --- LAYER 2: PYTHON DEPENDENCIES (Cached unless requirements.txt changes) ---
COPY requirements.txt .
# Use --break-system-packages (Safe in Docker) to avoid venv overhead for simple agents
RUN pip3 install --no-cache-dir -r requirements.txt --break-system-packages

# --- LAYER 3: YOUR CODE (This changes most often, so we put it last) ---
COPY . .

# Default command
CMD ["/bin/bash"]