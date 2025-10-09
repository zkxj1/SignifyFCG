#!/usr/bin/env python3
"""
FCG_GEMINI Service
Main service that processes documents using Gemini's multi-step verification
"""

import os
import asyncio
import logging
from typing import Optional, Tuple, Dict, Any, List
from datetime import datetime

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

from services.base_fcg_service import BaseFCGService
from services.gemini_prompt_engine import GeminiPromptEngine
from models.fcg_schemas import (
    FCGDocument, Stories, Assessment, Claim,
    VerificationStatus, ConfidenceLevel, COLLECTION_NAME
)

logger = logging.getLogger(__name__)


class FCGGeminiService(BaseFCGService):
    """
    FCG service implementation using Gemini for complete fact-checking workflow.
    Inherits from BaseFCGService for MongoDB operations and document management.
    """

    def __init__(
        self,
        gemini_api_key: Optional[str] = None,
        **kwargs
    ):
        """
        Initialize FCG Gemini service.

        Args:
            gemini_api_key: Gemini API key
            **kwargs: Arguments for BaseFCGService
        """
        # Initialize base service
        super().__init__(service_name="FCG_GEMINI", **kwargs)

        # Initialize Gemini engine
        self.gemini_engine = GeminiPromptEngine(api_key=gemini_api_key)

        # Statistics
        self.total_claims_processed = 0
        self.total_api_calls = 0
        self.total_cost_estimate = 0.0

        # Grounding statistics
        self.grounding_successful = 0
        self.grounding_failed = 0
        self.total_search_queries = 0
        self.total_web_results = 0

        logger.info("FCG_GEMINI service initialized with web search grounding")

    async def process_document(
        self,
        document: FCGDocument
    ) -> Tuple[Optional[Stories], Optional[Assessment]]:
        """
        Process a document through the complete Gemini verification workflow.
        Now supports comprehensive multi-source verification including images, videos, and links.

        Args:
            document: FCGDocument to process

        Returns:
            Tuple of (Stories, Assessment) containing verification results
        """
        try:
            session_id = document.session_id
            logger.info(f"Processing session {session_id} with Gemini multi-step verification")

            # Check for duplicate content across documents (respond to everyone, but reuse assessments)
            doc_dict = document.dict() if hasattr(document, 'dict') else document
            original_tweet_id = doc_dict.get('original_tweet_id') if isinstance(doc_dict, dict) else getattr(document, 'original_tweet_id', None)

            if original_tweet_id:
                # Look for existing assessment for this content
                existing_doc = self.collection.find_one({
                    'original_tweet_id': original_tweet_id,
                    'processing_status': 'completed',
                    'assessment': {'$exists': True},
                    'session_id': {'$ne': session_id}  # Exclude current document
                })

                if existing_doc:
                    logger.info(f"Found existing assessment for tweet {original_tweet_id} (session: {existing_doc.get('session_id')})")
                    logger.info(f"Reusing assessment instead of re-verifying (saves API calls)")

                    # Reuse stories and assessment from existing document
                    existing_stories = existing_doc.get('stories')
                    existing_assessment = existing_doc.get('assessment')

                    if existing_stories and existing_assessment:
                        logger.info(f"✅ Reused assessment: {existing_assessment.get('primary_verdict')} | Score: {existing_assessment.get('factuality_score')}")
                        return (existing_stories, existing_assessment)

            # Get verification content (new comprehensive structure)
            # Convert document to dict to access new field
            doc_dict = document.dict() if hasattr(document, 'dict') else document
            verification_content = doc_dict.get('verification_content') if isinstance(doc_dict, dict) else getattr(document, 'verification_content', None)

            # Fallback to legacy fields for backward compatibility
            if not verification_content:
                logger.warning(f"No verification_content found for {session_id}, using legacy fields")
                tweet_text = document.raw_tweet.get('text', '')
                related_tweets = document.related_tweets or []
                verification_content = {
                    'mention_tweet': {'text': '', 'author_username': document.mention_author_username},
                    'original_tweet': {'text': tweet_text, 'author_username': document.original_author_username},
                    'retweet_chain': related_tweets,
                    'all_media': [],
                    'all_external_links': [],
                    'content_summary': {
                        'has_images': False,
                        'has_videos': False,
                        'has_external_links': False,
                        'has_retweet_chain': bool(related_tweets),
                        'total_claims_sources': 1 + len(related_tweets)
                    }
                }

            # Log content summary
            content_summary = verification_content.get('content_summary', {})
            logger.info(
                f"📊 Content for {session_id}: "
                f"{content_summary.get('total_claims_sources', 0)} sources, "
                f"Images: {content_summary.get('has_images', False)}, "
                f"Videos: {content_summary.get('has_videos', False)}, "
                f"Links: {content_summary.get('has_external_links', False)}, "
                f"Retweet chain: {content_summary.get('has_retweet_chain', False)}"
            )

            # Estimate and log cost (simplified for now)
            estimated_cost = 0.025  # Rough estimate per document
            self.total_cost_estimate += estimated_cost
            logger.info(f"Estimated cost for session {session_id}: ${estimated_cost:.4f}")

            # Process through Gemini multi-step engine
            self.total_api_calls += 1
            result = await self.gemini_engine.process_content(
                verification_content=verification_content,
                mention_author=document.mention_author_username,
                original_author=document.original_author_username
            )

            # Parse result into Stories and Assessment objects
            stories = self._parse_stories(result.get('stories', {}))

            # Extract grounding metadata and add to assessment data
            assessment_data = result.get('assessment', {})
            if 'grounding_metadata' in result:
                assessment_data['grounding_metadata'] = result['grounding_metadata']

            assessment = self._parse_assessment(assessment_data)

            # Update statistics
            if stories:
                self.total_claims_processed += len(stories.claims)

            # Track grounding statistics and handle failures
            grounding_status = result.get('grounding_status', {})
            grounding_errors = grounding_status.get('errors', [])

            if grounding_status.get('grounded', False):
                self.grounding_successful += 1
                # Extract grounding metadata for stats
                grounding_meta = result.get('grounding_metadata', {})
                self.total_search_queries += len(grounding_meta.get('search_queries', []))
                self.total_web_results += len(grounding_meta.get('web_results', []))

                # Log warning if retry was needed
                if grounding_status.get('retry_attempted', False):
                    logger.warning(f"⚠️ Session {session_id}: Grounding succeeded after retry")
            else:
                self.grounding_failed += 1
                error_msg = f"Grounding FAILED after {len(grounding_errors)} attempts - response may lack real-time sources"
                logger.error(f"❌ Session {session_id}: {error_msg}")

                # Log grounding failure to document error tracking
                await self._log_grounding_failure(document, grounding_errors)

            logger.info(
                f"✅ Completed verification for {session_id}: "
                f"{len(stories.claims) if stories else 0} claims processed, "
                f"verdict: {assessment.primary_verdict if assessment else 'unknown'}, "
                f"grounded: {grounding_status.get('grounded', False)}"
            )

            return stories, assessment

        except Exception as e:
            logger.error(f"Error processing document {document.session_id}: {e}", exc_info=True)
            raise  # Re-raise exception so base service can mark as failed

    def _parse_stories(self, stories_data: Dict[str, Any]) -> Optional[Stories]:
        """
        Parse Gemini response into Stories object.

        Args:
            stories_data: Stories section from Gemini response

        Returns:
            Stories object or None if parsing fails
        """
        try:
            claims = []

            for claim_data in stories_data.get('claims', []):
                # Parse verification status
                status_map = {
                    'verified': VerificationStatus.VERIFIED,
                    'false': VerificationStatus.FALSE,
                    'misleading': VerificationStatus.MISLEADING,
                    'unverifiable': VerificationStatus.UNVERIFIABLE,
                    'mixed': VerificationStatus.MIXED
                }

                verification_status = status_map.get(
                    claim_data.get('verification_status', 'unverifiable').lower(),
                    VerificationStatus.UNVERIFIABLE
                )

                # Create Claim object
                claim = Claim(
                    claim_id=claim_data.get('claim_id', self._generate_claim_id()),
                    claim_text=claim_data.get('claim_text', ''),
                    claim_type=claim_data.get('claim_type', 'factual'),
                    verification_status=verification_status,
                    confidence_score=float(claim_data.get('confidence_score', 0.5)),
                    credibility_score=int(claim_data.get('credibility_score', 50)),
                    sources=claim_data.get('sources', []),
                    red_flags=claim_data.get('red_flags', []),
                    context=claim_data.get('context')
                )
                claims.append(claim)

            # Create Stories object
            stories = Stories(
                claims=claims,
                total_claims_extracted=stories_data.get('total_claims_extracted', len(claims)),
                total_claims_verified=stories_data.get('total_claims_verified', len(claims)),
                processing_metadata=stories_data.get('processing_metadata', {})
            )

            return stories

        except Exception as e:
            logger.error(f"Error parsing stories: {e}")
            return None

    def _parse_assessment(self, assessment_data: Dict[str, Any]) -> Optional[Assessment]:
        """
        Parse Gemini response into Assessment object.

        Args:
            assessment_data: Assessment section from Gemini response

        Returns:
            Assessment object or None if parsing fails
        """
        try:
            # Parse confidence level
            confidence_map = {
                'high': ConfidenceLevel.HIGH,
                'medium': ConfidenceLevel.MEDIUM,
                'low': ConfidenceLevel.LOW
            }

            confidence_level = confidence_map.get(
                assessment_data.get('confidence_level', 'medium').lower(),
                ConfidenceLevel.MEDIUM
            )

            # Ensure brief summary is within character limit
            brief_summary = assessment_data.get('brief_summary', '')
            if len(brief_summary) > 260:
                brief_summary = brief_summary[:257] + "..."

            # Create Assessment object
            assessment = Assessment(
                factuality_score=int(assessment_data.get('factuality_score', 50)),
                credibility_score=int(assessment_data.get('credibility_score', 5)),
                red_flag_count=int(assessment_data.get('red_flag_count', 0)),
                primary_verdict=assessment_data.get('primary_verdict', 'Unverifiable'),
                brief_summary=brief_summary,
                detailed_assessment=assessment_data.get('detailed_assessment', ''),
                confidence_level=confidence_level,
                red_flags=assessment_data.get('red_flags', []),  # Include the red_flags array
                graphic_data=assessment_data.get('graphic_data'),
                key_findings=assessment_data.get('key_findings', []),
                grounding_metadata=assessment_data.get('grounding_metadata')
            )

            return assessment

        except Exception as e:
            logger.error(f"Error parsing assessment: {e}")
            return None

    def _generate_claim_id(self) -> str:
        """Generate a unique claim ID"""
        import uuid
        return str(uuid.uuid4())[:8]

    async def _log_grounding_failure(
        self,
        document: FCGDocument,
        grounding_errors: List[Dict[str, Any]]
    ) -> None:
        """
        Log grounding failures to document error tracking.

        Args:
            document: The FCGDocument being processed
            grounding_errors: List of grounding error details
        """
        try:
            session_id = document.session_id

            # Build comprehensive error message
            error_details = {
                'error_type': 'grounding_failure',
                'session_id': session_id,
                'attempts': len(grounding_errors),
                'failures': grounding_errors,
                'timestamp': datetime.now().isoformat(),
                'impact': 'Verification may rely on training data instead of real-time web sources'
            }

            # Update document error tracking in MongoDB
            update_result = self.collection.update_one(
                {'session_id': session_id},
                {
                    '$set': {
                        'error_tracking.has_errors': True,
                        'updated_at': datetime.now()
                    },
                    '$inc': {
                        'error_tracking.error_count': 1
                    },
                    '$push': {
                        'error_tracking.errors': {
                            'type': 'grounding_failure',
                            'message': f"Web search grounding failed after {len(grounding_errors)} attempts",
                            'details': error_details,
                            'timestamp': datetime.now()
                        }
                    }
                }
            )

            if update_result.modified_count > 0:
                logger.info(f"📝 Grounding failure logged to error_tracking for session {session_id}")
            else:
                logger.warning(f"⚠️ Failed to log grounding error to MongoDB for session {session_id}")

        except Exception as e:
            logger.error(f"Error logging grounding failure: {e}")

    def get_statistics(self) -> Dict[str, Any]:
        """
        Get extended statistics including Gemini-specific metrics.

        Returns:
            Dictionary of statistics
        """
        base_stats = super().get_statistics()

        # Add Gemini-specific stats
        total_grounding_attempts = self.grounding_successful + self.grounding_failed
        grounding_success_rate = (
            (self.grounding_successful / total_grounding_attempts * 100)
            if total_grounding_attempts > 0 else 0
        )

        base_stats.update({
            'total_claims_processed': self.total_claims_processed,
            'total_api_calls': self.total_api_calls,
            'total_cost_estimate': round(self.total_cost_estimate, 4),
            'average_cost_per_document': round(
                self.total_cost_estimate / self.documents_processed
                if self.documents_processed > 0 else 0,
                4
            ),
            'average_claims_per_document': round(
                self.total_claims_processed / self.documents_processed
                if self.documents_processed > 0 else 0,
                1
            ),
            'grounding_statistics': {
                'successful': self.grounding_successful,
                'failed': self.grounding_failed,
                'success_rate': round(grounding_success_rate, 1),
                'total_search_queries': self.total_search_queries,
                'total_web_results': self.total_web_results,
                'avg_queries_per_verification': round(
                    self.total_search_queries / self.grounding_successful
                    if self.grounding_successful > 0 else 0,
                    1
                ),
                'avg_results_per_verification': round(
                    self.total_web_results / self.grounding_successful
                    if self.grounding_successful > 0 else 0,
                    1
                )
            }
        })

        return base_stats


    async def health_check(self) -> Dict[str, Any]:
        """
        Health check endpoint data.

        Returns:
            Dictionary with health status and statistics
        """
        try:
            # Check MongoDB connection
            mongo_healthy = False
            try:
                # Ping MongoDB
                self.db.command('ping')
                mongo_healthy = True
            except Exception as e:
                logger.warning(f"MongoDB health check failed: {e}")

            # Check Gemini API
            gemini_healthy = self.gemini_engine is not None

            return {
                'status': 'healthy' if (mongo_healthy and gemini_healthy) else 'degraded',
                'timestamp': datetime.now().isoformat(),
                'service': 'FCG_GEMINI',
                'checks': {
                    'mongodb': 'connected' if mongo_healthy else 'disconnected',
                    'gemini_api': 'ready' if gemini_healthy else 'not_ready'
                },
                'statistics': self.get_statistics()
            }
        except Exception as e:
            logger.error(f"Health check error: {e}")
            return {
                'status': 'unhealthy',
                'error': str(e),
                'timestamp': datetime.now().isoformat()
            }


