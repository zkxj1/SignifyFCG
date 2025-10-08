#!/usr/bin/env python3
"""
Run script for FCG Gemini Service
Starts the main fact-checking engine with health check endpoint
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
        logging.FileHandler(log_dir / 'fcg_gemini.log')
    ]
)

logger = logging.getLogger(__name__)


async def main():
    """Main entry point for FCG Gemini Service."""
    logger.info("=" * 60)
    logger.info("Starting FCG Gemini Service")
    logger.info("=" * 60)

    try:
        from services.fcg_gemini_service import FCGGeminiService, run_health_server

        # Verify credentials
        required_env_vars = [
            'GEMINI_API_KEY',
            'MONGODB_URI',
            'GOOGLE_SEARCH_API_KEY',
            'GOOGLE_SEARCH_ENGINE_ID'
        ]

        missing_vars = [var for var in required_env_vars if not os.getenv(var)]
        if missing_vars:
            logger.error(f"Missing required environment variables: {', '.join(missing_vars)}")
            logger.error("Please check your config/.env file")
            return 1

        # Initialize service
        service = FCGGeminiService()

        # Start health check server
        health_runner = await run_health_server(service)
        logger.info(f"Health check endpoint: http://localhost:{os.getenv('HEALTH_CHECK_PORT', '8080')}/health")

        # Log configuration
        logger.info(f"MongoDB: {service.mongodb_uri.split('@')[1] if '@' in service.mongodb_uri else 'local'}")
        logger.info(f"Collection: {service.database_name}/{service.collection_name}")
        logger.info(f"Batch Size: {service.batch_size}")
        logger.info(f"Poll Interval: {service.poll_interval}s")
        logger.info(f"Web Search: Enabled")
        logger.info("=" * 60)

        # Run the service
        await service.run()

    except KeyboardInterrupt:
        logger.info("\nShutdown signal received")
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        return 1
    finally:
        # Cleanup
        if 'health_runner' in locals():
            await health_runner.cleanup()
        if 'service' in locals():
            service.cleanup()
        logger.info("FCG Gemini Service shutdown complete")

    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)