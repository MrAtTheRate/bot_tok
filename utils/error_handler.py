"""Error handling utilities for the Telegram bot manager."""
from __future__ import annotations

import logging
import traceback
from typing import Callable, Any

from telegram import Update
from telegram.ext import CallbackContext

from utils.logger import get_logger

logger = get_logger(__name__)


def global_error_handler(update: Update, context: CallbackContext) -> None:
    """
    Global error handler for telegram bot.
    
    Args:
        update: The update that caused the error
        context: The context that caused the error
    """
    # Log the error
    logger.error(f"Update {update} caused error: {context.error}")
    
    # Log detailed traceback
    tb_list = traceback.format_exception(None, context.error, context.error.__traceback__)
    tb_string = "".join(tb_list)
    logger.error(f"Exception traceback:\n{tb_string}")
    
    # Notify user about the error if possible
    if update and update.effective_chat:
        context.bot.send_message(
            chat_id=update.effective_chat.id,
            text="Sorry, an error occurred while processing your request."
        )


def exception_handler(func: Callable) -> Callable:
    """
    Decorator for handling exceptions in bot commands.
    
    Args:
        func: The function to wrap
        
    Returns:
        Wrapped function with exception handling
    """
    def wrapper(update: Update, context: CallbackContext, *args: Any, **kwargs: Any) -> Any:
        try:
            return func(update, context, *args, **kwargs)
        except Exception as e:
            logger.error(f"Error in {func.__name__}: {e}")
            if update and update.effective_chat:
                context.bot.send_message(
                    chat_id=update.effective_chat.id,
                    text=f"Error executing command: {e}"
                )
    
    return wrapper