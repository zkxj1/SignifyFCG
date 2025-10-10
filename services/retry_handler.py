#!/usr/bin/env python3
"""
Retry Handler for FCG Services
Handles error classification, retry logic, and exponential backoff
"""

import re
import logging
from typing import Dict, Optional, Tuple
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class RetryHandler:
    """
    Handles retry logic for transient errors in FCG services.
    """

    # Retryable error patterns (transient errors worth retrying)
    RETRYABLE_PATTERNS = [
        # Gemini API errors
        r'503\s+UNAVAILABLE',  # API overloaded
        r'429\s+RESOURCE_EXHAUSTED',  # Rate limit
        r'500\s+INTERNAL',  # Server error
        r'502\s+BAD_GATEWAY',  # Gateway error
        r'504\s+GATEWAY_TIMEOUT',  # Gateway timeout

        # Gemini API response issues
        r'Gemini API returned empty response',  # Empty response.text
        r'response\.text is None',  # None response
        r'API may be overloaded',  # Overload indicator
        r"'NoneType' object has no attribute 'strip'",  # NoneType error from empty response
        r'Expecting value: line 1 column 1',  # Empty/malformed JSON response
        r'JSONDecodeError',  # Any JSON decode error (likely malformed Gemini response)

        # Network errors
        r'Connection.*timeout',
        r'Connection.*refused',
        r'Connection.*reset',
        r'Temporary failure',
        r'Service unavailable',

        # MongoDB errors
        r'pymongo.*timeout',
        r'pymongo.*connection.*error',
    ]

    # Permanent error patterns (no point in retrying)
    PERMANENT_PATTERNS = [
        # Gemini API errors
        r'400\s+INVALID_ARGUMENT',  # Bad request
        r'401\s+UNAUTHENTICATED',  # Auth failure
        r'403\s+PERMISSION_DENIED',  # Access denied
        r'404\s+NOT_FOUND',  # Resource not found

        # Data validation errors
        r'ValidationError',
        r'Invalid.*format',
        r'Schema.*error',

        # API key errors
        r'API key.*invalid',
        r'API key.*expired',
    ]

    # Backoff configuration
    BASE_DELAY_SECONDS = 30  # First retry after 30s
    BACKOFF_MULTIPLIER = 2   # Each retry doubles the delay
    MAX_DELAY_SECONDS = 300  # Cap at 5 minutes

    @classmethod
    def is_retryable(cls, error_message: str) -> bool:
        """
        Determine if an error is retryable based on the error message.

        Args:
            error_message: Error message string

        Returns:
            True if error is retryable, False otherwise
        """
        if not error_message:
            return False

        # Check for permanent errors first (these take priority)
        for pattern in cls.PERMANENT_PATTERNS:
            if re.search(pattern, error_message, re.IGNORECASE):
                logger.info(f"🚫 Permanent error detected (pattern: {pattern})")
                return False

        # Check for retryable errors
        for pattern in cls.RETRYABLE_PATTERNS:
            if re.search(pattern, error_message, re.IGNORECASE):
                logger.info(f"🔄 Retryable error detected (pattern: {pattern})")
                return True

        # Default: treat unknown errors as permanent (safer)
        logger.warning(f"⚠️ Unknown error pattern - treating as permanent: {error_message[:100]}")
        return False

    @classmethod
    def calculate_next_retry(
        cls,
        retry_count: int,
        max_retries: int = 3
    ) -> Tuple[Optional[datetime], int]:
        """
        Calculate the next retry time using exponential backoff.

        Args:
            retry_count: Current number of retries attempted
            max_retries: Maximum number of retries allowed

        Returns:
            Tuple of (next_retry_at, delay_seconds) or (None, 0) if max retries exceeded
        """
        # Check if we've exceeded max retries
        if retry_count >= max_retries:
            logger.warning(f"❌ Max retries ({max_retries}) exceeded")
            return None, 0

        # Calculate exponential backoff delay
        delay = cls.BASE_DELAY_SECONDS * (cls.BACKOFF_MULTIPLIER ** retry_count)

        # Cap the delay at maximum
        delay = min(delay, cls.MAX_DELAY_SECONDS)

        # Calculate next retry timestamp
        next_retry_at = datetime.utcnow() + timedelta(seconds=delay)

        logger.info(
            f"⏰ Retry {retry_count + 1}/{max_retries} scheduled in {delay}s "
            f"(at {next_retry_at.strftime('%H:%M:%S UTC')})"
        )

        return next_retry_at, int(delay)

    @classmethod
    def create_retry_entry(
        cls,
        retry_count: int,
        error_message: str,
        error_details: Optional[Dict] = None
    ) -> Dict:
        """
        Create a retry history entry for logging.

        Args:
            retry_count: Current retry attempt number
            error_message: Error message
            error_details: Additional error details

        Returns:
            Dictionary containing retry entry data
        """
        return {
            'attempt': retry_count,
            'error': error_message,
            'error_details': error_details,
            'timestamp': datetime.utcnow(),
            'retryable': cls.is_retryable(error_message)
        }

    @classmethod
    def should_retry(
        cls,
        error_message: str,
        retry_count: int,
        max_retries: int = 3
    ) -> bool:
        """
        Determine if a retry should be attempted.

        Args:
            error_message: Error message string
            retry_count: Current number of retries
            max_retries: Maximum allowed retries

        Returns:
            True if retry should be attempted, False otherwise
        """
        # Check if error is retryable
        if not cls.is_retryable(error_message):
            return False

        # Check if we haven't exceeded max retries
        if retry_count >= max_retries:
            return False

        return True

    @classmethod
    def format_retry_summary(cls, retry_history: list) -> str:
        """
        Format retry history for logging.

        Args:
            retry_history: List of retry entries

        Returns:
            Formatted summary string
        """
        if not retry_history:
            return "No retries attempted"

        summary_lines = [f"Retry history ({len(retry_history)} attempts):"]
        for entry in retry_history:
            attempt = entry.get('attempt', 0)
            timestamp = entry.get('timestamp', datetime.utcnow())
            error = entry.get('error', 'Unknown error')[:80]
            summary_lines.append(
                f"  Attempt {attempt}: {timestamp.strftime('%Y-%m-%d %H:%M:%S')} - {error}"
            )

        return "\n".join(summary_lines)
