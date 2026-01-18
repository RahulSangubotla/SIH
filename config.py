# config.py
"""
Configuration management for the SIH System with Claude integration
"""
import os
from pathlib import Path

class Config:
    """Centralized configuration for the entire system"""
    
    # API Configuration
    ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
    
    # Claude Model Configuration
    CLAUDE_MODEL = "claude-3-5-sonnet-20241022"
    MAX_TOKENS_GUARDRAIL = 1000
    MAX_TOKENS_PLANNING = 2000
    MAX_TOKENS_SYNTHESIS = 4000
    MAX_TOKENS_ANALYSIS = 500
    
    # Server Configuration
    A2A_PORT = 8000
    MCP_SERVER_URL = "http://127.0.0.1:5000/mcp"
    
    # Logging Configuration
    LOG_LEVEL = "INFO"
    LOG_FORMAT = "%(asctime)s [MESH-NODE] %(message)s"
    
    @classmethod
    def validate_config(cls):
        """Validate that all required configuration is present"""
        errors = []
        
        if not cls.ANTHROPIC_API_KEY:
            errors.append("ANTHROPIC_API_KEY not found in environment variables")
            
        return errors
    
    @classmethod
    def load_from_env_file(cls, env_file_path=".env"):
        """Load configuration from a .env file"""
        env_path = Path(env_file_path)
        if env_path.exists():
            with open(env_path) as f:
                for line in f:
                    if line.strip() and not line.startswith('#'):
                        key, value = line.strip().split('=', 1)
                        os.environ[key] = value.strip('"').strip("'")
            
            # Reload the configuration
            cls.ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
            return True
        return False

# Example .env file content (create this file in your project root):
ENV_FILE_EXAMPLE = """
# Copy this to .env and add your actual API key
ANTHROPIC_API_KEY=your_anthropic_api_key_here
"""

if __name__ == "__main__":
    # Test configuration
    print("Current Configuration:")
    print(f"ANTHROPIC_API_KEY: {'✅ Set' if Config.ANTHROPIC_API_KEY else '❌ Not set'}")
    print(f"Claude Model: {Config.CLAUDE_MODEL}")
    print(f"A2A Port: {Config.A2A_PORT}")
    
    errors = Config.validate_config()
    if errors:
        print("\n⚠️  Configuration Issues:")
        for error in errors:
            print(f"   - {error}")
    else:
        print("\n✅ Configuration is valid!")