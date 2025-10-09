#!/usr/bin/env python3
"""
Base FCG Service Class
Foundation for all Fact Check Group (FCG) services
Handles MongoDB operations, document claiming, and common functionality
"""

import os
import asyncio
import logging
import socket
from abc import ABC, abstractmethod
from typing import Dict, Optional, Any, List
from datetime import datetime, timedelta
from pymongo import MongoClient, UpdateOne
from pymongo.errors import PyMongoError

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

from models.fcg_schemas import (
    FCGDocument, ProcessingStatus, Stories, Assessment,
    COLLECTION_NAME, INDEXES
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class BaseFCGService(ABC):
    """
    Abstract base class for FCG services.
    Provides common functionality for document processing, MongoDB operations,
    and error handling.
    """

    def __init__(
        self,
        service_name: str,
        mongodb_uri: Optional[str] = None,
        database_name: str = "signify_fcg",
        batch_size: int = 10,
        poll_interval: int = 5,
        lock_timeout_minutes: int = 5
    ):
        """
        Initialize base FCG service.

        Args:
            service_name: Unique name for this service instance
            mongodb_uri: MongoDB connection string
            database_name: Name of MongoDB database
            batch_size: Number of documents to process per batch
            poll_interval: Seconds between polling for new documents
            lock_timeout_minutes: Minutes before locked documents are released
        """
        self.service_name = service_name
        self.instance_id = f"{service_name}_{socket.gethostname()}_{os.getpid()}"
        self.batch_size = batch_size
        self.poll_interval = poll_interval
        self.lock_timeout_minutes = lock_timeout_minutes

        # MongoDB connection
        self.mongodb_uri = mongodb_uri or os.getenv(
            'MONGODB_URI',
            'mongodb+srv://kj_db_user:hv6KJWnsJ0tz3Wrp@signifynews.quaboim.mongodb.net/signify_fcg'
        )
        self.database_name = database_name

        # Initialize MongoDB
        self._init_mongodb()

        # Statistics
        self.documents_processed = 0
        self.documents_failed = 0
        self.start_time = datetime.utcnow()

        # Control flag for graceful shutdown
        self.running = True

        logger.info(f"Initialized {self.service_name} (instance: {self.instance_id})")

    def _init_mongodb(self):
        """Initialize MongoDB connection and ensure indexes"""
        try:
            self.mongo_client = MongoClient(self.mongodb_uri, serverSelectionTimeoutMS=5000)
            self.db = self.mongo_client[self.database_name]
            self.collection = self.db[COLLECTION_NAME]

            # Test connection
            self.mongo_client.server_info()

            # Create indexes
            for index_spec in INDEXES:
                self.collection.create_index(**index_spec)

            logger.info(f"Connected to MongoDB: {self.database_name}/{COLLECTION_NAME}")
        except Exception as e:
            logger.error(f"Failed to connect to MongoDB: {e}")
            raise

    async def run(self):
        """
        Main service loop - polls for new documents and processes them.
        """
        logger.info(f"{self.service_name} starting main loop...")

        try:
            while self.running:
                try:
                    # Release any stuck documents
                    self._release_stuck_documents()

                    # Claim and process new documents
                    documents = self._claim_documents()

                    if documents:
                        logger.info(f"Processing {len(documents)} documents...")
                        await self._process_batch(documents)
                    else:
                        # No documents to process, wait
                        await asyncio.sleep(self.poll_interval)

                except Exception as e:
                    logger.error(f"Error in main loop: {e}", exc_info=True)
                    await asyncio.sleep(self.poll_interval)

        except KeyboardInterrupt:
            logger.info(f"{self.service_name} shutting down gracefully...")
        finally:
            self._cleanup()

    def _claim_documents(self) -> List[Dict]:
        """
        Atomically claim documents for processing using findOneAndUpdate.

        Returns:
            List of claimed documents
        """
        claimed_documents = []

        for _ in range(self.batch_size):
            try:
                # Atomically claim one document
                document = self.collection.find_one_and_update(
                    {
                        'processing_status': ProcessingStatus.NEW.value,
                        'locked': False
                    },
                    {
                        '$set': {
                            'locked': True,
                            'locked_by': self.instance_id,
                            'locked_at': datetime.utcnow(),
                            'processing_status': ProcessingStatus.PROCESSING.value
                        }
                    },
                    return_document=True
                )

                if document:
                    claimed_documents.append(document)
                else:
                    # No more documents available
                    break

            except Exception as e:
                logger.error(f"Error claiming document: {e}")
                break

        if claimed_documents:
            logger.info(f"Claimed {len(claimed_documents)} documents for processing")

        return claimed_documents

    def _release_stuck_documents(self):
        """
        Release documents that have been locked for too long.
        """
        try:
            timeout_threshold = datetime.utcnow() - timedelta(minutes=self.lock_timeout_minutes)

            result = self.collection.update_many(
                {
                    'locked': True,
                    'locked_at': {'$lt': timeout_threshold}
                },
                {
                    '$set': {
                        'locked': False,
                        'locked_by': None,
                        'locked_at': None,
                        'processing_status': ProcessingStatus.NEW.value,
                        'error_message': 'Released due to timeout'
                    }
                }
            )

            if result.modified_count > 0:
                logger.warning(f"Released {result.modified_count} stuck documents")

        except Exception as e:
            logger.error(f"Error releasing stuck documents: {e}")

    async def _process_batch(self, documents: List[Dict]):
        """
        Process a batch of documents.

        Args:
            documents: List of documents to process
        """
        tasks = []
        for doc in documents:
            task = asyncio.create_task(self._process_single_document(doc))
            tasks.append(task)

        # Wait for all tasks to complete
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Log results
        for doc, result in zip(documents, results):
            if isinstance(result, Exception):
                logger.error(f"Failed to process document {doc['session_id']}: {result}")
                self.documents_failed += 1
            else:
                self.documents_processed += 1

    async def _process_single_document(self, document: Dict):
        """
        Process a single document with error handling.

        Args:
            document: MongoDB document to process
        """
        session_id = document['session_id']

        try:
            logger.info(f"Processing document {session_id}...")

            # Convert MongoDB dict to FCGDocument
            fcg_doc = FCGDocument.from_dict(document)

            # Process the document (implemented by subclasses)
            stories, assessment = await self.process_document(fcg_doc)

            # Update MongoDB with results
            update_data = {
                'stories': stories.to_dict() if stories else None,
                'assessment': assessment.to_dict() if assessment else None,
                'processing_status': ProcessingStatus.COMPLETED.value,
                'processed_at': datetime.utcnow(),
                'updated_at': datetime.utcnow(),
                'locked': False,
                'locked_by': None,
                'locked_at': None
            }

            # Atomically update only if we still own the lock
            result = self.collection.update_one(
                {
                    'session_id': session_id,
                    'locked_by': self.instance_id  # Ensure we still own the lock
                },
                {'$set': update_data}
            )

            if result.matched_count == 0:
                logger.warning(f"⚠️ Document {session_id} was released/reclaimed - skipping update")
            else:
                logger.info(f"✅ Successfully processed document {session_id}")

        except Exception as e:
            logger.error(f"Error processing document {session_id}: {e}", exc_info=True)

            # Atomically update error status only if we still own the lock
            result = self.collection.update_one(
                {
                    'session_id': session_id,
                    'locked_by': self.instance_id  # Ensure we still own the lock
                },
                {
                    '$set': {
                        'processing_status': ProcessingStatus.ERROR.value,
                        'error_message': str(e),
                        'error_details': {
                            'service': self.service_name,
                            'instance': self.instance_id,
                            'timestamp': datetime.utcnow()
                        },
                        'locked': False,
                        'locked_by': None,
                        'locked_at': None
                    }
                }
            )

            if result.matched_count == 0:
                logger.warning(f"⚠️ Document {session_id} was released/reclaimed - error not recorded")

            raise

    @abstractmethod
    async def process_document(self, document: FCGDocument) -> tuple[Optional[Stories], Optional[Assessment]]:
        """
        Process a document and return Stories and Assessment.
        Must be implemented by subclasses.

        Args:
            document: FCGDocument to process

        Returns:
            Tuple of (Stories, Assessment) or (None, None) if processing fails
        """
        pass

    def get_statistics(self) -> Dict[str, Any]:
        """
        Get service statistics.

        Returns:
            Dictionary of statistics
        """
        uptime = datetime.utcnow() - self.start_time

        return {
            'service': self.service_name,
            'instance': self.instance_id,
            'uptime_seconds': uptime.total_seconds(),
            'documents_processed': self.documents_processed,
            'documents_failed': self.documents_failed,
            'success_rate': (
                self.documents_processed / (self.documents_processed + self.documents_failed)
                if (self.documents_processed + self.documents_failed) > 0
                else 0
            ),
            'start_time': self.start_time.isoformat(),
            'current_time': datetime.utcnow().isoformat()
        }

    def stop(self):
        """Stop the service gracefully"""
        logger.info(f"Stopping {self.service_name}...")
        self.running = False

    def _cleanup(self):
        """Clean up resources on shutdown"""
        try:
            # Release any documents locked by this instance
            result = self.collection.update_many(
                {'locked_by': self.instance_id},
                {
                    '$set': {
                        'locked': False,
                        'locked_by': None,
                        'locked_at': None,
                        'processing_status': ProcessingStatus.NEW.value
                    }
                }
            )

            if result.modified_count > 0:
                logger.info(f"Released {result.modified_count} documents on shutdown")

            # Log final statistics
            stats = self.get_statistics()
            logger.info(f"Final statistics: {stats}")

            # Close MongoDB connection
            self.mongo_client.close()

        except Exception as e:
            logger.error(f"Error during cleanup: {e}")

    def health_check(self) -> Dict[str, Any]:
        """
        Perform health check on the service.

        Returns:
            Health status dictionary
        """
        health = {
            'service': self.service_name,
            'status': 'healthy',
            'checks': {}
        }

        # Check MongoDB connection
        try:
            self.mongo_client.server_info()
            health['checks']['mongodb'] = 'connected'
        except Exception as e:
            health['status'] = 'unhealthy'
            health['checks']['mongodb'] = f'error: {str(e)}'

        # Add statistics
        health['statistics'] = self.get_statistics()

        return health