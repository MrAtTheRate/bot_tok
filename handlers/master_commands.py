"""Master bot command handlers."""
from __future__ import annotations

import logging
import re
import threading
from typing import Dict, List, Any

from telegram import Update
from telegram.ext import CallbackContext, Updater

from utils.db import store_token, fetch_tokens, save_custom_message, list_custom_messages, delete_custom_message
from utils.github import scan_github_for_tokens
from utils.bot_validator import check_bot_validity, delete_bot_token
from worker.bot import create_worker_bot

# Global variables
_running_workers: Dict[str, Updater] = {}
_running_lock = threading.RLock()

logger = logging.getLogger(__name__)


def _is_admin(user_id: int, admin_ids: set[int]) -> bool:
    """Return True if no admin list configured or user_id is in admin_ids."""
    return not admin_ids or user_id in admin_ids


def cmd_addtoken(update: Update, context: CallbackContext) -> None:
    """Add one or more bot tokens and start the corresponding worker bots."""
    admin_ids = context.bot_data.get("admin_ids", set())
    if not _is_admin(update.effective_user.id, admin_ids):
        update.message.reply_text("You are not authorized to use this command.")
        return

    if not context.args:
        update.message.reply_text("Usage: /addtoken <BOT_TOKEN> [<BOT_TOKEN2> …]")
        return

    coll = context.bot_data["coll"]

    added: list[str] = []
    for token in context.args:
        token = token.strip()
        if not token:
            continue
        # Store in DB first.
        try:
            store_token(coll, token)
        except Exception as exc:
            update.message.reply_text(f"Failed to store token: {exc}")
            continue

        # Start new worker bot if not already running.
        with _running_lock:
            if token in _running_workers:
                continue
            try:
                worker_updater = create_worker_bot(token)
                _running_workers[token] = worker_updater
                added.append(token)
            except Exception as exc:
                update.message.reply_text(f"Failed to start worker bot: {exc}")

    if added:
        update.message.reply_text(f"Started {len(added)} worker bot(s) ✅")
    else:
        update.message.reply_text("No new worker bots started (maybe they were already running).")


def cmd_listtokens(update: Update, context: CallbackContext) -> None:
    """List all stored bot tokens (masked for security)."""
    admin_ids = context.bot_data.get("admin_ids", set())
    if not _is_admin(update.effective_user.id, admin_ids):
        update.message.reply_text("You are not authorized to use this command.")
        return
        
    coll = context.bot_data["coll"]
    tokens = fetch_tokens(coll)
    if not tokens:
        update.message.reply_text("No tokens stored.")
    else:
        masked = [t[:5] + "…" + t[-5:] for t in tokens]
        update.message.reply_text("Stored tokens (masked):\n" + "\n".join(masked))


def cmd_stats(update: Update, context: CallbackContext) -> None:
    """Show token and worker-bot counts."""
    admin_ids = context.bot_data.get("admin_ids", set())
    if not _is_admin(update.effective_user.id, admin_ids):
        update.message.reply_text("You are not authorized to use this command.")
        return
        
    coll = context.bot_data["coll"]
    total = coll.count_documents({})
    live = len(_running_workers)
    update.message.reply_text(f"Stored tokens: {total}\nRunning worker bots: {live}")


def cmd_help(update: Update, context: CallbackContext) -> None:
    """Show help message with available commands."""
    admin_ids = context.bot_data.get("admin_ids", set())
    is_admin = _is_admin(update.effective_user.id, admin_ids)
    
    help_text = (
        "Available commands:\n"
        "/start - Start the bot\n"
        "/help - Show this help message\n"
    )
    
    if is_admin:
        help_text += (
            "\nAdmin commands:\n"
            "/addtoken <TOKEN …> - Add one or multiple worker bot tokens and start them\n"
            "/listtokens - List stored bot tokens\n"
            "/stats - Show token and worker-bot counts\n"
            "/scan_git <owner> <repo> <range> - Scan GitHub forks for BOT_TOKENs\n"
            "/setmessage <type> <message> - Set a custom message for worker bots\n"
            "/listmessages - List all custom messages\n"
            "/delmessage <type> - Delete a custom message\n"
            "/checkbot <token> - Check if a bot is working correctly\n"
            "/checkallbots - Check all bots and report status\n"
        )
    
    update.message.reply_text(help_text)


def cmd_start(update: Update, context: CallbackContext) -> None:
    """Send welcome message when the command /start is issued."""
    user_name = update.effective_user.first_name
    update.message.reply_text(
        f"Hello {user_name}! 👋\n\n"
        "I'm the master bot that manages worker bots. "
        "Send /help to see available commands."
    )


def cmd_scan_git(update: Update, context: CallbackContext) -> None:
    """Scan GitHub forks for BOT_TOKEN occurrences and add valid ones."""
    admin_ids = context.bot_data.get("admin_ids", set())
    if not _is_admin(update.effective_user.id, admin_ids):
        update.message.reply_text("You are not authorized to use this command.")
        return
    
    if len(context.args) < 3:
        update.message.reply_text(
            "Usage: /scan_git <owner> <repo> <range>\n"
            "Example: /scan_git username repo-name 1-10"
        )
        return
    
    owner = context.args[0]
    repo = context.args[1]
    range_str = context.args[2]
    
    try:
        start_page, end_page = map(int, range_str.split("-"))
    except ValueError:
        update.message.reply_text("Invalid range format. Use: start-end (e.g., 1-10)")
        return
    
    update.message.reply_text(
        f"Scanning GitHub forks for {owner}/{repo} (pages {start_page}-{end_page})...\n"
        "This may take some time."
    )
    
    # Start scanning in a separate thread to avoid blocking
    scan_github_for_tokens(update, context, owner, repo, start_page, end_page)