async def run_health_server(service: FCGGeminiService):
    """
    Run a simple HTTP server for health checks.
    """
    from aiohttp import web

    async def health_handler(request):
        health_data = await service.health_check()
        status_code = 200 if health_data['status'] == 'healthy' else 503
        return web.json_response(health_data, status=status_code)

    app = web.Application()
    app.router.add_get('/health', health_handler)

    port = int(os.getenv('HEALTH_CHECK_PORT', '8080'))
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, '0.0.0.0', port)
    await site.start()

    logger.info(f"Health check server running on port {port}")
    return runner


async def main():
    """
    Main entry point for running FCG_GEMINI service.
    """
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    # Load environment variables
    from dotenv import load_dotenv
    load_dotenv('config/.env')

    logger.info("Starting FCG_GEMINI Service...")

    # Check for API key
    if not os.getenv('GEMINI_API_KEY'):
        logger.error("GEMINI_API_KEY environment variable not set!")
        return

    try:
        # Initialize and run service
        service = FCGGeminiService()

        # Start health check server
        health_runner = await run_health_server(service)

        # Log startup information
        logger.info("=" * 60)
        logger.info("FCG_GEMINI Service Started")
        logger.info(f"Instance ID: {service.instance_id}")
        logger.info(f"MongoDB: {service.mongodb_uri.split('@')[1] if '@' in service.mongodb_uri else 'local'}")
        logger.info(f"Collection: {service.database_name}/{COLLECTION_NAME}")
        logger.info(f"Batch Size: {service.batch_size}")
        logger.info(f"Poll Interval: {service.poll_interval}s")
        logger.info("=" * 60)

        # Run service
        await service.run()

    except KeyboardInterrupt:
        logger.info("Received shutdown signal...")
    except Exception as e:
        logger.error(f"Service failed: {e}", exc_info=True)
    finally:
        logger.info("FCG_GEMINI Service stopped")


if __name__ == "__main__":
    # For testing the service directly
    asyncio.run(main())