"""MongoDB database utilities for the Telegram bot manager."""
from __future__ import annotations

import logging
from typing import List, Dict, Any, Optional

from pymongo import MongoClient, errors as mongo_errors

from config import DB_NAME, COLL_NAME


def get_mongo_collection(uri: str):
    """Connect to MongoDB and return the bot tokens collection."""
    client = MongoClient(uri)
    db = client[DB_NAME]
    return db[COLL_NAME]


def get_messages_collection(uri: str):
    """Connect to MongoDB and return the custom messages collection."""
    client = MongoClient(uri)
    db = client[DB_NAME]
    return db["custom_messages"]


def fetch_tokens(coll) -> List[str]:
    """Return all bot tokens stored in MongoDB."""
    return [doc["token"] for doc in coll.find({}, {"_id": 0, "token": 1})]


def store_token(coll, token: str) -> None:
    """Insert a token if it does not yet exist."""
    try:
        coll.update_one({"token": token}, {"$setOnInsert": {"token": token}}, upsert=True)
    except mongo_errors.PyMongoError as exc:
        logging.exception("Failed to store token: %s", exc)
        raise


def save_custom_message(coll, message_text: str, message_type: str = "default") -> bool:
    """
    Save a custom message to the database.
    
    Args:
        coll: MongoDB collection
        message_text: The message text to save
        message_type: Type of message (default, greeting, etc.)
        
    Returns:
        True if successful, False otherwise
    """
    try:
        coll.update_one(
            {"type": message_type},
            {"$set": {"text": message_text}},
            upsert=True
        )
        return True
    except mongo_errors.PyMongoError as exc:
        logging.exception("Failed to save custom message: %s", exc)
        return False


def get_custom_message(coll, message_type: str = "default") -> Optional[str]:
    """
    Get a custom message from the database.
    
    Args:
        coll: MongoDB collection
        message_type: Type of message to retrieve
        
    Returns:
        The message text or None if not found
    """
    try:
        doc = coll.find_one({"type": message_type})
        return doc["text"] if doc else None
    except mongo_errors.PyMongoError as exc:
        logging.exception("Failed to retrieve custom message: %s", exc)
        return None


def list_custom_messages(coll) -> List[Dict[str, Any]]:
    """
    List all custom messages in the database.
    
    Args:
        coll: MongoDB collection
        
    Returns:
        List of message documents
    """
    try:
        return list(coll.find({}, {"_id": 0}))
    except mongo_errors.PyMongoError as exc:
        logging.exception("Failed to list custom messages: %s", exc)
        return []


def delete_custom_message(coll, message_type: str) -> bool:
    """
    Delete a custom message from the database.
    
    Args:
        coll: MongoDB collection
        message_type: Type of message to delete
        
    Returns:
        True if successful, False otherwise
    """
    try:
        result = coll.delete_one({"type": message_type})
        return result.deleted_count > 0
    except mongo_errors.PyMongoError as exc:
        logging.exception("Failed to delete custom message: %s", exc)
        return False