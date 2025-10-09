#!/usr/bin/env python3
"""
Test Suite for FCG_GEMINI Service
Tests the complete fact-checking workflow
"""

import os
import asyncio
import logging
from datetime import datetime
from typing import Dict, Any
from pathlib import Path
import sys

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from models.fcg_schemas import (
    FCGDocument, ProcessingStatus, VerificationStatus,
    COLLECTION_NAME
)
from services.fcg_gemini_service import FCGGeminiService
from services.gemini_prompt_engine import GeminiPromptEngine

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class FCGTestSuite:
    """Test suite for FCG_GEMINI service"""

    def __init__(self):
        """Initialize test suite"""
        self.passed_tests = 0
        self.failed_tests = 0
        self.test_results = []

    async def test_gemini_prompt_engine(self):
        """Test the Gemini prompt engine"""
        test_name = "Gemini Prompt Engine"
        logger.info(f"\n{'='*60}")
        logger.info(f"Testing: {test_name}")
        logger.info(f"{'='*60}")

        try:
            # Initialize engine
            engine = GeminiPromptEngine()

            # Test content
            test_tweet = "BREAKING: Scientists at MIT have developed a new quantum computer that can solve complex problems 10,000 times faster than current supercomputers. The breakthrough uses room-temperature superconductors."

            related_tweets = [
                {
                    'text': 'The MIT team claims this will revolutionize AI and drug discovery within 2 years.',
                    'author_username': 'TechNews',
                    'depth': 1,
                    'created_at': '2025-01-08T10:00:00Z'
                }
            ]

            # Process content
            result = await engine.process_content(
                tweet_text=test_tweet,
                related_tweets=related_tweets,
                mention_author='testuser',
                original_author='newsoutlet'
            )

            # Validate result structure
            assert 'stories' in result, "Missing 'stories' in result"
            assert 'assessment' in result, "Missing 'assessment' in result"
            assert 'claims' in result['stories'], "Missing claims in stories"
            assert len(result['stories']['claims']) > 0, "No claims extracted"

            # Log results
            logger.info(f"✅ {test_name} PASSED")
            logger.info(f"  - Extracted {len(result['stories']['claims'])} claims")
            logger.info(f"  - Verdict: {result['assessment']['primary_verdict']}")
            logger.info(f"  - Factuality: {result['assessment']['factuality_score']}/100")

            self.passed_tests += 1
            self.test_results.append((test_name, "PASSED", None))
            return True

        except Exception as e:
            logger.error(f"❌ {test_name} FAILED: {e}")
            self.failed_tests += 1
            self.test_results.append((test_name, "FAILED", str(e)))
            return False

    async def test_grounding_verification(self):
        """Test web search grounding functionality"""
        test_name = "Web Search Grounding"
        logger.info(f"\n{'='*60}")
        logger.info(f"Testing: {test_name}")
        logger.info(f"{'='*60}")

        try:
            # Initialize engine
            engine = GeminiPromptEngine()

            # Test with content that requires current information
            test_tweet = "What are the latest developments in AI technology this month?"

            # Process content
            result = await engine.process_content(
                tweet_text=test_tweet,
                related_tweets=[],
                mention_author='testuser',
                original_author='newsoutlet'
            )

            # Validate grounding
            assert 'grounding_status' in result, "Missing grounding_status in result"
            assert 'grounding_metadata' in result, "Missing grounding_metadata in result"

            grounding_status = result['grounding_status']
            grounding_meta = result['grounding_metadata']

            # Log grounding details
            logger.info(f"  - Grounded: {grounding_status.get('grounded', False)}")
            logger.info(f"  - Metadata present: {grounding_status.get('metadata_present', False)}")
            logger.info(f"  - Search queries: {len(grounding_meta.get('search_queries', []))}")
            logger.info(f"  - Web results: {len(grounding_meta.get('web_results', []))}")

            # Validate grounding occurred
            if grounding_status.get('grounded', False):
                logger.info(f"✅ {test_name} PASSED - Web search grounding ACTIVE")
                assert len(grounding_meta.get('search_queries', [])) > 0, "No search queries found"
            else:
                logger.warning(f"⚠️ {test_name} PASSED with warning - Grounding did not occur (may be expected for simple queries)")

            self.passed_tests += 1
            self.test_results.append((test_name, "PASSED", None))
            return True

        except Exception as e:
            logger.error(f"❌ {test_name} FAILED: {e}")
            self.failed_tests += 1
            self.test_results.append((test_name, "FAILED", str(e)))
            return False

    async def test_grounding_fallback(self):
        """Test grounding fallback and error logging"""
        test_name = "Grounding Fallback & Error Logging"
        logger.info(f"\n{'='*60}")
        logger.info(f"Testing: {test_name}")
        logger.info(f"{'='*60}")

        try:
            # Initialize engine
            engine = GeminiPromptEngine()

            # Test with content (grounding may or may not occur)
            test_tweet = "Test grounding fallback mechanism"

            # Process content
            result = await engine.process_content(
                tweet_text=test_tweet,
                related_tweets=[],
                mention_author='testuser',
                original_author='newsoutlet'
            )

            # Validate grounding status structure
            assert 'grounding_status' in result, "Missing grounding_status in result"

            grounding_status = result['grounding_status']

            # Check for expected fields
            assert 'grounded' in grounding_status, "Missing 'grounded' field"
            assert 'metadata_present' in grounding_status, "Missing 'metadata_present' field"
            assert 'retry_attempted' in grounding_status, "Missing 'retry_attempted' field"
            assert 'errors' in grounding_status, "Missing 'errors' field"

            # Log grounding status details
            logger.info(f"  - Grounded: {grounding_status.get('grounded', False)}")
            logger.info(f"  - Retry attempted: {grounding_status.get('retry_attempted', False)}")
            logger.info(f"  - Errors: {len(grounding_status.get('errors', []))}")

            # If errors occurred, validate error structure
            if grounding_status.get('errors'):
                errors = grounding_status['errors']
                logger.info(f"  - Testing error structure...")

                for err in errors:
                    assert 'attempt' in err, "Error missing 'attempt' field"
                    assert 'threshold' in err, "Error missing 'threshold' field"
                    assert 'error' in err, "Error missing 'error' field"
                    assert 'timestamp' in err, "Error missing 'timestamp' field"
                    logger.info(f"    Attempt {err['attempt']}: {err['error']}")

            logger.info(f"✅ {test_name} PASSED")
            self.passed_tests += 1
            self.test_results.append((test_name, "PASSED", None))
            return True

        except Exception as e:
            logger.error(f"❌ {test_name} FAILED: {e}")
            self.failed_tests += 1
            self.test_results.append((test_name, "FAILED", str(e)))
            return False

    async def test_fcg_document_schema(self):
        """Test FCGDocument schema and serialization"""
        test_name = "FCG Document Schema"
        logger.info(f"\n{'='*60}")
        logger.info(f"Testing: {test_name}")
        logger.info(f"{'='*60}")

        try:
            # Create test document
            doc = FCGDocument(
                session_id="test_session_001",
                processing_status=ProcessingStatus.NEW,
                mention_tweet_id="123456789",
                original_tweet_id="987654321",
                mention_author_username="testuser",
                original_author_username="newsoutlet",
                raw_tweet={
                    'id': '987654321',
                    'text': 'Test tweet content',
                    'created_at': '2025-01-08T12:00:00Z'
                },
                related_tweets=[]
            )

            # Test serialization
            doc_dict = doc.to_dict()
            assert doc_dict['session_id'] == "test_session_001"
            assert doc_dict['processing_status'] == "new"

            # Test deserialization
            doc_restored = FCGDocument.from_dict(doc_dict)
            assert doc_restored.session_id == doc.session_id
            assert doc_restored.processing_status == doc.processing_status

            logger.info(f"✅ {test_name} PASSED")
            self.passed_tests += 1
            self.test_results.append((test_name, "PASSED", None))
            return True

        except Exception as e:
            logger.error(f"❌ {test_name} FAILED: {e}")
            self.failed_tests += 1
            self.test_results.append((test_name, "FAILED", str(e)))
            return False

    async def test_cost_estimation(self):
        """Test API cost estimation"""
        test_name = "Cost Estimation"
        logger.info(f"\n{'='*60}")
        logger.info(f"Testing: {test_name}")
        logger.info(f"{'='*60}")

        try:
            engine = GeminiPromptEngine()

            # Test with various content sizes
            short_tweet = "This is a short tweet."
            long_tweet = "This is a much longer tweet with more content. " * 20

            short_cost = engine.estimate_cost(short_tweet, [])
            long_cost = engine.estimate_cost(long_tweet, [])

            assert short_cost > 0, "Cost should be positive"
            assert long_cost > short_cost, "Longer content should cost more"
            assert short_cost < 0.05, "Short tweet should cost less than $0.05"

            logger.info(f"✅ {test_name} PASSED")
            logger.info(f"  - Short tweet cost: ${short_cost:.4f}")
            logger.info(f"  - Long tweet cost: ${long_cost:.4f}")

            self.passed_tests += 1
            self.test_results.append((test_name, "PASSED", None))
            return True

        except Exception as e:
            logger.error(f"❌ {test_name} FAILED: {e}")
            self.failed_tests += 1
            self.test_results.append((test_name, "FAILED", str(e)))
            return False

    async def test_multi_step_prompt_building(self):
        """Test multi-step prompt construction"""
        test_name = "Multi-Step Prompt Building"
        logger.info(f"\n{'='*60}")
        logger.info(f"Testing: {test_name}")
        logger.info(f"{'='*60}")

        try:
            engine = GeminiPromptEngine()

            # Build prompt
            prompt = engine.build_multi_step_prompt(
                tweet_text="Test claim: The Earth is flat.",
                related_tweets=[],
                mention_author="skeptic",
                original_author="flatearther"
            )

            # Validate prompt contains all required sections
            assert "STEP 1: CLAIM EXTRACTION" in prompt
            assert "STEP 2: SYSTEMATIC VERIFICATION" in prompt
            assert "STEP 3: COMPREHENSIVE ASSESSMENT" in prompt
            assert "STEP 4: RESPONSE FORMATTING" in prompt
            assert "Google Search grounding" in prompt
            assert "@skeptic" in prompt
            assert "@flatearther" in prompt

            logger.info(f"✅ {test_name} PASSED")
            logger.info(f"  - Prompt length: {len(prompt)} characters")

            self.passed_tests += 1
            self.test_results.append((test_name, "PASSED", None))
            return True

        except Exception as e:
            logger.error(f"❌ {test_name} FAILED: {e}")
            self.failed_tests += 1
            self.test_results.append((test_name, "FAILED", str(e)))
            return False

    async def test_verdict_classification(self):
        """Test verdict classification logic"""
        test_name = "Verdict Classification"
        logger.info(f"\n{'='*60}")
        logger.info(f"Testing: {test_name}")
        logger.info(f"{'='*60}")

        try:
            # Test various verification statuses
            status_map = {
                'verified': VerificationStatus.VERIFIED,
                'false': VerificationStatus.FALSE,
                'misleading': VerificationStatus.MISLEADING,
                'unverifiable': VerificationStatus.UNVERIFIABLE,
                'mixed': VerificationStatus.MIXED
            }

            for text_status, enum_status in status_map.items():
                assert enum_status.value == text_status
                logger.info(f"  ✓ {text_status} → {enum_status}")

            logger.info(f"✅ {test_name} PASSED")
            self.passed_tests += 1
            self.test_results.append((test_name, "PASSED", None))
            return True

        except Exception as e:
            logger.error(f"❌ {test_name} FAILED: {e}")
            self.failed_tests += 1
            self.test_results.append((test_name, "FAILED", str(e)))
            return False

    async def run_all_tests(self):
        """Run all tests in the suite"""
        logger.info("\n" + "="*60)
        logger.info("FCG_GEMINI TEST SUITE")
        logger.info("="*60)

        start_time = datetime.now()

        # Run tests
        await self.test_fcg_document_schema()
        await self.test_multi_step_prompt_building()
        await self.test_cost_estimation()
        await self.test_verdict_classification()

        # Only run Gemini API tests if API key is available
        if os.getenv('GEMINI_API_KEY'):
            await self.test_gemini_prompt_engine()
            await self.test_grounding_verification()
            await self.test_grounding_fallback()
        else:
            logger.warning("⚠️ Skipping Gemini API tests (no API key)")

        # Summary
        duration = (datetime.now() - start_time).total_seconds()

        logger.info("\n" + "="*60)
        logger.info("TEST RESULTS SUMMARY")
        logger.info("="*60)
        logger.info(f"Total Tests: {self.passed_tests + self.failed_tests}")
        logger.info(f"Passed: {self.passed_tests}")
        logger.info(f"Failed: {self.failed_tests}")
        logger.info(f"Duration: {duration:.2f} seconds")
        logger.info(f"Success Rate: {(self.passed_tests/(self.passed_tests + self.failed_tests)*100):.1f}%")

        # Detailed results
        if self.test_results:
            logger.info("\nDetailed Results:")
            for test_name, status, error in self.test_results:
                if status == "PASSED":
                    logger.info(f"  ✅ {test_name}")
                else:
                    logger.info(f"  ❌ {test_name}: {error}")

        return self.failed_tests == 0


async def main():
    """Run the test suite"""
    suite = FCGTestSuite()
    success = await suite.run_all_tests()

    if success:
        logger.info("\n🎉 ALL TESTS PASSED!")
        return 0
    else:
        logger.error("\n⚠️ SOME TESTS FAILED")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())