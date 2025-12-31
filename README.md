# Broadcasting Pro Bot

The fastest and most advanced owner-only Telegram broadcasting bot.

## Features

- **Ultra-Fast Broadcasting** - 2-3 seconds for hundreds of chats
- **Owner-Only Access** - Complete security, only you can use it
- **Auto Chat Tracking** - Automatically detects groups and channels
- **MongoDB Storage** - Reliable, persistent chat database
- **Auto Cleanup** - Removes invalid chats automatically
- **Format Preservation** - Keeps all message formatting intact
- **Cloud Ready** - Deploy on Render, Koyeb, Railway, or any VPS

## Requirements

- Python 3.11+
- MongoDB Atlas account (free tier works)
- Telegram Bot Token from [@BotFather](https://t.me/BotFather)
- API credentials from [my.telegram.org](https://my.telegram.org)

## Environment Variables

| Variable | Description | Required |
|----------|-------------|----------|
| `BOT_TOKEN` | Bot token from @BotFather | Yes |
| `OWNER_ID` | Your Telegram user ID | Yes |
| `API_ID` | Telegram API ID | Yes |
| `API_HASH` | Telegram API Hash | Yes |
| `MONGO_URL` | MongoDB connection URL | Yes |
| `BATCH_SIZE` | Chats per batch (default: 25) | No |
| `BROADCAST_DELAY` | Delay between batches (default: 0.05) | No |

## Getting Your Credentials

### 1. Bot Token
1. Open Telegram and search for [@BotFather](https://t.me/BotFather)
2. Send `/newbot` and follow the instructions
3. Copy the token (format: `123456789:ABCdefGHI...`)

### 2. Owner ID
1. Open Telegram and search for [@userinfobot](https://t.me/userinfobot)
2. Send `/start` and copy your user ID

### 3. API ID and API Hash
1. Go to [my.telegram.org](https://my.telegram.org)
2. Log in with your phone number
3. Click "API development tools"
4. Create a new application
5. Copy the `api_id` and `api_hash`

### 4. MongoDB URL
1. Go to [MongoDB Atlas](https://www.mongodb.com/atlas)
2. Create a free cluster
3. Create a database user
4. Get the connection string
5. Replace `<password>` with your password

## Deployment

### Render

1. Fork this repository
2. Create a new Background Worker on [Render](https://render.com)
3. Connect your GitHub repository
4. Set Build Command: `pip install -r requirements.txt`
5. Set Start Command: `python bot.py`
6. Add environment variables
7. Deploy

### Koyeb

1. Fork this repository
2. Create a new App on [Koyeb](https://koyeb.com)
3. Select GitHub and choose your repo
4. Set the run command: `python bot.py`
5. Add environment variables
6. Deploy

### Railway

1. Fork this repository
2. Create a new project on [Railway](https://railway.app)
3. Connect your GitHub repository
4. Add environment variables
5. Deploy

### VPS / Local

```bash
# Clone the repository
git clone https://github.com/YourUsername/BroadcastingPro.git
cd BroadcastingPro

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
# or
venv\Scripts\activate  # Windows

# Install dependencies
pip install -r requirements.txt

# Copy and configure environment variables
cp .env.example .env
# Edit .env with your values

# Run the bot
python bot.py
```

## Usage

### Commands

| Command | Description |
|---------|-------------|
| `/start` | Show welcome message and stats |
| `/stats` | Show detailed statistics |
| `/cleanup` | Remove inactive chats from database |

### How to Broadcast

1. **Start the bot**: Send `/start` to your bot in private chat
2. **Add bot to chats**: Add the bot as admin to your groups/channels
3. **Broadcast**: Send any message to the bot - it broadcasts instantly

### Supported Message Types

- Text (with formatting: bold, italic, code, links)
- Photos (with captions)
- Videos (with captions)
- Documents
- Animations/GIFs
- Voice messages
- Video notes
- Stickers
- Audio files

## How It Works

1. **Chat Detection**: When you add the bot to a group or channel, it automatically stores the chat ID in MongoDB
2. **Broadcasting**: When you send a message to the bot, it copies that message to all stored chats in parallel
3. **Auto Cleanup**: If a chat is invalid (bot was kicked, chat deleted, etc.), it's automatically removed from the database

## Security

- Only the `OWNER_ID` can interact with the bot
- All other users are completely ignored (no response)
- No data leakage or unauthorized access possible
- Uses secure MongoDB connection with authentication

## Performance

- **Speed**: 2-3 seconds for 100+ chats
- **Parallel Processing**: Uses async/await with semaphores
- **Rate Limit Safe**: Automatic FloodWait and SlowmodeWait handling
- **Zero Crashes**: Comprehensive exception handling for all Telegram errors

## Troubleshooting

### Bot not responding
- Check if `OWNER_ID` is correct
- Verify `BOT_TOKEN` is valid
- Check logs for errors

### MongoDB connection failed
- Verify `MONGO_URL` format
- Check if IP is whitelisted in MongoDB Atlas
- Ensure username/password are correct

### Broadcasting not working
- Make sure bot is admin in the chats
- Check if chats are stored (use `/stats`)
- Look for FloodWait errors in logs

### Chat not being tracked
- For channels: Bot must be admin
- For groups: Bot must be member
- Try sending a message in the group to trigger tracking

## File Structure

```
BroadcastingPro/
├── bot.py           # Main bot with handlers
├── config.py        # Configuration management
├── database.py      # MongoDB operations
├── broadcaster.py   # Broadcasting engine
├── requirements.txt # Python dependencies
├── Procfile         # Heroku/Render config
├── runtime.txt      # Python version
├── .env.example     # Environment template
└── README.md        # Documentation
```

## License

This project is licensed under the MIT License.

## Support

For issues or questions, please open an issue on GitHub.
