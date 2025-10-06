"""Webhook utility functions for Telegram bots."""
import logging
import time

logger = logging.getLogger(__name__)

def ensure_webhook_deleted(bot):
    """
    Ensures that any active webhook is deleted before starting polling.
    
    Args:
        bot: The Telegram bot instance
        
    Returns:
        bool: True if webhook was deleted or no webhook was active, False on error
    """
    try:
        # Get current webhook info
        webhook_info = bot.get_webhook_info()
        
        # Check if webhook is active
        if webhook_info.url:
            logger.info(f"Deleting active webhook: {webhook_info.url}")
            bot.delete_webhook()
            logger.info("Webhook deleted successfully")
            
            # Add a small delay to ensure Telegram API processes the deletion
            time.sleep(1)
            
            # Verify webhook was actually deleted
            webhook_info = bot.get_webhook_info()
            if webhook_info.url:
                logger.warning("Webhook still active after deletion attempt, forcing deletion...")
                # Try with drop_pending_updates flag
                bot.delete_webhook(drop_pending_updates=True)
                time.sleep(1)
                
                # Final verification
                webhook_info = bot.get_webhook_info()
                if webhook_info.url:
                    logger.error(f"Failed to delete webhook: {webhook_info.url}")
                    return False
        else:
            logger.info("No active webhook found")
            
        return True
    except Exception as e:
        logger.error(f"Error handling webhook: {e}")
        return False
        return False