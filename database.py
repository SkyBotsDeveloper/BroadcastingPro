"""
MongoDB database handler for chat storage and management.
Handles all database operations with automatic cleanup and deduplication.
"""

import asyncio
from typing import Optional, List, Dict, Any
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase, AsyncIOMotorCollection
from pymongo.errors import DuplicateKeyError, ServerSelectionTimeoutError, ConnectionFailure, OperationFailure
from config import Config


class Database:
    """Async MongoDB handler for chat management."""
    
    _instance: Optional['Database'] = None
    _lock = asyncio.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self.client: Optional[AsyncIOMotorClient] = None
        self.db: Optional[AsyncIOMotorDatabase] = None
        self.chats: Optional[AsyncIOMotorCollection] = None
        self._connected: bool = False
        self._initialized = True
    
    async def connect(self) -> bool:
        """
        Establish connection to MongoDB.
        Returns True if successful, False otherwise.
        """
        async with self._lock:
            if self._connected and self.client:
                try:
                    await self.client.admin.command('ping')
                    return True
                except Exception:
                    self._connected = False
            
            try:
                self.client = AsyncIOMotorClient(
                    Config.MONGO_URL,
                    serverSelectionTimeoutMS=15000,
                    connectTimeoutMS=15000,
                    socketTimeoutMS=30000,
                    maxPoolSize=100,
                    minPoolSize=5,
                    maxIdleTimeMS=45000,
                    retryWrites=True,
                    retryReads=True,
                    w='majority'
                )
                
                # Test connection
                await self.client.admin.command('ping')
                
                self.db = self.client["broadcast_bot"]
                self.chats = self.db["chats"]
                
                # Create indexes
                await self.chats.create_index("chat_id", unique=True, background=True)
                await self.chats.create_index("active", background=True)
                await self.chats.create_index([("active", 1), ("chat_type", 1)], background=True)
                
                self._connected = True
                print("[Database] Connected to MongoDB successfully!")
                return True
                
            except ServerSelectionTimeoutError as e:
                print(f"[Database] Connection timeout: {e}")
                return False
            except ConnectionFailure as e:
                print(f"[Database] Connection failed: {e}")
                return False
            except OperationFailure as e:
                print(f"[Database] Authentication failed: {e}")
                return False
            except Exception as e:
                print(f"[Database] Unexpected error: {type(e).__name__}: {e}")
                return False
    
    async def disconnect(self) -> None:
        """Close MongoDB connection."""
        if self.client:
            self.client.close()
            self._connected = False
            self.client = None
            self.db = None
            self.chats = None
            print("[Database] Disconnected from MongoDB")
    
    @property
    def is_connected(self) -> bool:
        """Check if database is connected."""
        return self._connected and self.client is not None
    
    async def ensure_connected(self) -> bool:
        """Ensure database is connected, reconnect if needed."""
        if not self.is_connected:
            return await self.connect()
        return True
    
    async def add_chat(self, chat_id: int, chat_type: str, title: str = "") -> bool:
        """
        Add a new chat to the database.
        Returns True if added, False if already exists or error.
        """
        if not await self.ensure_connected():
            return False
        
        safe_title = (title or "Unknown")[:100]
            
        try:
            await self.chats.update_one(
                {"chat_id": chat_id},
                {
                    "$set": {
                        "chat_id": chat_id,
                        "chat_type": chat_type,
                        "title": safe_title,
                        "active": True
                    }
                },
                upsert=True
            )
            print(f"[Database] Added/Updated chat: {safe_title} ({chat_id}) - {chat_type}")
            return True
            
        except DuplicateKeyError:
            # Race condition, chat was added by another operation
            return True
            
        except Exception as e:
            print(f"[Database] Error adding chat {chat_id}: {type(e).__name__}: {e}")
            return False
    
    async def remove_chat(self, chat_id: int) -> bool:
        """
        Remove a chat from the database (mark as inactive).
        Returns True if successful.
        """
        if not await self.ensure_connected():
            return False
            
        try:
            result = await self.chats.update_one(
                {"chat_id": chat_id},
                {"$set": {"active": False}}
            )
            if result.modified_count > 0:
                print(f"[Database] Deactivated chat: {chat_id}")
            return True
            
        except Exception as e:
            print(f"[Database] Error removing chat {chat_id}: {type(e).__name__}: {e}")
            return False
    
    async def delete_chat(self, chat_id: int) -> bool:
        """
        Permanently delete a chat from the database.
        Returns True if successful.
        """
        if not await self.ensure_connected():
            return False
            
        try:
            await self.chats.delete_one({"chat_id": chat_id})
            return True
        except Exception as e:
            print(f"[Database] Error deleting chat {chat_id}: {type(e).__name__}: {e}")
            return False
    
    async def get_all_chats(self) -> List[int]:
        """
        Get all active chats from the database.
        Returns list of chat_ids.
        """
        if not await self.ensure_connected():
            return []
            
        try:
            cursor = self.chats.find(
                {"active": True}, 
                {"chat_id": 1, "_id": 0}
            ).batch_size(500)
            
            chat_ids = []
            async for chat in cursor:
                chat_ids.append(chat["chat_id"])
            
            return chat_ids
            
        except Exception as e:
            print(f"[Database] Error fetching chats: {type(e).__name__}: {e}")
            return []
    
    async def get_chat_count(self) -> int:
        """Get total count of active chats."""
        if not await self.ensure_connected():
            return 0
            
        try:
            return await self.chats.count_documents({"active": True})
        except Exception as e:
            print(f"[Database] Error counting chats: {type(e).__name__}: {e}")
            return 0
    
    async def get_stats(self) -> Dict[str, int]:
        """Get detailed statistics about stored chats."""
        default_stats = {"total": 0, "active": 0, "inactive": 0, "groups": 0, "channels": 0}
        
        if not await self.ensure_connected():
            return default_stats
            
        try:
            pipeline = [
                {
                    "$facet": {
                        "total": [{"$count": "count"}],
                        "active": [{"$match": {"active": True}}, {"$count": "count"}],
                        "groups": [
                            {"$match": {"active": True, "chat_type": {"$in": ["group", "supergroup"]}}},
                            {"$count": "count"}
                        ],
                        "channels": [
                            {"$match": {"active": True, "chat_type": "channel"}},
                            {"$count": "count"}
                        ]
                    }
                }
            ]
            
            result = await self.chats.aggregate(pipeline).to_list(1)
            
            if result:
                data = result[0]
                total = data["total"][0]["count"] if data.get("total") else 0
                active = data["active"][0]["count"] if data.get("active") else 0
                groups = data["groups"][0]["count"] if data.get("groups") else 0
                channels = data["channels"][0]["count"] if data.get("channels") else 0
                
                return {
                    "total": total,
                    "active": active,
                    "inactive": max(0, total - active),
                    "groups": groups,
                    "channels": channels
                }
            
            return default_stats
            
        except Exception as e:
            print(f"[Database] Error getting stats: {type(e).__name__}: {e}")
            return default_stats
    
    async def cleanup_inactive(self, days: int = 30) -> int:
        """
        Remove chats that have been inactive for specified days.
        Returns number of deleted chats.
        """
        if not await self.ensure_connected():
            return 0
        
        try:
            result = await self.chats.delete_many({"active": False})
            return result.deleted_count
        except Exception as e:
            print(f"[Database] Error during cleanup: {type(e).__name__}: {e}")
            return 0


# Global database instance
db = Database()
