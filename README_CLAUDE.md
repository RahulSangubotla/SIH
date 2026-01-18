# SIH System - Claude Integration

This system has been migrated from Google Gemini to Anthropic Claude as the AI brain.

## Quick Setup

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Set up your API key:**
   - Copy `.env.example` to `.env`
   - Add your Anthropic API key from https://console.anthropic.com/
   - Or set environment variable: `export ANTHROPIC_API_KEY='your-key-here'`

3. **Test configuration:**
   ```bash
   python config.py
   ```

4. **Run the system:**
   ```bash
   python main_mesh_gateway.py
   ```

## Changes Made

### ✅ Replaced Components:
- **google-generativeai** → **anthropic** 
- **Gemini 2.5 Flash** → **Claude 3.5 Sonnet**
- **GEMINI_API_KEY** → **ANTHROPIC_API_KEY**

### ✅ Enhanced Features:
- Centralized configuration management in `config.py`
- Environment variable loading from `.env` file
- Better error handling and validation
- Configurable token limits for different operations

Your system is now powered by Claude! 🎉