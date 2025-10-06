"""GitHub scanning utilities for finding bot tokens."""
from __future__ import annotations

import asyncio
import logging
import re
from typing import List

import httpx
from telegram import Update
from telegram.ext import CallbackContext

from utils.db import store_token
# Removed circular import
from worker.bot import create_worker_bot

# Constants
GITHUB_API_URL = "https://api.github.com/repos/{owner}/{repo}/forks"
_pattern_bot_token = re.compile(r"BOT_TOKEN\s*=\s*environ\.get\('BOT_TOKEN',\s*[\"']([^\"']+)[\"']\)")


def _convert_to_raw(url: str) -> str:
    """Convert GitHub URL to raw content URL."""
    return url.replace("github.com", "raw.githubusercontent.com").replace("/blob/", "/")


async def _is_valid_bot(bot_token: str) -> bool:
    """Check if a bot token is valid by calling the Telegram API."""
    url = f"https://api.telegram.org/bot{bot_token}/getMe"
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(url, timeout=5)
            data = resp.json()
            return data.get("ok", False)
    except Exception:
        return False


async def _fetch_forks(client: httpx.AsyncClient, owner: str, repo: str, page: int):
    """Fetch a page of forks for a GitHub repository."""
    url = f"{GITHUB_API_URL.format(owner=owner, repo=repo)}?page={page}&per_page=100"
    try:
        resp = await client.get(url, headers={"Accept": "application/vnd.github.v3+json"}, timeout=10)
        if resp.status_code != 200:
            return []
        return resp.json()
    except Exception:
        return []


async def _scan_fork(client: httpx.AsyncClient, fork_url: str) -> List[str]:
    """Scan a fork for bot tokens."""
    tokens = []
    try:
        resp = await client.get(fork_url, timeout=10)
        if resp.status_code != 200:
            return []
        
        for match in _pattern_bot_token.finditer(resp.text):
            token = match.group(1)
            if await _is_valid_bot(token):
                tokens.append(token)
    except Exception:
        pass
    return tokens


async def _scan_github_async(owner: str, repo: str, start_page: int, end_page: int) -> List[str]:
    """Scan GitHub forks for valid bot tokens."""
    valid_tokens = []
    
    async with httpx.AsyncClient() as client:
        # Fetch all forks
        all_forks = []
        for page in range(start_page, end_page + 1):
            forks = await _fetch_forks(client, owner, repo, page)
            if not forks:
                break
            all_forks.extend(forks)
        
        # Extract default branch and raw content URLs
        raw_urls = []
        for fork in all_forks:
            try:
                default_branch = fork.get("default_branch", "main")
                raw_url = _convert_to_raw(f"{fork['html_url']}/blob/{default_branch}/bot.py")
                raw_urls.append(raw_url)
            except (KeyError, TypeError):
                continue
        
        # Scan each fork for tokens
        tasks = [_scan_fork(client, url) for url in raw_urls]
        results = await asyncio.gather(*tasks)
        
        for tokens in results:
            valid_tokens.extend(tokens)
    
    return valid_tokens


def scan_github_for_tokens(update: Update, context: CallbackContext, owner: str, repo: str, start_page: int, end_page: int) -> None:
    """Scan GitHub repositories for bot tokens and add valid ones."""
    try:
        # Run the async scanning function
        tokens = asyncio.run(_scan_github_async(owner, repo, start_page, end_page))
        
        if not tokens:
            context.bot.send_message(
                chat_id=update.effective_chat.id,
                text=f"No valid bot tokens found in {owner}/{repo} forks."
            )
            return
        
        # Store and start bots for valid tokens
        coll = context.bot_data["coll"]
        # Import here to avoid circular import
        from handlers.master_commands import get_running_workers
        running_workers = get_running_workers()
        
        added = []
        for token in tokens:
            try:
                # Store token in DB
                store_token(coll, token)
                
                # Start worker bot if not already running
                if token not in running_workers:
                    worker_updater = create_worker_bot(token)
                    running_workers[token] = worker_updater
                    added.append(token)
            except Exception as e:
                logging.exception(f"Error processing token: {e}")
        
        context.bot.send_message(
            chat_id=update.effective_chat.id,
            text=f"Found {len(tokens)} valid tokens, started {len(added)} new worker bots."
        )
    
    except Exception as e:
        context.bot.send_message(
            chat_id=update.effective_chat.id,
            text=f"Error scanning GitHub: {e}"
        )