def cmd_set_message(update: Update, context: CallbackContext) -> None:
    """Set a custom message for worker bots to use."""
    admin_ids = context.bot_data.get("admin_ids", set())
    if not _is_admin(update.effective_user.id, admin_ids):
        update.message.reply_text("You are not authorized to use this command.")
        return
    
    if len(context.args) < 2:
        update.message.reply_text("Usage: /setmessage <message_type> <message_text>")
        return
    
    # Get the message collection
    msg_coll = context.bot_data.get("msg_coll")
    if not msg_coll:
        update.message.reply_text("Message collection not initialized.")
        return
    
    message_type = context.args[0]
    message_text = " ".join(context.args[1:])
    
    # Save the message
    if save_custom_message(msg_coll, message_type, message_text):
        update.message.reply_text(f"Custom message of type '{message_type}' saved successfully.")
    else:
        update.message.reply_text("Failed to save custom message.")


def cmd_list_messages(update: Update, context: CallbackContext) -> None:
    """List all custom messages."""
    admin_ids = context.bot_data.get("admin_ids", set())
    if not _is_admin(update.effective_user.id, admin_ids):
        update.message.reply_text("You are not authorized to use this command.")
        return
    
    # Get the message collection
    msg_coll = context.bot_data.get("msg_coll")
    if not msg_coll:
        update.message.reply_text("Message collection not initialized.")
        return
    
    # Get all messages
    messages = list_custom_messages(msg_coll)
    
    if not messages:
        update.message.reply_text("No custom messages found.")
        return
    
    # Format the messages
    message_text = "Custom messages:\n\n"
    for msg in messages:
        message_text += f"Type: {msg['type']}\nMessage: {msg['message']}\n\n"
    
    update.message.reply_text(message_text)


def cmd_delete_message(update: Update, context: CallbackContext) -> None:
    """Delete a custom message by type."""
    admin_ids = context.bot_data.get("admin_ids", set())
    if not _is_admin(update.effective_user.id, admin_ids):
        update.message.reply_text("You are not authorized to use this command.")
        return
    
    if not context.args:
        update.message.reply_text("Usage: /delmessage <message_type>")
        return
    
    # Get the message collection
    msg_coll = context.bot_data.get("msg_coll")
    if not msg_coll:
        update.message.reply_text("Message collection not initialized.")
        return
    
    message_type = context.args[0]
    
    # Delete the message
    if delete_custom_message(msg_coll, message_type):
        update.message.reply_text(f"Custom message of type '{message_type}' deleted successfully.")
    else:
        update.message.reply_text(f"Failed to delete message of type '{message_type}'. It may not exist.")


def cmd_check_bot(update: Update, context: CallbackContext) -> None:
    """Check if a bot is working correctly and delete it if requested."""
    admin_ids = context.bot_data.get("admin_ids", set())
    if not _is_admin(update.effective_user.id, admin_ids):
        update.message.reply_text("You are not authorized to use this command.")
        return
    
    if not context.args:
        update.message.reply_text("Usage: /checkbot <token> [delete]")
        return
    
    token = context.args[0]
    delete_if_invalid = len(context.args) > 1 and context.args[1].lower() == "delete"
    
    # Check if the bot is valid
    is_valid, error_message = check_bot_validity(token)
    
    if is_valid:
        update.message.reply_text(f"Bot is working correctly! ✅")
        return
    
    # Bot is not valid
    update.message.reply_text(f"Bot is not working: {error_message} ❌")
    
    # Delete the bot if requested
    if delete_if_invalid:
        coll = context.bot_data["coll"]
        if delete_bot_token(coll, token):
            # Also remove from running workers if present
            with _running_lock:
                if token in _running_workers:
                    try:
                        _running_workers[token].stop()
                        del _running_workers[token]
                    except Exception as e:
                        logger.error(f"Error stopping worker bot: {e}")
            
            update.message.reply_text("Bot has been deleted from the database.")
        else:
            update.message.reply_text("Failed to delete bot from database.")


def cmd_check_all_bots(update: Update, context: CallbackContext) -> None:
    """Check all bots and report their status."""
    admin_ids = context.bot_data.get("admin_ids", set())
    if not _is_admin(update.effective_user.id, admin_ids):
        update.message.reply_text("You are not authorized to use this command.")
        return
    
    # Get all tokens
    coll = context.bot_data["coll"]
    tokens = fetch_tokens(coll)
    
    if not tokens:
        update.message.reply_text("No tokens stored.")
        return
    
    update.message.reply_text(f"Checking {len(tokens)} bots. This may take some time...")
    
    valid_bots = 0
    invalid_bots = 0
    invalid_tokens = []
    
    # Check each bot
    for token in tokens:
        is_valid, error_message = check_bot_validity(token)
        if is_valid:
            valid_bots += 1
        else:
            invalid_bots += 1
            invalid_tokens.append((token, error_message))
    
    # Report results
    result_message = f"Bot check completed:\n✅ Working bots: {valid_bots}\n❌ Non-working bots: {invalid_bots}\n\n"
    
    if invalid_tokens:
        result_message += "Non-working bots (first 5 shown):\n"
        for i, (token, error) in enumerate(invalid_tokens[:5]):
            masked_token = token[:5] + "…" + token[-5:]
            result_message += f"{i+1}. {masked_token}: {error}\n"
        
        result_message += "\nUse /checkbot <token> delete to remove specific non-working bots."
    
    update.message.reply_text(result_message)


def get_running_workers() -> Dict[str, Updater]:
    """Return the dictionary of running worker bots."""
    return _running_workers