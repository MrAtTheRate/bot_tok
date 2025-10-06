"""Bot validation utilities for Telegram bots."""
import logging
from typing import Tuple, Optional

from telegram import Bot
from telegram.error import TelegramError, Unauthorized, InvalidToken

logger = logging.getLogger(__name__)

def check_bot_validity(token: str) -> Tuple[bool, Optional[str]]:
    """
    Check if a bot token is valid and the bot is operational.
    
    Args:
        token: The Telegram bot token to check
        
    Returns:
        Tuple[bool, Optional[str]]: (is_valid, error_message)
    """
    try:
        # Create a bot instance to test the token
        bot = Bot(token)
        
        # Try to get bot info - this will fail if token is invalid
        bot_info = bot.get_me()
        
        logger.info(f"Bot validation successful: {bot_info.username} (ID: {bot_info.id})")
        return True, None
        
    except InvalidToken:
        error_msg = "Invalid bot token format"
        logger.error(error_msg)
        return False, error_msg
        
    except Unauthorized:
        error_msg = "Bot token is unauthorized or has been revoked"
        logger.error(error_msg)
        return False, error_msg
        
    except TelegramError as e:
        error_msg = f"Telegram API error: {str(e)}"
        logger.error(error_msg)
        return False, error_msg
        
    except Exception as e:
        error_msg = f"Unexpected error checking bot: {str(e)}"
        logger.error(error_msg)
        return False, error_msg


def delete_bot_token(coll, token: str) -> bool:
    """
    Delete a bot token from the database.
    
    Args:
        coll: MongoDB collection
        token: The bot token to delete
        
    Returns:
        bool: True if successful, False otherwise
    """
    try:
        result = coll.delete_one({"token": token})
        success = result.deleted_count > 0
        
        if success:
            logger.info(f"Successfully deleted bot token from database")
        else:
            logger.warning(f"No bot token found to delete in database")
            
        return success
        
    except Exception as e:
        logger.error(f"Failed to delete bot token: {e}")
        return False