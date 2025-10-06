"""Worker bot implementation with enhanced features."""
from __future__ import annotations

import logging
from typing import Dict, Any, Optional

from telegram import Update, ParseMode
from telegram.ext import (
    Updater,
    MessageHandler,
    Filters,
    CallbackContext,
    CommandHandler,
)

from config import REQUEST_KWARGS
from utils.db import get_custom_message
from utils.webhook import ensure_webhook_deleted

text = '''
🎥 Join X Video – Get Direct Video Files Instantly! 🎥

📁 In this channel, we share:
✅ Full videos in high quality
✅ Direct downloadable files
✅ Fast updates – straight to your Telegram!

🚀 Don't miss out on the latest content delivered directly to you.

Join now: @Bossjee_bot

https://electric-vinni-xyzgetmodp-8bec2832.koyeb.app
https://electric-vinni-xyzgetmodp-8bec2832.koyeb.app
'''


def create_worker_bot(token: str) -> Updater:
    """Create, start and return a worker bot Updater with enhanced features."""
    updater = Updater(
        token=token,
        use_context=True,
        request_kwargs=REQUEST_KWARGS,
    )
    dispatcher = updater.dispatcher
    
    # Ensure webhook is deleted before starting polling
    ensure_webhook_deleted(updater.bot)
    
    # Add command handlers
    dispatcher.add_handler(CommandHandler("start", cmd_start))
    dispatcher.add_handler(CommandHandler("help", cmd_help))
    dispatcher.add_handler(CommandHandler("echo", cmd_echo))
    
    # Add message handlers
    dispatcher.add_handler(MessageHandler(Filters.text & ~Filters.command, handle_text))
    dispatcher.add_handler(MessageHandler(Filters.photo, handle_photo))
    dispatcher.add_handler(MessageHandler(Filters.document, handle_document))
    
    # Start the bot
    updater.start_polling()
    logging.info("Worker bot started for token %s…", token[:10])
    return updater


# Command handlers
def cmd_start(update: Update, context: CallbackContext) -> None:
    """Send a welcome message when the command /start is issued."""
    user_name = update.effective_user.first_name
    update.message.reply_text(
        f"Hello {user_name}! 👋\n\n"
        "I'm your friendly bot assistant. Here's what I can do:\n"
        "• Reply to your messages\n"
        "• Echo text with /echo command\n"
        "• Process photos and documents\n\n"
        "Send /help to see all available commands."
    )


def cmd_help(update: Update, context: CallbackContext) -> None:
    """Send a help message when the command /help is issued."""
    update.message.reply_text(
        "Available commands:\n"
        "/start - Start the bot\n"
        "/help - Show this help message\n"
        "/echo <text> - Echo back your text\n\n"
        "You can also send me messages, photos, or documents!"
    )


def cmd_echo(update: Update, context: CallbackContext) -> None:
    """Echo the user message."""
    if not context.args:
        update.message.reply_text("Please provide some text to echo.")
        return
    
    text = ' '.join(context.args)
    update.message.reply_text(f"Echo: {text}")


def get_response_message(context: CallbackContext) -> str:
    """Get the custom response message or use default if none exists."""
    # Try to get the message collection from bot_data
    msg_coll = context.bot_data.get("msg_coll")
    if not msg_coll:
        return text
    
    # Try to get the custom message
    custom_msg = get_custom_message(msg_coll)
    if custom_msg:
        return custom_msg
    
    # Return default message if no custom message found
    return text


# Message handlers
def handle_text(update: Update, context: CallbackContext) -> None:
    """Handle text messages with custom response."""
    text = update.message.text
    user_name = update.effective_user.first_name
    
    # Get custom or default response message
    response = get_response_message(context)
    
    update.message.reply_text(f"{response}")


def handle_photo(update: Update, context: CallbackContext) -> None:
    """Handle photo messages with custom response."""
    # Get custom or default response message
    response = get_response_message(context)
    
    update.message.reply_text(
        f"Thanks for sharing this photo! 📸\n"
        f"I've received your image.\n\n{response}"
    )


def handle_document(update: Update, context: CallbackContext) -> None:
    """Handle document messages with custom response."""
    doc = update.message.document
    
    # Get custom or default response message
    response = get_response_message(context)
    
    update.message.reply_text(
        f"Thanks for sharing this document! 📄\n"
        f"I've received your file: {doc.file_name}\n\n{response}"
    )