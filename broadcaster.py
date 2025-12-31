"""
High-performance broadcasting engine.
Handles ultra-fast parallel message broadcasting with rate-limit safe batching.
"""

import asyncio
import time
from typing import Callable, Optional, Dict, Any
from pyrogram import Client
from pyrogram.types import Message
from pyrogram.errors import (
    FloodWait,
    ChatWriteForbidden,
    ChannelPrivate,
    ChatAdminRequired,
    UserBannedInChannel,
    PeerIdInvalid,
    ChatIdInvalid,
    BotKicked,
    InputUserDeactivated,
    UserIsBlocked,
    ChannelInvalid,
    ChatForbidden,
    SlowmodeWait,
    MessageIdInvalid,
    MessageNotModified,
    BadRequest,
    Forbidden,
    RPCError
)
from database import db
from config import Config


REMOVE_CHAT_ERRORS = (
    ChatWriteForbidden,
    ChannelPrivate,
    ChatAdminRequired,
    UserBannedInChannel,
    PeerIdInvalid,
    ChatIdInvalid,
    BotKicked,
    InputUserDeactivated,
    UserIsBlocked,
    ChannelInvalid,
    ChatForbidden
)


class BroadcastStats:
    """Thread-safe broadcast statistics tracker."""
    
    def __init__(self):
        self._lock = asyncio.Lock()
        self.success = 0
        self.failed = 0
        self.removed_chats: list = []
    
    async def add_success(self):
        async with self._lock:
            self.success += 1
    
    async def add_failure(self, chat_id: int = None, remove: bool = False):
        async with self._lock:
            self.failed += 1
            if remove and chat_id:
                self.removed_chats.append(chat_id)
    
    def reset(self):
        self.success = 0
        self.failed = 0
        self.removed_chats = []


