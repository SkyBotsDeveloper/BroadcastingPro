"""
Configuration module for the Telegram Broadcasting Bot.
Loads all environment variables and provides centralized configuration.
"""

import os
import sys
from dotenv import load_dotenv

# Load environment variables from .env file (for local development)
load_dotenv()


class Config:
    """Bot configuration from environment variables."""
    
    # Telegram Bot Token from @BotFather
    BOT_TOKEN: str = os.getenv("BOT_TOKEN", "").strip()
    
    # MongoDB connection URL
    MONGO_URL: str = os.getenv("MONGO_URL", "").strip()
    
    # API credentials for Pyrogram (get from my.telegram.org)
    API_HASH: str = os.getenv("API_HASH", "").strip()
    
    @staticmethod
    def _safe_int(value: str, default: int = 0) -> int:
        """Safely convert string to int."""
        if not value:
            return default
        try:
            cleaned = value.strip()
            return int(cleaned) if cleaned else default
        except (ValueError, TypeError):
            return default
    
    @staticmethod
    def _safe_float(value: str, default: float = 0.05) -> float:
        """Safely convert string to float."""
        if not value:
            return default
        try:
            cleaned = value.strip()
            return float(cleaned) if cleaned else default
        except (ValueError, TypeError):
            return default
    
    # Owner's Telegram User ID (only this user can use the bot)
    OWNER_ID: int = _safe_int.__func__(os.getenv("OWNER_ID", ""), 0)
    
    # API ID
    API_ID: int = _safe_int.__func__(os.getenv("API_ID", ""), 0)
    
    # Broadcasting settings
    BATCH_SIZE: int = _safe_int.__func__(os.getenv("BATCH_SIZE", ""), 25)
    BROADCAST_DELAY: float = _safe_float.__func__(os.getenv("BROADCAST_DELAY", ""), 0.05)
    
    @classmethod
    def validate(cls) -> tuple[bool, list[str]]:
        """
        Validate that all required configuration is present.
        Returns tuple of (is_valid, list_of_errors).
        """
        errors = []
        
        if not cls.BOT_TOKEN:
            errors.append("BOT_TOKEN is missing")
        elif not cls.BOT_TOKEN.count(":") == 1:
            errors.append("BOT_TOKEN format is invalid (should be like 123456:ABC-DEF)")
        
        if not cls.OWNER_ID or cls.OWNER_ID == 0:
            errors.append("OWNER_ID is missing or invalid")
        
        if not cls.MONGO_URL:
            errors.append("MONGO_URL is missing")
        elif not cls.MONGO_URL.startswith(("mongodb://", "mongodb+srv://")):
            errors.append("MONGO_URL format is invalid")
        
        if not cls.API_ID or cls.API_ID == 0:
            errors.append("API_ID is missing or invalid")
        
        if not cls.API_HASH:
            errors.append("API_HASH is missing")
        elif len(cls.API_HASH) != 32:
            errors.append("API_HASH should be 32 characters")
        
        if errors:
            print("Configuration Errors:")
            for error in errors:
                print(f"  - {error}")
            return False, errors
        
        return True, []
    
    @classmethod
    def print_config(cls):
        """Print current configuration (hiding sensitive data)."""
        print("Current Configuration:")
        print(f"  BOT_TOKEN: {'*' * 10}...{cls.BOT_TOKEN[-10:] if cls.BOT_TOKEN else 'NOT SET'}")
        print(f"  OWNER_ID: {cls.OWNER_ID}")
        print(f"  MONGO_URL: {'*' * 20}...{cls.MONGO_URL[-20:] if cls.MONGO_URL else 'NOT SET'}")
        print(f"  API_ID: {cls.API_ID}")
        print(f"  API_HASH: {'*' * 10}...{cls.API_HASH[-6:] if cls.API_HASH else 'NOT SET'}")
        print(f"  BATCH_SIZE: {cls.BATCH_SIZE}")
        print(f"  BROADCAST_DELAY: {cls.BROADCAST_DELAY}")
