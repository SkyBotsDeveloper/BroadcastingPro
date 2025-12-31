"""
Main Telegram Broadcasting Bot
Ultra-fast, owner-only broadcasting bot with MongoDB integration.

Repository: https://github.com/SkyBotsDeveloper/BroadcastingPro
"""

import asyncio
import sys
from pyrogram import Client, filters
from pyrogram.types import Message, ChatMemberUpdated
from pyrogram.enums import ChatType, ChatMemberStatus
from pyrogram.handlers import MessageHandler, ChatMemberUpdatedHandler
from pyrogram.errors import RPCError
from config import Config
from database import db
from broadcaster import Broadcaster


is_valid, errors = Config.validate()
if not is_valid:
    print("\n[STARTUP ERROR] Invalid configuration. Please check your environment variables.")
    Config.print_config()
    sys.exit(1)

# Initialize Pyrogram client with optimized settings
app = Client(
    name="BroadcastBot",
    api_id=Config.API_ID,
    api_hash=Config.API_HASH,
    bot_token=Config.BOT_TOKEN,
    workers=50,
    sleep_threshold=60
)

# Global broadcaster instance
broadcaster: Broadcaster = None

bot_user_id: int = None


# ==================== FILTERS ====================

def owner_only_filter(_, __, message: Message) -> bool:
    """Filter to allow only the owner to use the bot."""
    if not message.from_user:
        return False
    return message.from_user.id == Config.OWNER_ID

owner_filter = filters.create(owner_only_filter)


# ==================== COMMAND HANDLERS ====================

async def start_command(client: Client, message: Message):
    """
    Handle /start command - Only for owner.
    Sends welcome message with bot status.
    """
    try:
        stats = await db.get_stats()
        
        welcome_text = f"""
**Broadcasting Pro Bot - Active**

**Current Statistics:**
- Active Chats: `{stats['active']}`
- Groups: `{stats['groups']}`
- Channels: `{stats['channels']}`
- Inactive: `{stats['inactive']}`

**Bot is ready for broadcasting!**

Simply send me any message (text, photo, video, document, etc.) and it will be instantly broadcast to all groups and channels where I'm an admin.

**Commands:**
- `/start` - Show this message
- `/stats` - Show detailed statistics
- `/cleanup` - Remove inactive chats from database

**Features:**
- Ultra-fast parallel broadcasting
- Automatic chat tracking
- Preserves message formatting
- Auto-removes invalid chats
"""
        
        await message.reply_text(welcome_text, disable_web_page_preview=True)
    except Exception as e:
        await message.reply_text(f"Error: {e}")


async def stats_command(client: Client, message: Message):
    """Handle /stats command - Show detailed statistics."""
    try:
        stats = await db.get_stats()
        
        stats_text = f"""
**Broadcast Bot Statistics**

**Chat Distribution:**
- Total Stored: `{stats['total']}`
- Active: `{stats['active']}`
- Inactive: `{stats['inactive']}`

**Chat Types (Active):**
- Groups: `{stats['groups']}`
- Channels: `{stats['channels']}`

**Configuration:**
- Batch Size: `{Config.BATCH_SIZE}`
- Broadcast Delay: `{Config.BROADCAST_DELAY}s`
"""
        
        await message.reply_text(stats_text)
    except Exception as e:
        await message.reply_text(f"Error fetching stats: {e}")


async def cleanup_command(client: Client, message: Message):
    """Handle /cleanup command - Remove inactive chats."""
    try:
        status = await message.reply_text("Cleaning up inactive chats...")
        
        count = await db.cleanup_inactive()
        
        await status.edit_text(f"Cleanup complete!\n\nRemoved `{count}` inactive chats from database.")
    except Exception as e:
        await message.reply_text(f"Error during cleanup: {e}")


# ==================== BROADCAST HANDLER ====================

async def broadcast_message(client: Client, message: Message):
    """
    Handle any message from owner - Broadcast it to all chats.
    Supports: text, photos, videos, documents, animations, voice, stickers, etc.
    """
    global broadcaster
    
    if broadcaster is None:
        await message.reply_text("Bot is still initializing. Please wait a moment...")
        return
    
    if broadcaster.is_broadcasting:
        await message.reply_text("A broadcast is already in progress. Please wait for it to complete.")
        return
    
    # Send initial status
    status_msg = await message.reply_text("**Broadcasting started...**\n\nPlease wait while your message is being sent to all chats.")
    
    try:
        # Perform broadcast
        results = await broadcaster.broadcast(message)
        
        # Check for errors
        if "error" in results:
            await status_msg.edit_text(f"**Broadcast Error**\n\n{results['error']}")
            return
        
        # Calculate speed
        speed = results['total'] / results['time'] if results['time'] > 0 else 0
        
        # Update status with results
        result_text = f"""
**Broadcast Completed!**

**Results:**
- Successful: `{results['success']}`
- Failed: `{results['failed']}`
- Total: `{results['total']}`

**Performance:**
- Time: `{results['time']}s`
- Speed: `{speed:.1f} chats/sec`

**Cleanup:**
- Removed: `{results['removed']}` invalid chats
"""
        
        await status_msg.edit_text(result_text)
        
    except Exception as e:
        try:
            await status_msg.edit_text(f"**Broadcast Error**\n\n`{type(e).__name__}: {e}`")
        except Exception:
            await message.reply_text(f"**Broadcast Error**\n\n`{type(e).__name__}: {e}`")


async def ignore_non_owner(client: Client, message: Message):
    """
    Ignore all messages from non-owner users.
    Does not respond or acknowledge in any way.
    """
    pass


# ==================== CHAT TRACKING ====================

