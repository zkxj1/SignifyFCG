#!/usr/bin/env python3
"""
Run script for X Mention Bot
Scans X notifications for mentions and stores them in signify_fcg_pipeline
"""

import os
import sys
import asyncio
import logging
from pathlib import Path

# Add parent directory to path
sys.path.append(str(Path(__file__).parent))

# Load environment variables
from dotenv import load_dotenv
env_path = Path(__file__).parent / 'config' / '.env'
load_dotenv(env_path)

# Configure logging
log_dir = Path(os.getenv('LOG_DIR', './logs'))
log_dir.mkdir(exist_ok=True)

logging.basicConfig(
    level=getattr(logging, os.getenv('LOG_LEVEL', 'INFO')),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(log_dir / 'x_mention_bot.log')
    ]
)

logger = logging.getLogger(__name__)


async def main():
    """Main entry point for X Mention Bot."""
    logger.info("=" * 60)
    logger.info("Starting X Mention Bot")
    logger.info("=" * 60)

    try:
        from services.x_mention_bot import XMentionBot

        # Verify credentials
        required_env_vars = [
            'X_API_KEY',
            'X_API_KEY_SECRET',
            'X_ACCESS_TOKEN',
            'X_ACCESS_TOKEN_SECRET',
            'X_BEARER_TOKEN',
            'MONGODB_URI'
        ]

        missing_vars = [var for var in required_env_vars if not os.getenv(var)]
        if missing_vars:
            logger.error(f"Missing required environment variables: {', '.join(missing_vars)}")
            logger.error("Please check your config/.env file")
            return 1

        # Initialize and run bot
        bot = XMentionBot()
        await bot.run()

    except KeyboardInterrupt:
        logger.info("\nShutdown signal received")
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        return 1
    finally:
        logger.info("X Mention Bot shutdown complete")

    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
