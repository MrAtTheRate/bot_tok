"""Telegram Multi-Bot Manager with MongoDB storage.

This script starts a master bot plus one worker bot per token stored in a
MongoDB collection. The master bot offers admin commands to manage worker bots.
"""
from __future__ import annotations

import logging
import sys
import asyncio
import concurrent.futures
from typing import Dict, List

from telegram.ext import Updater, CommandHandler

from config import MONGODB_URI, MASTER_BOT_TOKEN, ADMIN_IDS, REQUEST_KWARGS
from utils.db import get_mongo_collection, fetch_tokens, get_messages_collection
from utils.webhook import ensure_webhook_deleted
from handlers.master_commands import (
    cmd_addtoken, cmd_listtokens, cmd_stats, cmd_help, 
    cmd_start, cmd_scan_git, get_running_workers,
    cmd_set_message, cmd_list_messages, cmd_delete_message,
    cmd_check_bot, cmd_check_all_bots
)
from worker.bot import create_worker_bot


def setup_logging():
    """Configure logging with enhanced format and level."""
    logging.basicConfig(
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        level=logging.INFO,
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler("bot.log")
        ]
    )


def validate_environment():
    """Validate required environment variables."""
    if not MONGODB_URI:
        raise SystemExit("MONGODB_URI environment variable is not set. Please configure it.")
    
    if not MASTER_BOT_TOKEN:
        raise SystemExit("MASTER_BOT_TOKEN environment variable is not set. Please configure it.")


async def start_worker_bot(token, msg_coll):
    """Start a single worker bot asynchronously."""
    try:
        updater = create_worker_bot(token)
        # Store message collection in bot_data for handlers to access
        updater.dispatcher.bot_data["msg_coll"] = msg_coll
        return token, updater
    except Exception as e:
        logging.error("Failed to start worker bot: %s", e)
        return token, None

async def start_worker_bots_concurrently(coll, msg_coll):
    """Start worker bots concurrently for all tokens in the database."""
    running_workers = get_running_workers()
    tokens = list(fetch_tokens(coll))
    
    # Filter out tokens that are already running
    tokens_to_start = [token for token in tokens if token not in running_workers]
    
    if not tokens_to_start:
        logging.info("No new worker bots to start")
        return
    
    # Create tasks for starting bots concurrently
    tasks = [start_worker_bot(token, msg_coll) for token in tokens_to_start]
    
    # Run tasks concurrently and gather results
    results = await asyncio.gather(*tasks)
    
    # Process results
    success_count = 0
    for token, updater in results:
        if updater:
            running_workers[token] = updater
            success_count += 1
    
    logging.info("Started %d worker bots concurrently, %d failed", 
                success_count, len(tokens_to_start) - success_count)


def setup_master_bot(coll, msg_coll):
    """Configure and start the master bot."""
    try:
        master_updater = Updater(token=MASTER_BOT_TOKEN, use_context=True)
        dispatcher = master_updater.dispatcher
        
        # Ensure webhook is deleted before starting polling
        ensure_webhook_deleted(master_updater.bot)
        
        # Store MongoDB collection and admin IDs in bot_data for handlers to access
        dispatcher.bot_data["coll"] = coll
        dispatcher.bot_data["msg_coll"] = msg_coll
        dispatcher.bot_data["admin_ids"] = ADMIN_IDS
        
        # Register command handlers
        dispatcher.add_handler(CommandHandler("addtoken", cmd_addtoken))
        dispatcher.add_handler(CommandHandler("listtokens", cmd_listtokens))
        dispatcher.add_handler(CommandHandler("stats", cmd_stats))
        dispatcher.add_handler(CommandHandler("help", cmd_help))
        dispatcher.add_handler(CommandHandler("start", cmd_start))
        dispatcher.add_handler(CommandHandler("scan_git", cmd_scan_git))
        dispatcher.add_handler(CommandHandler("setmessage", cmd_set_message))
        dispatcher.add_handler(CommandHandler("listmessages", cmd_list_messages))
        dispatcher.add_handler(CommandHandler("delmessage", cmd_delete_message))
        dispatcher.add_handler(CommandHandler("checkbot", cmd_check_bot))
        dispatcher.add_handler(CommandHandler("checkallbots", cmd_check_all_bots))
        
        # Add error handler
        dispatcher.add_error_handler(error_handler)
        
        # Start the bot
        master_updater.start_polling()
        logging.info("Master bot started. Send /help to it for commands.")
        
        return master_updater
    
    except Exception as e:
        logging.critical("Failed to start master bot: %s", e)
        raise SystemExit("Critical error: Could not start master bot")


def error_handler(update, context):
    """Global error handler for the bot."""
    logging.error("Update '%s' caused error: %s", update, context.error)
    
    # Notify user about the error if possible
    if update and update.effective_chat:
        context.bot.send_message(
            chat_id=update.effective_chat.id,
            text="Sorry, an error occurred while processing your request."
        )


def main():
    """Main entry point for the application."""
    try:
        # Setup logging
        setup_logging()
        
        # Validate environment
        validate_environment()
        
        # Connect to MongoDB
        coll = get_mongo_collection(MONGODB_URI)
        msg_coll = get_messages_collection(MONGODB_URI)
        logging.info("Connected to MongoDB successfully")
        
        # Start worker bots concurrently
        asyncio.run(start_worker_bots_concurrently(coll, msg_coll))
        
        # Setup and start master bot
        master_updater = setup_master_bot(coll, msg_coll)
        
        # Run the bot until the user presses Ctrl-C
        master_updater.idle()
        
    except KeyboardInterrupt:
        logging.info("Bot stopped by user")
    except Exception as e:
        logging.critical("Unhandled exception: %s", e)
        return 1
    
    return 0


if __name__ == "__main__":
    sys.exit(main())