async def track_chat_member_update(client: Client, update: ChatMemberUpdated):
    """
    Track when bot is added to or removed from groups/channels.
    Automatically updates the database.
    """
    global bot_user_id
    
    try:
        new_member = update.new_chat_member
        
        if not new_member or not new_member.user:
            return
        
        if bot_user_id is None:
            me = await client.get_me()
            bot_user_id = me.id
        
        # Only process updates about our bot
        if new_member.user.id != bot_user_id:
            return
        
        chat = update.chat
        
        # Determine chat type
        if chat.type == ChatType.CHANNEL:
            chat_type = "channel"
        elif chat.type in [ChatType.GROUP, ChatType.SUPERGROUP]:
            chat_type = "group"
        else:
            return
        
        # Check new status
        status = new_member.status
        
        # Bot was added as admin/member
        if status in [ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER, ChatMemberStatus.MEMBER]:
            # For channels, only add if admin (can post)
            if chat.type == ChatType.CHANNEL:
                if status in [ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER]:
                    await db.add_chat(
                        chat_id=chat.id,
                        chat_type=chat_type,
                        title=chat.title or ""
                    )
            else:
                # For groups, any member status works
                await db.add_chat(
                    chat_id=chat.id,
                    chat_type=chat_type,
                    title=chat.title or ""
                )
        
        # Bot was removed, banned, or restricted
        elif status in [ChatMemberStatus.LEFT, ChatMemberStatus.BANNED, ChatMemberStatus.RESTRICTED]:
            await db.remove_chat(chat.id)
            
    except Exception as e:
        print(f"[ChatTracker] Error: {type(e).__name__}: {e}")


async def track_group_messages(client: Client, message: Message):
    """
    Track groups and channels where bot receives messages.
    This helps discover chats where bot is already admin.
    """
    global bot_user_id
    
    try:
        chat = message.chat
        
        if not chat:
            return
        
        # Determine chat type
        if chat.type == ChatType.CHANNEL:
            chat_type = "channel"
        elif chat.type in [ChatType.GROUP, ChatType.SUPERGROUP]:
            chat_type = "group"
        else:
            return
        
        if bot_user_id is None:
            me = await client.get_me()
            bot_user_id = me.id
        
        # Check if bot can post in this chat
        try:
            member = await client.get_chat_member(chat.id, bot_user_id)
            
            if chat.type == ChatType.CHANNEL:
                # For channels, must be admin to post
                if member.status in [ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER]:
                    await db.add_chat(
                        chat_id=chat.id,
                        chat_type=chat_type,
                        title=chat.title or ""
                    )
            else:
                # For groups, member is enough
                if member.status not in [ChatMemberStatus.LEFT, ChatMemberStatus.BANNED, ChatMemberStatus.RESTRICTED]:
                    await db.add_chat(
                        chat_id=chat.id,
                        chat_type=chat_type,
                        title=chat.title or ""
                    )
                    
        except RPCError:
            # Can't check membership, skip
            pass
            
    except Exception:
        pass


# ==================== STARTUP ====================

async def main():
    """Main startup function."""
    global broadcaster, bot_user_id
    
    print("""
================================================
     Broadcasting Pro Bot Starting...      
================================================
    """)
    
    Config.print_config()
    print("")
    
    # Connect to MongoDB
    print("[Startup] Connecting to MongoDB...")
    if not await db.connect():
        print("[Startup] FATAL: Failed to connect to MongoDB. Exiting...")
        sys.exit(1)
    
    # Register handlers
    
    # Owner commands
    app.add_handler(MessageHandler(
        start_command,
        filters.command("start") & filters.private & owner_filter
    ))
    
    app.add_handler(MessageHandler(
        stats_command,
        filters.command("stats") & filters.private & owner_filter
    ))
    
    app.add_handler(MessageHandler(
        cleanup_command,
        filters.command("cleanup") & filters.private & owner_filter
    ))
    
    # Owner broadcast handler (any message except commands)
    app.add_handler(MessageHandler(
        broadcast_message,
        filters.private & owner_filter & ~filters.command(["start", "stats", "cleanup"])
    ))
    
    # Ignore non-owner private messages
    app.add_handler(MessageHandler(
        ignore_non_owner,
        filters.private & ~owner_filter
    ))
    
    # Chat member tracking (for detecting when bot is added/removed)
    app.add_handler(ChatMemberUpdatedHandler(track_chat_member_update))
    
    # Group/channel message tracking (lowest priority)
    app.add_handler(MessageHandler(
        track_group_messages,
        filters.group | filters.channel
    ), group=99)
    
    print(f"[Startup] Bot configured for Owner ID: {Config.OWNER_ID}")
    
    try:
        print("[Startup] Starting Pyrogram client...")
        await app.start()
        
        # Cache bot info
        me = await app.get_me()
        bot_user_id = me.id
        print(f"[Startup] Bot started: @{me.username} (ID: {me.id})")
        
        # Initialize broadcaster after app starts
        broadcaster = Broadcaster(app)
        
        print("[Startup] Bot is now running and ready!")
        print("[Startup] Press Ctrl+C to stop\n")
        
        # Keep the bot running
        await asyncio.Event().wait()
        
    except KeyboardInterrupt:
        print("\n[Shutdown] Received keyboard interrupt...")
    except Exception as e:
        print(f"[Error] {type(e).__name__}: {e}")
    finally:
        print("[Shutdown] Shutting down...")
        await db.disconnect()
        try:
            await app.stop()
        except Exception:
            pass
        print("[Shutdown] Bot stopped.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nBot stopped by user.")
    except Exception as e:
        print(f"Fatal error: {type(e).__name__}: {e}")
        sys.exit(1)