class Broadcaster:
    """Ultra-fast parallel broadcasting engine."""
    
    def __init__(self, client: Client):
        self.client = client
        self.stats = BroadcastStats()
        self._is_broadcasting = False
        self._broadcast_lock = asyncio.Lock()
    
    @property
    def is_broadcasting(self) -> bool:
        return self._is_broadcasting
    
    async def _send_to_chat(
        self,
        chat_id: int,
        message: Message,
        semaphore: asyncio.Semaphore
    ) -> bool:
        """
        Send message to a single chat with comprehensive error handling.
        Returns True if successful, False otherwise.
        """
        async with semaphore:
            try:
                await message.copy(chat_id=chat_id)
                await self.stats.add_success()
                return True
                
            except FloodWait as e:
                # Handle Telegram rate limiting
                wait_time = min(e.value, 60)
                print(f"[Broadcaster] FloodWait: Waiting {wait_time}s for {chat_id}")
                await asyncio.sleep(wait_time)
                
                # Retry once after waiting
                try:
                    await message.copy(chat_id=chat_id)
                    await self.stats.add_success()
                    return True
                except Exception as retry_error:
                    print(f"[Broadcaster] Retry failed for {chat_id}: {type(retry_error).__name__}")
                    await self.stats.add_failure(chat_id)
                    return False
            
            except SlowmodeWait as e:
                wait_time = min(e.value, 30)
                print(f"[Broadcaster] SlowmodeWait: Waiting {wait_time}s for {chat_id}")
                await asyncio.sleep(wait_time)
                
                try:
                    await message.copy(chat_id=chat_id)
                    await self.stats.add_success()
                    return True
                except Exception:
                    await self.stats.add_failure(chat_id)
                    return False
                    
            except REMOVE_CHAT_ERRORS as e:
                # Bot was removed or lacks permissions - remove chat from database
                print(f"[Broadcaster] Removing chat {chat_id}: {type(e).__name__}")
                await db.remove_chat(chat_id)
                await self.stats.add_failure(chat_id, remove=True)
                return False
            
            except (MessageIdInvalid, MessageNotModified):
                # Message-specific errors, don't remove chat
                await self.stats.add_failure(chat_id)
                return False
            
            except (BadRequest, Forbidden) as e:
                # Generic bad request - likely permission issue
                print(f"[Broadcaster] BadRequest/Forbidden for {chat_id}: {e}")
                await db.remove_chat(chat_id)
                await self.stats.add_failure(chat_id, remove=True)
                return False
                
            except RPCError as e:
                # Other Telegram RPC errors
                print(f"[Broadcaster] RPCError for {chat_id}: {type(e).__name__}: {e}")
                await self.stats.add_failure(chat_id)
                return False
                
            except Exception as e:
                # Unexpected errors
                print(f"[Broadcaster] Unexpected error for {chat_id}: {type(e).__name__}: {e}")
                await self.stats.add_failure(chat_id)
                return False
    
    async def broadcast(
        self,
        message: Message,
        progress_callback: Optional[Callable] = None
    ) -> Dict[str, Any]:
        """
        Broadcast a message to all stored chats with maximum speed.
        
        Args:
            message: The Pyrogram message object to broadcast
            progress_callback: Optional async callback for progress updates
            
        Returns:
            Dictionary with broadcast statistics
        """
        async with self._broadcast_lock:
            if self._is_broadcasting:
                return {
                    "success": 0,
                    "failed": 0,
                    "total": 0,
                    "time": 0,
                    "removed": 0,
                    "error": "Another broadcast is already in progress"
                }
            
            self._is_broadcasting = True
        
        try:
            start_time = time.time()
            self.stats.reset()
            
            # Get all active chats
            chat_ids = await db.get_all_chats()
            total_chats = len(chat_ids)
            
            if total_chats == 0:
                return {
                    "success": 0,
                    "failed": 0,
                    "total": 0,
                    "time": 0,
                    "removed": 0
                }
            
            batch_size = min(Config.BATCH_SIZE, max(10, total_chats // 10))
            semaphore = asyncio.Semaphore(batch_size)
            
            # Create all broadcast tasks
            tasks = [
                self._send_to_chat(chat_id, message, semaphore)
                for chat_id in chat_ids
            ]
            
            # Execute all tasks in parallel
            await asyncio.gather(*tasks, return_exceptions=True)
            
            elapsed_time = time.time() - start_time
            
            return {
                "success": self.stats.success,
                "failed": self.stats.failed,
                "total": total_chats,
                "time": round(elapsed_time, 2),
                "removed": len(self.stats.removed_chats)
            }
        
        finally:
            self._is_broadcasting = False
    
    async def broadcast_batched(
        self,
        message: Message,
        progress_callback: Optional[Callable] = None
    ) -> Dict[str, Any]:
        """
        Alternative batched broadcasting for very large chat lists.
        Processes chats in batches with small delays to avoid rate limits.
        """
        async with self._broadcast_lock:
            if self._is_broadcasting:
                return {
                    "success": 0,
                    "failed": 0,
                    "total": 0,
                    "time": 0,
                    "removed": 0,
                    "error": "Another broadcast is already in progress"
                }
            
            self._is_broadcasting = True
        
        try:
            start_time = time.time()
            self.stats.reset()
            
            chat_ids = await db.get_all_chats()
            total_chats = len(chat_ids)
            
            if total_chats == 0:
                return {
                    "success": 0,
                    "failed": 0,
                    "total": 0,
                    "time": 0,
                    "removed": 0
                }
            
            batch_size = Config.BATCH_SIZE
            
            for i in range(0, total_chats, batch_size):
                batch = chat_ids[i:i + batch_size]
                semaphore = asyncio.Semaphore(batch_size)
                
                tasks = [
                    self._send_to_chat(chat_id, message, semaphore)
                    for chat_id in batch
                ]
                
                await asyncio.gather(*tasks, return_exceptions=True)
                
                # Progress callback
                if progress_callback:
                    try:
                        progress = self.stats.success + self.stats.failed
                        await progress_callback(progress, total_chats)
                    except Exception as e:
                        print(f"[Broadcaster] Progress callback error: {e}")
                
                # Small delay between batches
                if i + batch_size < total_chats:
                    await asyncio.sleep(Config.BROADCAST_DELAY)
            
            elapsed_time = time.time() - start_time
            
            return {
                "success": self.stats.success,
                "failed": self.stats.failed,
                "total": total_chats,
                "time": round(elapsed_time, 2),
                "removed": len(self.stats.removed_chats)
            }
        
        finally:
            self._is_broadcasting = False
